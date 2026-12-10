from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics

from apps.accounts.models import Role
from apps.core.api import RolePermission, ScopedModelViewSet

from .filters import SchoolClassFilter
from .models import Grade, SchoolClass, Subject
from .serializers import (
    GradeSerializer,
    SchoolClassLookupSerializer,
    SchoolClassSerializer,
    SubjectLookupSerializer,
    SubjectSerializer,
)

STAFF = (Role.ADMIN, Role.TEACHER)


class GradeViewSet(ScopedModelViewSet):
    queryset = Grade.objects.all()
    serializer_class = GradeSerializer
    ordering_fields = ["level"]


class SubjectViewSet(ScopedModelViewSet):
    # prefetch_related: one extra query for all teachers (and their users), not one per row.
    queryset = Subject.objects.prefetch_related("teachers__user")
    serializer_class = SubjectSerializer
    read_roles = STAFF
    search_fields = ["name"]
    ordering_fields = ["name"]


class SchoolClassViewSet(ScopedModelViewSet):
    # select_related: JOIN grade and supervisor into the same query.
    queryset = SchoolClass.objects.select_related("grade", "supervisor__user")
    serializer_class = SchoolClassSerializer
    filterset_class = SchoolClassFilter
    search_fields = ["name"]
    ordering_fields = ["name", "capacity"]


# --- Lookups: short, unpaginated option lists for form dropdowns.


class LookupView(generics.ListAPIView):
    permission_classes = [RolePermission]
    read_roles = STAFF
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs.none()
        return qs.for_user(self.request.user)


@extend_schema(tags=["lookups"])
class GradeLookupView(LookupView):
    queryset = Grade.objects.all()
    serializer_class = GradeSerializer


@extend_schema(tags=["lookups"])
class SubjectLookupView(LookupView):
    queryset = Subject.objects.all()
    serializer_class = SubjectLookupSerializer


@extend_schema(tags=["lookups"])
class SchoolClassLookupView(LookupView):
    queryset = SchoolClass.objects.annotate(
        student_count=Count("students", filter=Q(students__user__is_active=True))
    )
    serializer_class = SchoolClassLookupSerializer
