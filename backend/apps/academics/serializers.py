"""API shapes for academics. JSON is camelCase: each field maps to a model field via `source`."""

from django.db import transaction
from rest_framework import serializers

from apps.accounts.models import Role
from apps.core.api import CleanModelSerializer
from apps.people.models import Student, Teacher
from apps.people.serializers import PersonSummarySerializer

from .models import Assignment, Attendance, Exam, Grade, Lesson, Result, SchoolClass, Subject


class GradeSerializer(CleanModelSerializer):
    class Meta:
        model = Grade
        fields = ["id", "level"]


class SubjectSerializer(CleanModelSerializer):
    # Write: a list of teacher ids. Read: the same ids plus `teachers` summaries for the table.
    teacherIds = serializers.PrimaryKeyRelatedField(
        source="teachers", many=True, required=False, queryset=Teacher.objects.active()
    )
    teachers = PersonSummarySerializer(many=True, read_only=True)

    class Meta:
        model = Subject
        fields = ["id", "name", "teacherIds", "teachers"]


class SchoolClassSerializer(CleanModelSerializer):
    gradeId = serializers.PrimaryKeyRelatedField(source="grade", queryset=Grade.objects.all())
    supervisorId = serializers.PrimaryKeyRelatedField(
        source="supervisor", queryset=Teacher.objects.active(), allow_null=True, required=False
    )
    grade = GradeSerializer(read_only=True)
    supervisor = PersonSummarySerializer(read_only=True, allow_null=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "capacity", "gradeId", "supervisorId", "grade", "supervisor"]


class SubjectLookupSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name"]


class SchoolClassLookupSerializer(serializers.ModelSerializer):
    gradeId = serializers.IntegerField(source="grade_id", read_only=True)
    supervisorId = serializers.IntegerField(source="supervisor_id", read_only=True)
    studentCount = serializers.IntegerField(source="student_count", read_only=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "capacity", "gradeId", "supervisorId", "studentCount"]


# --- Timetable and assessment ---------------------------------------------------------


def check_own_lesson(serializer, lesson, field):
    """Teachers may only attach rows to their own lessons (admins to any)."""
    user = serializer.context["request"].user
    if user.role == Role.TEACHER and lesson is not None and lesson.teacher_id != user.pk:
        raise serializers.ValidationError({field: ["You can only use your own lessons."]})


class LessonSummarySerializer(serializers.Serializer):
    """`{subject: {name}, class: {name}, teacher: {name, surname}}` for list tables."""

    subject = SubjectLookupSerializer(read_only=True)
    teacher = PersonSummarySerializer(read_only=True)

    def get_fields(self):
        fields = super().get_fields()
        # `class` is a Python keyword, so it can't be a class attribute name.
        fields["class"] = ClassNameSerializer(source="school_class", read_only=True)
        return fields


class ClassNameSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolClass
        fields = ["id", "name"]


class LessonSerializer(CleanModelSerializer):
    startTime = serializers.TimeField(source="start_time")
    endTime = serializers.TimeField(source="end_time")
    subjectId = serializers.PrimaryKeyRelatedField(source="subject", queryset=Subject.objects.all())
    classId = serializers.PrimaryKeyRelatedField(
        source="school_class", queryset=SchoolClass.objects.all()
    )
    teacherId = serializers.PrimaryKeyRelatedField(
        source="teacher", queryset=Teacher.objects.active()
    )
    subject = SubjectLookupSerializer(read_only=True)
    teacher = PersonSummarySerializer(read_only=True)

    class Meta:
        model = Lesson
        fields = [
            "id", "name", "day", "startTime", "endTime",
            "subjectId", "classId", "teacherId", "subject", "teacher",
        ]  # fmt: skip

    def get_fields(self):
        fields = super().get_fields()
        fields["class"] = ClassNameSerializer(source="school_class", read_only=True)
        return fields


class LessonLookupSerializer(serializers.ModelSerializer):
    classId = serializers.IntegerField(source="school_class_id", read_only=True)
    startTime = serializers.TimeField(source="start_time", format="%H:%M", read_only=True)

    class Meta:
        model = Lesson
        fields = ["id", "name", "classId", "day", "startTime"]


class _LessonOwnedSerializer(CleanModelSerializer):
    lessonId = serializers.PrimaryKeyRelatedField(source="lesson", queryset=Lesson.objects.all())
    lesson = LessonSummarySerializer(read_only=True)

    def validate_lessonId(self, lesson):
        check_own_lesson(self, lesson, "lessonId")
        return lesson


class ExamSerializer(_LessonOwnedSerializer):
    startTime = serializers.DateTimeField(source="start_time")
    endTime = serializers.DateTimeField(source="end_time")

    class Meta:
        model = Exam
        fields = ["id", "title", "startTime", "endTime", "lessonId", "lesson"]


