"""API shapes for academics. JSON is camelCase: each field maps to a model field via `source`."""

from rest_framework import serializers

from apps.core.api import CleanModelSerializer
from apps.people.models import Teacher
from apps.people.serializers import PersonSummarySerializer

from .models import Grade, SchoolClass, Subject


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
