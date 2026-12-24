from django.db.models import Count, Prefetch, Q
from django.utils.timezone import localdate
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.academics.models import SchoolClass, Subject
from apps.academics.views import STAFF, LookupView
from apps.accounts.models import RoleKind
from apps.core.api import ScopedModelViewSet
from apps.tenancy.context import current_school, get_context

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

    def destroy_instance(self, instance):
        services.deactivate_person(instance, current_school(self.request))
        # Nothing was removed, so say what really happened. deactivate_person updated
        # `instance.user` in place: is_active is False only when no other school keeps them.
        after = {"membership_active": False}
        if not instance.user.is_active:
            after["user_is_active"] = False
        return after


class TeacherViewSet(PersonViewSet):
    queryset = Teacher.objects.select_related("user")
    serializer_class = TeacherSerializer
    filterset_class = TeacherFilter
    read_roles = STAFF

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs
        # A teacher is a global row: one who works in two schools has subjects, classes and
        # lessons in both. Only show (and count) the ones of the school being asked about.
        school = get_context(self.request).school
        qs = qs.prefetch_related(
            Prefetch("subjects", queryset=Subject.objects.filter(school=school)),
            Prefetch("classes", queryset=SchoolClass.objects.filter(school=school)),
        )
        if self.action == "retrieve":
            # distinct=True: joining three relations multiplies rows; count each once.
            qs = qs.annotate(
                subject_count=Count("subjects", filter=Q(subjects__school=school), distinct=True),
                lesson_count=Count("lessons", filter=Q(lessons__school=school), distinct=True),
                class_count=Count("classes", filter=Q(classes__school=school), distinct=True),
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
            ctx = get_context(self.request)
            me = ctx.user
            return (
                Student.objects.of_school(ctx.school)
                .filter(school_class__students=me.pk)
                .exclude(pk=me.pk)
                .select_related("user")
            )
        return super().get_queryset()

    @extend_schema(
        responses=inline_serializer(
            "AttendanceRate", {"rate": serializers.FloatField(allow_null=True)}
        )
    )
    @action(detail=True, url_path="attendance-rate", filter_backends=[])
    def attendance_rate(self, request, pk=None):
        """GET /api/students/<id>/attendance-rate/: % of this year's records marked present,
        or null with no records. 404 if the student is outside the caller's scope."""
        student = self.get_object()
        start = localdate().replace(month=1, day=1)
        stats = student.attendances.filter(date__gte=start).aggregate(
            total=Count("pk"), present=Count("pk", filter=Q(present=True))
        )
        rate = stats["present"] / stats["total"] * 100 if stats["total"] else None
        return Response({"rate": rate})

    @action(detail=False, read_roles=(RoleKind.STUDENT,), filter_backends=[])
    def classmates(self, request):
        """GET /api/students/classmates/: the other students in my class (public card)."""
        return self.list(request)


class ParentViewSet(PersonViewSet):
    queryset = Parent.objects.select_related("user")
    serializer_class = ParentSerializer
    read_roles = (RoleKind.ADMIN, RoleKind.TEACHER, RoleKind.PARENT)

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs
        # Only this school's active children; others are "deleted" or belong to another school.
        school = get_context(self.request).school
        children = Student.objects.of_school(school).select_related("user")
        return qs.prefetch_related(Prefetch("students", queryset=children))


@extend_schema(tags=["lookups"])
class TeacherLookupView(LookupView):
    queryset = Teacher.objects.select_related("user")
    serializer_class = TeacherLookupSerializer
