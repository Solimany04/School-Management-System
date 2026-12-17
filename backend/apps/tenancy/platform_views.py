"""Endpoints of the platform admin: schools (here) and permission requests.

The platform admin never "enters" a school. They manage schools from these routes, and every
change is written to the audit log with the school it is about.
"""

from django.db import transaction
from django.db.models import Count, IntegerField, OuterRef, Subquery
from django.db.models.functions import Coalesce
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django_filters import rest_framework as filters
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import User
from apps.audit.services import Target, diff, record, snapshot
from apps.core.api import Conflict

from .actions import get_action
from .models import Membership, PermissionRequest, School
from .permissions import IsPlatformAdmin
from .platform_serializers import (
    SchoolCreatedSerializer,
    SchoolCreateSerializer,
    SchoolSerializer,
    SchoolUpdateSerializer,
)
from .serializers import PlatformPermissionRequestSerializer


def describe_user(user, school_id) -> Target:
    """A user has no school of their own, so say which school's history this row belongs to."""
    return Target(
        type=user._meta.label_lower, id=str(user.pk), label=str(user)[:255], school_id=school_id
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


class PlatformPermissionRequestFilter(filters.FilterSet):
    actionType = filters.CharFilter(field_name="action_type")
    # A school id ("3") or its slug ("demo-a"), like the platform audit log.
    school = filters.CharFilter(method="filter_school")

    class Meta:
        model = PermissionRequest
        fields = ["status", "school"]

    def filter_school(self, queryset, name, value):
        if value.isdigit():
            return queryset.filter(school_id=int(value))
        return queryset.filter(school__slug=value)


class DecisionSerializer(serializers.Serializer):
    note = serializers.CharField(required=False, allow_blank=True, default="")


class RejectionSerializer(serializers.Serializer):
    note = serializers.CharField()  # required and not blank


class ExecutedPermissionRequestSerializer(PlatformPermissionRequestSerializer):
    """The execute response: the request, plus the one-time secret when the action has one."""

    temporaryPassword = serializers.CharField(read_only=True, required=False)

    class Meta(PlatformPermissionRequestSerializer.Meta):
        fields = [*PlatformPermissionRequestSerializer.Meta.fields, "temporaryPassword"]
        read_only_fields = fields


class PlatformPermissionRequestViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """/api/platform/permission-requests/: every school's requests, and the three decisions.

    approve / reject / execute are POST actions on one request. A request in the wrong state
    answers 409, because the request itself is fine; it just is not in that state any more.
    """

    permission_classes = [IsPlatformAdmin]
    queryset = PermissionRequest.objects.select_related(
        "school", "requested_by__user", "decided_by", "executed_by"
    )
    serializer_class = PlatformPermissionRequestSerializer
    filterset_class = PlatformPermissionRequestFilter
    ordering_fields = ["created_at"]

    def _lock(self, pk, expected: str) -> PermissionRequest:
        """Re-read the request WITH a row lock and check it is in the `expected` state.

        select_for_update() makes a second request for the same row wait until the first one's
        transaction ends; it then reads the NEW state and gets the 409. Call inside atomic().
        Locking only this table (`of=("self",)`) leaves the joined rows alone.
        """
        obj = get_object_or_404(
            PermissionRequest.objects.select_for_update(of=("self",)).select_related(
                "school", "requested_by__user"
            ),
            pk=pk,
        )
        if obj.status != expected:
            raise Conflict(f"This request is {obj.status}; only a {expected} one can do that.")
        return obj

    def _answer(self, obj, **extra):
        obj = self.get_queryset().get(pk=obj.pk)  # fresh row with every joined relation
        return Response({**PlatformPermissionRequestSerializer(obj).data, **extra})

    def _decide(self, request, pk, status_value, note, verb):
        get_object_or_404(self.get_queryset(), pk=pk)  # 404 before anything else
        with transaction.atomic():
            obj = self._lock(pk, PermissionRequest.Status.PENDING)
            obj.status = status_value
            obj.decided_by = request.user
            obj.decided_at = timezone.now()
            obj.decision_note = note
            obj.save()
            record(
                request, f"permission_request.{verb}", target=obj, school=obj.school_id,
                before={"status": "pending"},
                after={"status": status_value, "decision_note": note},
            )  # fmt: skip
        return self._answer(obj)

    @extend_schema(request=DecisionSerializer, responses=PlatformPermissionRequestSerializer)
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        body = DecisionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return self._decide(
            request, pk, PermissionRequest.Status.APPROVED, body.validated_data["note"], "approve"
        )

    @extend_schema(request=RejectionSerializer, responses=PlatformPermissionRequestSerializer)
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        body = RejectionSerializer(data=request.data)
        body.is_valid(raise_exception=True)
        return self._decide(
            request, pk, PermissionRequest.Status.REJECTED, body.validated_data["note"], "reject"
        )

    @extend_schema(request=None, responses=ExecutedPermissionRequestSerializer)
    @action(detail=True, methods=["post"])
    def execute(self, request, pk=None):
        get_object_or_404(self.get_queryset(), pk=pk)
        # One transaction: the action, the status change and the audit rows all happen or none.
        with transaction.atomic():
            obj = self._lock(pk, PermissionRequest.Status.APPROVED)
            action_type = get_action(obj.action_type)
            if action_type is None:  # a type that was removed from the code after filing
                raise Conflict("This request type is no longer supported.")
            result, secret = action_type.execute(obj, request.user)
            obj.status = PermissionRequest.Status.DONE
            obj.executed_by = request.user
            obj.executed_at = timezone.now()
            obj.result = result  # public facts only; the secret is NOT stored
            obj.save()
            record(
                request, "permission_request.execute", target=obj, school=obj.school_id,
                before={"status": "approved"}, after={"status": "done", "result": result},
            )  # fmt: skip
            # A second row on the person it happened to, so their own history shows it.
            affected = User.objects.get(pk=obj.target["userId"])
            record(
                request, "user.password_reset", target=describe_user(affected, obj.school_id),
                school=obj.school_id, after={"temporary": True},
            )  # fmt: skip
        # Shown once, here. It is not in the database, the audit log or any log line.
        extra = {"temporaryPassword": secret} if secret else {}
        return self._answer(obj, **extra)
