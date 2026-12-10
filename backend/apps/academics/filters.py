"""django-filter FilterSets: `?supervisorId=3` etc. Query params are camelCase like the JSON."""

import django_filters as filters

from .models import Assignment, Attendance, Exam, Lesson, Result, SchoolClass


class SchoolClassFilter(filters.FilterSet):
    supervisorId = filters.NumberFilter(field_name="supervisor")
    gradeId = filters.NumberFilter(field_name="grade")

    class Meta:
        model = SchoolClass
        fields = []


class LessonFilter(filters.FilterSet):
    classId = filters.NumberFilter(field_name="school_class")
    teacherId = filters.NumberFilter(field_name="teacher")
    subjectId = filters.NumberFilter(field_name="subject")

    class Meta:
        model = Lesson
        fields = ["day"]


class _LessonOwnedFilter(filters.FilterSet):
    lessonId = filters.NumberFilter(field_name="lesson")
    classId = filters.NumberFilter(field_name="lesson__school_class")
    teacherId = filters.NumberFilter(field_name="lesson__teacher")


class ExamFilter(_LessonOwnedFilter):
    class Meta:
        model = Exam
        fields = []


class AssignmentFilter(_LessonOwnedFilter):
    class Meta:
        model = Assignment
        fields = []


class ResultFilter(filters.FilterSet):
    studentId = filters.NumberFilter(field_name="student")
    examId = filters.NumberFilter(field_name="exam")
    assignmentId = filters.NumberFilter(field_name="assignment")

    class Meta:
        model = Result
        fields = []


class AttendanceFilter(filters.FilterSet):
    studentId = filters.NumberFilter(field_name="student")
    lessonId = filters.NumberFilter(field_name="lesson")

    class Meta:
        model = Attendance
        fields = ["date", "present"]
