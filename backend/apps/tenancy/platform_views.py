"""Endpoints of the platform admin: schools (here) and permission requests.

The platform admin never "enters" a school. They manage schools from these routes, and every
change is written to the audit log with the school it is about.
"""

from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.response import Response

from apps.audit.services import diff, record, snapshot

from .models import Membership, School
from .permissions import IsPlatformAdmin
from .platform_serializers import (
    SchoolCreatedSerializer,
    SchoolCreateSerializer,
    SchoolSerializer,
    SchoolUpdateSerializer,
)


class SchoolFilter(filters.FilterSet):
    class Meta:
        model = School
        fields = ["status"]


def schools_with_member_count():
    # A subquery (not a join) because Membership.school has no reverse accessor.
    members = (
        Membership.objects.filter(school=OuterRef("pk"), is_active=True)
        .values("school")
        .annotate(n=Count("pk"))
        .values("n")
    )
    return School.objects.annotate(
        member_count=Coalesce(Subquery(members, output_field=IntegerField()), 0)
    )


class PlatformSchoolViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """/api/platform/schools/: list, retrieve, create and PATCH. No delete: schools are kept.

    Suspending or re-activating a school is a PATCH of `status`.
    """

    permission_classes = [IsPlatformAdmin]
    queryset = schools_with_member_count()
    filterset_class = SchoolFilter
    search_fields = ["slug", "name"]
    ordering_fields = ["id", "slug", "created_at"]
    http_method_names = ["get", "post", "patch", "head", "options"]  # PATCH only, never PUT

    def get_serializer_class(self):
        return {
            "create": SchoolCreateSerializer,
            "partial_update": SchoolUpdateSerializer,
        }.get(self.action, SchoolSerializer)

    @extend_schema(request=SchoolCreateSerializer, responses={201: SchoolCreatedSerializer})
    def create(self, request, *args, **kwargs):
        serializer = SchoolCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        with transaction.atomic():
            school = serializer.save()
            record(
                request, "platform.school.create", target=school, school=school,
                after={**snapshot(school), "manager_user_id": school.manager_user_id},
            )  # fmt: skip
        return Response(SchoolCreatedSerializer(school).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=SchoolUpdateSerializer, responses={200: SchoolSerializer})
    def partial_update(self, request, *args, **kwargs):
        with transaction.atomic():
            school = self.get_object()
            before = snapshot(school)
            serializer = SchoolUpdateSerializer(school, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            school = serializer.save()
            changed_before, changed_after = diff(before, snapshot(school))
            if changed_before or changed_after:  # a PATCH that changed nothing is not news
                record(
                    request, "platform.school.update", target=school, school=school,
                    before=changed_before, after=changed_after,
                )  # fmt: skip
        school = self.get_queryset().get(pk=school.pk)  # fresh annotated row for the response
        return Response(SchoolSerializer(school).data)