class AssignmentSerializer(_LessonOwnedSerializer):
    startDate = serializers.DateTimeField(source="start_date")
    dueDate = serializers.DateTimeField(source="due_date")

    class Meta:
        model = Assignment
        fields = ["id", "title", "startDate", "dueDate", "lessonId", "lesson"]


class ResultSerializer(CleanModelSerializer):
    examId = serializers.PrimaryKeyRelatedField(
        source="exam", queryset=Exam.objects.all(), allow_null=True, required=False
    )
    assignmentId = serializers.PrimaryKeyRelatedField(
        source="assignment", queryset=Assignment.objects.all(), allow_null=True, required=False
    )
    studentId = serializers.PrimaryKeyRelatedField(
        source="student", queryset=Student.objects.active()
    )
    # Flat, read-only columns the results table shows (no extra requests from the UI).
    title = serializers.SerializerMethodField()
    startTime = serializers.SerializerMethodField()
    studentName = serializers.CharField(source="student.user.first_name", read_only=True)
    studentSurname = serializers.CharField(source="student.user.last_name", read_only=True)
    teacherName = serializers.SerializerMethodField()
    teacherSurname = serializers.SerializerMethodField()
    className = serializers.SerializerMethodField()

    class Meta:
        model = Result
        fields = [
            "id", "score", "examId", "assignmentId", "studentId", "title", "startTime",
            "studentName", "studentSurname", "teacherName", "teacherSurname", "className",
        ]  # fmt: skip
        # DRF would turn the conditional unique constraints into validators that make both
        # examId and assignmentId required. full_clean() checks them correctly instead.
        validators = []

    @staticmethod
    def _source(obj):
        return obj.exam or obj.assignment  # exactly one is set (DB constraint)

    def get_title(self, obj) -> str:
        return self._source(obj).title

    def get_startTime(self, obj) -> str:
        source = self._source(obj)
        value = source.start_time if obj.exam_id else source.start_date
        return serializers.DateTimeField().to_representation(value)

    def get_teacherName(self, obj) -> str:
        return self._source(obj).lesson.teacher.user.first_name

    def get_teacherSurname(self, obj) -> str:
        return self._source(obj).lesson.teacher.user.last_name

    def get_className(self, obj) -> str:
        return self._source(obj).lesson.school_class.name

    def validate(self, attrs):
        # On PATCH only some fields arrive; fall back to the row's current values.
        exam = attrs.get("exam", getattr(self.instance, "exam", None))
        assignment = attrs.get("assignment", getattr(self.instance, "assignment", None))
        source = exam or assignment
        if source is not None:
            check_own_lesson(self, source.lesson, "examId" if exam else "assignmentId")
        return attrs


class AttendanceSerializer(CleanModelSerializer):
    studentId = serializers.PrimaryKeyRelatedField(
        source="student", queryset=Student.objects.active()
    )
    lessonId = serializers.PrimaryKeyRelatedField(source="lesson", queryset=Lesson.objects.all())
    student = PersonSummarySerializer(read_only=True)
    lessonName = serializers.CharField(source="lesson.name", read_only=True)

    class Meta:
        model = Attendance
        fields = ["id", "date", "present", "studentId", "lessonId", "student", "lessonName"]

    def validate_lessonId(self, lesson):
        check_own_lesson(self, lesson, "lessonId")
        return lesson


class AttendanceMarkSerializer(serializers.Serializer):
    studentId = serializers.IntegerField()
    present = serializers.BooleanField()


class BulkAttendanceSerializer(serializers.Serializer):
    """One lesson on one date, many students: the whole class in one request.

    Saving is an upsert per student (re-submitting corrects earlier marks) and runs in
    one transaction, so either every mark is saved or none is.
    """

    lessonId = serializers.PrimaryKeyRelatedField(source="lesson", queryset=Lesson.objects.all())
    date = serializers.DateField()
    records = AttendanceMarkSerializer(many=True, allow_empty=False)

    def validate_lessonId(self, lesson):
        check_own_lesson(self, lesson, "lessonId")
        return lesson

    def validate(self, attrs):
        ids = [r["studentId"] for r in attrs["records"]]
        if len(ids) != len(set(ids)):
            raise serializers.ValidationError({"records": ["Each student can appear only once."]})
        lesson = attrs["lesson"]
        in_class = set(
            Student.objects.active()
            .filter(pk__in=ids, school_class_id=lesson.school_class_id)
            .values_list("pk", flat=True)
        )
        outside = sorted(set(ids) - in_class)
        if outside:
            raise serializers.ValidationError(
                {"records": [f"Not active students of this lesson's class: {outside}."]}
            )
        return attrs

    def save(self):
        lesson, day = self.validated_data["lesson"], self.validated_data["date"]
        with transaction.atomic():
            return [
                Attendance.objects.update_or_create(
                    lesson=lesson,
                    date=day,
                    student_id=r["studentId"],
                    # The mark belongs to the lesson's school.
                    defaults={"present": r["present"], "school_id": lesson.school_id},
                )[0]
                for r in self.validated_data["records"]
            ]
