"""People API shapes. Identity (username, name, surname, email) lives on User, the rest on
the profile (ADR-011); the API shows one flat camelCase object and writes both rows through
`services` so they change together."""

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.academics.models import SchoolClass, Subject
from apps.core.api import SchoolScopedPrimaryKeyRelatedField, api_errors
from apps.tenancy.context import current_school, get_context

from . import services, visibility
from .models import Parent, Student, Teacher


class PersonSummarySerializer(serializers.Serializer):
    """`{id, name, surname}` for embedding a person in another resource."""

    id = serializers.IntegerField(source="pk", read_only=True)
    name = serializers.CharField(source="user.first_name", read_only=True)
    surname = serializers.CharField(source="user.last_name", read_only=True)


class TeacherLookupSerializer(PersonSummarySerializer):
    class Meta:
        model = Teacher


# Small read-only shapes defined here, not imported from academics.serializers, because
# academics.serializers imports this module (a circular import otherwise).
class _SubjectRef(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name"]


class _ClassRef(serializers.ModelSerializer):
    gradeId = serializers.IntegerField(source="grade_id", read_only=True)
    supervisorId = serializers.IntegerField(source="supervisor_id", read_only=True)

    class Meta:
        model = SchoolClass
        fields = ["id", "name", "capacity", "gradeId", "supervisorId"]


class PersonSerializer(serializers.ModelSerializer):
    """Fields every person has. Subclasses add their own and name the create service."""

    id = serializers.IntegerField(source="pk", read_only=True)
    username = serializers.CharField(source="user.username", max_length=150)
    # write_only: accepted on create/update, never sent back.
    password = serializers.CharField(
        write_only=True, required=False, trim_whitespace=False, style={"input_type": "password"}
    )
    name = serializers.CharField(source="user.first_name", max_length=150)
    surname = serializers.CharField(source="user.last_name", max_length=150)
    email = serializers.EmailField(source="user.email", required=False, allow_blank=True)
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    PERSON_FIELDS = ["id", "username", "password", "name", "surname", "email", "createdAt"]
    create_service = None  # set by subclasses

    def validate_password(self, value):
        # Django's AUTH_PASSWORD_VALIDATORS (length, common passwords, ...).
        password_validation.validate_password(value)
        return value

    def validate(self, attrs):
        if self.instance is None and not attrs.get("password"):
            raise serializers.ValidationError({"password": ["A password is required."]})
        return attrs

    def _flatten(self, validated):
        # {"user": {"first_name": ..}, "address": ..} -> {"first_name": .., "address": ..}
        flat = dict(validated.pop("user", {}))
        flat.update(validated)
        return flat

    def _call(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except DjangoValidationError as e:
            raise serializers.ValidationError(api_errors(self, e)) from e

    def create(self, validated_data):
        # perform_create passes the caller's school; the new person joins it.
        school = validated_data.pop("school", None) or current_school(self.context["request"])
        data = self.to_service_args(self._flatten(validated_data))
        return self._call(type(self).create_service, school=school, **data)

    def update(self, instance, validated_data):
        data = self._flatten(validated_data)
        subject_ids = data.pop("subjects", None)
        if subject_ids is not None:
            data["subject_ids"] = [s.pk for s in subject_ids]
        school = current_school(self.context["request"])
        return self._call(services.update_person, instance, school=school, **data)

    def to_service_args(self, data):
        return data


class PersonDetailsMixin(serializers.Serializer):
    """Fields teachers and students share (PersonDetails on the model)."""

    phone = serializers.CharField(max_length=20, required=False, allow_null=True, allow_blank=True)
    address = serializers.CharField(max_length=255)
    img = serializers.URLField(required=False, allow_blank=True)
    bloodType = serializers.CharField(source="blood_type", max_length=3)
    sex = serializers.ChoiceField(choices=Teacher._meta.get_field("sex").choices)
    birthday = serializers.DateField()

    def validate_phone(self, value):
        # phone is unique but optional: store NULL, not "", so many people can leave it empty.
        return value or None

    DETAIL_FIELDS = ["phone", "address", "img", "bloodType", "sex", "birthday"]


class TeacherSerializer(PersonDetailsMixin, PersonSerializer):
    subjectIds = SchoolScopedPrimaryKeyRelatedField(
        source="subjects", many=True, required=False, queryset=Subject.objects.all()
    )
    subjects = _SubjectRef(many=True, read_only=True)
    classes = _ClassRef(many=True, read_only=True)  # classes this teacher supervises

    create_service = staticmethod(services.create_teacher)

    class Meta:
        model = Teacher
        fields = [
            *PersonSerializer.PERSON_FIELDS,
            *PersonDetailsMixin.DETAIL_FIELDS,
            "subjectIds",
            "subjects",
            "classes",
        ]

    def to_service_args(self, data):
        data["subject_ids"] = [s.pk for s in data.pop("subjects", [])]
        return data


class TeacherDetailSerializer(TeacherSerializer):
    subjectCount = serializers.IntegerField(source="subject_count", read_only=True)
    lessonCount = serializers.IntegerField(source="lesson_count", read_only=True)
    classCount = serializers.IntegerField(source="class_count", read_only=True)

    class Meta(TeacherSerializer.Meta):
        fields = [*TeacherSerializer.Meta.fields, "subjectCount", "lessonCount", "classCount"]


class StudentSerializer(PersonDetailsMixin, PersonSerializer):
    parentId = SchoolScopedPrimaryKeyRelatedField(source="parent", queryset=Parent.objects.all())
    classId = SchoolScopedPrimaryKeyRelatedField(
        source="school_class", queryset=SchoolClass.objects.all()
    )
    # Derived from the class (ADR-011), so read-only: it can never disagree with classId.
    gradeId = serializers.IntegerField(source="school_class.grade_id", read_only=True)
    # `class` is a Python keyword, so the field is declared in __init__ under that JSON name.

    create_service = staticmethod(services.create_student)

    class Meta:
        model = Student
        fields = [
            *PersonSerializer.PERSON_FIELDS,
            *PersonDetailsMixin.DETAIL_FIELDS,
            "parentId",
            "classId",
            "gradeId",
        ]

    def get_fields(self):
        fields = super().get_fields()
        fields["class"] = self.class_serializer(source="school_class", read_only=True)
        return fields

    class_serializer = _ClassRef

    def to_service_args(self, data):
        data["parent_id"] = data.pop("parent").pk
        data["class_id"] = data.pop("school_class").pk
        return data


class _ClassWithLessonCount(_ClassRef):
    lessonCount = serializers.IntegerField(source="lessons.count", read_only=True)

    class Meta(_ClassRef.Meta):
        fields = [*_ClassRef.Meta.fields, "lessonCount"]


class StudentDetailSerializer(StudentSerializer):
    class_serializer = _ClassWithLessonCount


class ParentSerializer(PersonSerializer):
    phone = serializers.CharField(max_length=20)
    address = serializers.CharField(max_length=255)
    students = PersonSummarySerializer(many=True, read_only=True)

    create_service = staticmethod(services.create_parent)

    class Meta:
        model = Parent
        fields = [*PersonSerializer.PERSON_FIELDS, "phone", "address", "students"]


class ClassmateSerializer(serializers.ModelSerializer):
    """A classmate's public card. Only the fields `visibility.classmate_fields` allows
    are sent; `id` is always included so the UI can key rows."""

    id = serializers.IntegerField(source="pk", read_only=True)
    name = serializers.CharField(source="user.first_name", read_only=True)
    surname = serializers.CharField(source="user.last_name", read_only=True)
    email = serializers.EmailField(source="user.email", read_only=True)

    class Meta:
        model = Student
        fields = ["id", *visibility.CLASSMATE_ALLOWED_FIELDS]
        read_only_fields = fields

    def get_fields(self):
        fields = super().get_fields()
        request = self.context.get("request")
        allowed = visibility.classmate_fields(get_context(request)) if request else ()
        return {k: v for k, v in fields.items() if k == "id" or k in allowed}
