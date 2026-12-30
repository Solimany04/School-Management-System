"""Platform API shapes (camelCase like the rest of the API). Only IsPlatformAdmin views use them."""

from zoneinfo import available_timezones

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from apps.accounts.models import User

from . import services
from .models import School, validate_slug_has_letter


def validate_school_name(value):
    """One value per language, e.g. {"en": "Demo", "ar": "..."}; at least one must be filled."""
    if not isinstance(value, dict) or not all(
        isinstance(k, str) and isinstance(v, str) for k, v in value.items()
    ):
        raise serializers.ValidationError('Use one text per language, e.g. {"en": "My School"}.')
    cleaned = {k.strip(): v.strip() for k, v in value.items() if k.strip() and v.strip()}
    if not cleaned:
        raise serializers.ValidationError("Give the name in at least one language.")
    return cleaned


def validate_timezone(value):
    if value not in available_timezones():
        raise serializers.ValidationError("Unknown time zone.")
    return value


class SchoolSerializer(serializers.ModelSerializer):
    """What the platform admin sees of a school (list and detail)."""

    contractStart = serializers.DateField(source="contract_start", read_only=True)
    contractEnd = serializers.DateField(source="contract_end", read_only=True)
    # Annotated by the view (active memberships); a plain SerializerMethodField would
    # run one query per school.
    memberCount = serializers.IntegerField(source="member_count", read_only=True)
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = School
        fields = [
            "id", "slug", "name", "status", "timezone", "contractStart", "contractEnd",
            "memberCount", "createdAt",
        ]  # fmt: skip
        read_only_fields = fields


class SchoolUpdateSerializer(serializers.ModelSerializer):
    """PATCH body. The slug is the school's permanent address, so it cannot change."""

    contractStart = serializers.DateField(source="contract_start", required=False, allow_null=True)
    contractEnd = serializers.DateField(source="contract_end", required=False, allow_null=True)
    name = serializers.JSONField(required=False)
    timezone = serializers.CharField(required=False, validators=[validate_timezone])

    class Meta:
        model = School
        fields = ["name", "status", "timezone", "contractStart", "contractEnd"]

    def validate_name(self, value):
        return validate_school_name(value)

    def validate(self, attrs):
        start = attrs.get("contract_start", self.instance.contract_start if self.instance else None)
        end = attrs.get("contract_end", self.instance.contract_end if self.instance else None)
        if start and end and end < start:
            raise serializers.ValidationError({"contractEnd": ["Must not be before the start."]})
        return attrs


class ManagerSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, trim_whitespace=False)
    firstName = serializers.CharField(source="first_name", max_length=150)
    lastName = serializers.CharField(source="last_name", max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True, default="")

    def validate_username(self, value):
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("A user with that username already exists.")
        return value

    def validate_email(self, value):
        if value and User.objects.filter(email=value).exists():
            raise serializers.ValidationError("A user with that email already exists.")
        return value

    def validate(self, attrs):
        # Django's own password rules (length, common passwords, similarity to the username...).
        candidate = User(
            username=attrs["username"], first_name=attrs["first_name"], last_name=attrs["last_name"]
        )
        try:
            password_validation.validate_password(attrs["password"], candidate)
        except DjangoValidationError as e:
            raise serializers.ValidationError({"password": list(e.messages)}) from e
        return attrs


class SchoolCreateSerializer(serializers.Serializer):
    slug = serializers.SlugField(max_length=50)
    name = serializers.JSONField()
    timezone = serializers.CharField(required=False, validators=[validate_timezone])
    contractStart = serializers.DateField(source="contract_start", required=False, allow_null=True)
    contractEnd = serializers.DateField(source="contract_end", required=False, allow_null=True)
    manager = ManagerSerializer()

    def validate_name(self, value):
        return validate_school_name(value)

    def validate_slug(self, value):
        try:
            validate_slug_has_letter(value)
        except DjangoValidationError as e:
            raise serializers.ValidationError(e.messages) from e
        if School.objects.filter(slug=value).exists():
            raise serializers.ValidationError("A school with this slug already exists.")
        return value

    def validate(self, attrs):
        start, end = attrs.get("contract_start"), attrs.get("contract_end")
        if start and end and end < start:
            raise serializers.ValidationError({"contractEnd": ["Must not be before the start."]})
        return attrs

    def create(self, validated_data):
        manager = validated_data.pop("manager")
        try:
            # One transaction: school + settings + roles + manager, or nothing at all.
            school, user = services.create_school_with_manager(manager=manager, **validated_data)
        except DjangoValidationError as e:  # a rule the checks above did not foresee
            raise serializers.ValidationError(e.message_dict) from e
        school.member_count = 1
        school.manager_user_id = user.pk
        return school


class SchoolCreatedSerializer(SchoolSerializer):
    """The create response: the school plus the id of the manager that was made with it."""

    managerUserId = serializers.IntegerField(source="manager_user_id", read_only=True)

    class Meta(SchoolSerializer.Meta):
        fields = [*SchoolSerializer.Meta.fields, "managerUserId"]
        read_only_fields = fields
