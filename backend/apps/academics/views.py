from django.db import transaction
from django.db.models import Count, Q
from drf_spectacular.utils import extend_schema
from rest_framework import generics
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.models import RoleKind
from apps.audit.services import record
from apps.core.api import RolePermission, ScopedModelViewSet
from apps.core.models import weekday_order
from apps.tenancy.context import get_context

from .filters import (
    AssignmentFilter,
    AttendanceFilter,
    ExamFilter,
    LessonFilter,
    ResultFilter,
    SchoolClassFilter,
)
from .models import Assignment, Attendance, Exam, Grade, Lesson, Result, SchoolClass, Subject
from .serializers import (
    AssignmentSerializer,
    AttendanceSerializer,
    BulkAttendanceSerializer,
    ExamSerializer,
    GradeSerializer,
    LessonLookupSerializer,
    LessonSerializer,
    ResultSerializer,
    SchoolClassLookupSerializer,
    SchoolClassSerializer,
    SubjectLookupSerializer,
    SubjectSerializer,
)

STAFF = (RoleKind.ADMIN, RoleKind.TEACHER)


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


LESSON_SUMMARY = ("lesson__subject", "lesson__school_class", "lesson__teacher__user")


class LessonViewSet(ScopedModelViewSet):
    queryset = Lesson.objects.select_related("subject", "school_class", "teacher__user")
    serializer_class = LessonSerializer
    filterset_class = LessonFilter
    search_fields = ["name", "subject__name", "teacher__user__first_name"]
    ordering_fields = ["day", "start_time", "name"]


class ExamViewSet(ScopedModelViewSet):
    queryset = Exam.objects.select_related(*LESSON_SUMMARY)
    serializer_class = ExamSerializer
    filterset_class = ExamFilter
    # Teachers write too; their queryset only holds their own lessons' exams, and the
    # serializer rejects a lessonId that is not theirs.
    write_roles = STAFF
    search_fields = ["title", "lesson__subject__name"]
    ordering_fields = ["start_time", "title"]


class AssignmentViewSet(ScopedModelViewSet):
    queryset = Assignment.objects.select_related(*LESSON_SUMMARY)
    serializer_class = AssignmentSerializer
    filterset_class = AssignmentFilter
    write_roles = STAFF
    search_fields = ["title", "lesson__subject__name"]
    ordering_fields = ["due_date", "start_date", "title"]


class ResultViewSet(ScopedModelViewSet):
    queryset = Result.objects.select_related(
        "student__user",
        "exam__lesson__teacher__user",
        "exam__lesson__school_class",
        "assignment__lesson__teacher__user",
        "assignment__lesson__school_class",
    ).order_by("-id")
    serializer_class = ResultSerializer
    filterset_class = ResultFilter
    write_roles = STAFF
    search_fields = ["exam__title", "assignment__title", "student__user__first_name"]
    ordering_fields = ["score", "id"]


class AttendanceViewSet(ScopedModelViewSet):
    queryset = Attendance.objects.select_related("student__user", "lesson")
    serializer_class = AttendanceSerializer
    filterset_class = AttendanceFilter
    write_roles = STAFF
    ordering_fields = ["date"]

    @extend_schema(request=BulkAttendanceSerializer, responses=AttendanceSerializer(many=True))
    @action(detail=False, methods=["post"], filter_backends=[], pagination_class=None)
    def bulk(self, request):
        """POST /api/attendance/bulk/: mark a whole class for one lesson and date.

        `{lessonId, date, records: [{studentId, present}]}`. Existing marks for the same
        student, lesson and date are updated, so a teacher can correct and re-submit.
        """
        serializer = BulkAttendanceSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        lesson, day = serializer.validated_data["lesson"], serializer.validated_data["date"]
        marks = serializer.validated_data["records"]
        with transaction.atomic():
            # ONE audit row per bulk call (not one per student): target = the lesson,
            # after = the date and every mark sent, before = the marks that were replaced.
            previous = dict(
                Attendance.objects.filter(
                    lesson=lesson, date=day, student_id__in=[m["studentId"] for m in marks]
                ).values_list("student_id", "present")
            )
            rows = serializer.save()
            sent = [{"studentId": m["studentId"], "present": m["present"]} for m in marks]
            was = [{"studentId": k, "present": v} for k, v in previous.items()]
            record(
                request, "attendance.bulk", target=lesson,
                before={"records": was} if was else None,
                after={"date": day, "records": sent},
            )  # fmt: skip
        return Response(AttendanceSerializer(rows, many=True).data, status=201)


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
        return qs.for_user(get_context(self.request))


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
    queryset = SchoolClass.objects.all()
    serializer_class = SchoolClassLookupSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):
            return qs
        # Count only students who are still members of this school. All the conditions sit in
        # one Q() so they apply to the same membership row.
        school = get_context(self.request).school
        current = Q(
            students__user__is_active=True,
            students__user__memberships__school=school,
            students__user__memberships__is_active=True,
            students__user__memberships__role__code="student",
        )
        return qs.annotate(student_count=Count("students", filter=current, distinct=True))


@extend_schema(tags=["lookups"])
class LessonLookupView(LookupView):
    """Lessons a user may attach exams/assignments to: a teacher's own, or all for admin."""

    queryset = Lesson.objects.all()
    serializer_class = LessonLookupSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        if get_context(self.request).kind == RoleKind.TEACHER:
            qs = qs.taught_by(self.request.user)
        # Alphabetical for the dropdown; the same lesson name repeats across the
        # week, so break ties in timetable order (Sunday first).
        return qs.order_by("name", weekday_order(), "start_time")
