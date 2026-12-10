from django.db.models import Count, Prefetch
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import action

from apps.academics.views import STAFF, LookupView
from apps.accounts.models import Role
from apps.core.api import ScopedModelViewSet

from . import services
from .filters import StudentFilter, TeacherFilter
from .models import Parent, Student, Teacher
from .serializers import (
    ClassmateSerializer,
    ParentSerializer,
    StudentDetailSerializer,
    StudentSerializer,
    TeacherDetailSerializer,
    TeacherLookupSerializer,
    TeacherSerializer,
)

PERSON_SEARCH = ["user__first_name", "user__last_name", "user__username"]


class PersonViewSet(ScopedModelViewSet):
    """DELETE deactivates the account instead of removing rows (ADR-011)."""

    search_fields = PERSON_SEARCH
    ordering_fields = ["created_at"]

    def perform_destroy(self, instance):
        services.deactivate_person(instance)


class TeacherViewSet(PersonViewSet):
    queryset = Teacher.objects.select_related("user").prefetch_related("subjects", "classes")
    serializer_class = TeacherSerializer
    filterset_class = TeacherFilter
    read_roles = STAFF

    def get_queryset(self):
        qs = super().get_queryset()
        if self.action == "retrieve":
            # distinct=True: joining three relations multiplies rows; count each once.
            qs = qs.annotate(
                subject_count=Count("subjects", distinct=True),
                lesson_count=Count("lessons", distinct=True),
                class_count=Count("classes", distinct=True),
            )
        return qs

    def get_serializer_class(self):
        return TeacherDetailSerializer if self.action == "retrieve" else TeacherSerializer


class StudentViewSet(PersonViewSet):
    queryset = Student.objects.select_related("user", "school_class")
    serializer_class = StudentSerializer
    filterset_class = StudentFilter

    def get_serializer_class(self):
        if self.action == "classmates":
            return ClassmateSerializer
        return StudentDetailSerializer if self.action == "retrieve" else StudentSerializer

    def get_queryset(self):
        if self.action == "classmates":
            # Not for_user(): a student's normal scope is only themselves. This is the
            # one place they see others, and only the public card (ClassmateSerializer).
            me = self.request.user
            return (
                Student.objects.active()
                .filter(school_class__students=me.pk)
                .exclude(pk=me.pk)
                .select_related("user")
            )
        return super().get_queryset()

    @action(detail=False, read_roles=(Role.STUDENT,), filter_backends=[])
    def classmates(self, request):
        """GET /api/students/classmates/: the other students in my class (public card)."""
        return self.list(request)


class ParentViewSet(PersonViewSet):
    queryset = Parent.objects.select_related("user").prefetch_related(
        # Only active children; deactivated ones are "deleted".
        Prefetch("students", queryset=Student.objects.active().select_related("user"))
    )
    serializer_class = ParentSerializer
    read_roles = (Role.ADMIN, Role.TEACHER, Role.PARENT)


@extend_schema(tags=["lookups"])
class TeacherLookupView(LookupView):
    queryset = Teacher.objects.select_related("user")
    serializer_class = TeacherLookupSerializer
