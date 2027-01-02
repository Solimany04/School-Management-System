"""Tenancy API shapes (camelCase): the current school, its settings and permission requests.

The school side and the platform side share the permission request shapes.
"""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.models import RoleKind
from apps.accounts.serializers import SchoolRefSerializer
from apps.core.api import CleanModelSerializer
from apps.core.models import Weekday

from .actions import all_actions, get_action
from .models import CLASSMATE_ALLOWED_FIELDS, PermissionRequest, School, SchoolSettings


class UserRefSerializer(serializers.Serializer):
    id = serializers.IntegerField(allow_null=True)
    label = serializers.CharField()


def _user_ref(user):
    return {"id": user.pk, "label": user.get_username()} if user else None


class ActionTypeSerializer(serializers.Serializer):
    code = serializers.CharField()
    label = serializers.CharField()


class PermissionRequestSerializer(serializers.ModelSerializer):
    schoolId = serializers.IntegerField(source="school_id", read_only=True)
    requestedBy = serializers.SerializerMethodField()
    actionType = serializers.CharField(source="action_type", read_only=True)
    decidedBy = serializers.SerializerMethodField()
    decidedAt = serializers.DateTimeField(source="decided_at", read_only=True)
    decisionNote = serializers.CharField(source="decision_note", read_only=True)
    executedBy = serializers.SerializerMethodField()
    executedAt = serializers.DateTimeField(source="executed_at", read_only=True)
    createdAt = serializers.DateTimeField(source="created_at", read_only=True)

    class Meta:
        model = PermissionRequest
        fields = [
            "id", "schoolId", "requestedBy", "actionType", "target", "reason", "status",
            "decidedBy", "decidedAt", "decisionNote", "executedBy", "executedAt", "result",
            "createdAt",
        ]  # fmt: skip
        read_only_fields = fields

    @extend_schema_field(UserRefSerializer)
    def get_requestedBy(self, obj):
        user = obj.requested_by.user
        return {"id": user.pk, "label": user.get_username()}

    @extend_schema_field(UserRefSerializer(allow_null=True))
    def get_decidedBy(self, obj):
        return _user_ref(obj.decided_by)

    @extend_schema_field(UserRefSerializer(allow_null=True))
    def get_executedBy(self, obj):
        return _user_ref(obj.executed_by)


class PlatformPermissionRequestSerializer(PermissionRequestSerializer):
    """The platform admin sees requests of every school, so each names its school."""

    school = SchoolRefSerializer(read_only=True)

    class Meta(PermissionRequestSerializer.Meta):
        fields = [*PermissionRequestSerializer.Meta.fields, "school"]
        read_only_fields = fields


class PermissionRequestCreateSerializer(serializers.Serializer):
    """Body of POST /api/permission-requests/. Needs `context["school"]`."""

    actionType = serializers.CharField(max_length=50)
    target = serializers.JSONField()
    reason = serializers.CharField(max_length=2000)  # blank is refused by default

    def validate_actionType(self, value):
        if get_action(value) is None:
            choices = ", ".join(a.code for a in all_actions())
            raise serializers.ValidationError(f"Unknown action type. Use one of: {choices}.")
        return value

    def validate(self, attrs):
        action = get_action(attrs["actionType"])
        attrs["target"] = action.validate_target(self.context["school"], attrs["target"])
        return attrs


class SchoolSettingsSerializer(serializers.ModelSerializer):
    """Read shape of the settings. Needs `context["kind"]`."""

    enabledLanguages = serializers.ListField(
        source="enabled_languages", child=serializers.CharField()
    )
    defaultLanguage = serializers.CharField(source="default_language")
    currentBranding = serializers.DictField(
        source="current_branding", child=serializers.CharField()
    )
    classmateFields = serializers.ListField(
        source="classmate_fields",
        child=serializers.ChoiceField(choices=CLASSMATE_ALLOWED_FIELDS),
    )
    workingDays = serializers.ListField(
        source="working_days", child=serializers.ChoiceField(choices=Weekday.choices)
    )
    dayStartsAt = serializers.TimeField(source="day_starts_at")
    dayEndsAt = serializers.TimeField(source="day_ends_at")
    # required=False tells the API docs that this key is not always there.
    contractBranding = serializers.JSONField(source="contract_branding", required=False)

    class Meta:
        model = SchoolSettings
        fields = [
            "enabledLanguages", "defaultLanguage", "currentBranding", "classmateFields",
            "workingDays", "dayStartsAt", "dayEndsAt", "contractBranding",
        ]  # fmt: skip

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if self.context["kind"] != RoleKind.ADMIN:
            del data["contractBranding"]  # contract details are for managers only
        return data


class CurrentSchoolSerializer(serializers.ModelSerializer):
    """GET /api/school/: the school of the caller's active membership."""

    name = serializers.DictField(child=serializers.CharField())  # one value per language
    settings = serializers.SerializerMethodField()

    class Meta:
        model = School
        fields = ["id", "slug", "name", "status", "timezone", "settings"]

    @extend_schema_field(SchoolSettingsSerializer)
    def get_settings(self, school):
        # A school without a settings row shows the defaults (an unsaved object).
        settings = getattr(school, "settings", None) or SchoolSettings(school=school)
        return SchoolSettingsSerializer(settings, context=self.context).data


class SchoolSettingsUpdateSerializer(CleanModelSerializer):
    """Body of PATCH /api/school/settings/: what a manager may change.

    `enabledLanguages` and `contractBranding` are set by the contract, so they are not listed
    here (DRF ignores unknown keys). They stay platform-only and come with a later platform
    settings change.
    """

    classmateFields = serializers.ListField(
        source="classmate_fields",
        child=serializers.ChoiceField(choices=CLASSMATE_ALLOWED_FIELDS),
        required=False,
    )
    currentBranding = serializers.JSONField(source="current_branding", required=False)
    defaultLanguage = serializers.CharField(source="default_language", max_length=8, required=False)

    # The model checks the list (not empty, no repeats) and puts it in week order.
    workingDays = serializers.ListField(
        source="working_days",
        child=serializers.ChoiceField(choices=Weekday.choices),
        required=False,
    )
    dayStartsAt = serializers.TimeField(source="day_starts_at", required=False)
    dayEndsAt = serializers.TimeField(source="day_ends_at", required=False)

    class Meta:
        model = SchoolSettings
        fields = [
            "classmateFields", "currentBranding", "defaultLanguage", "workingDays",
            "dayStartsAt", "dayEndsAt",
        ]  # fmt: skip

    def validate_classmateFields(self, value):
        # Drop duplicates and keep one fixed order, so reordering is not logged as a change.
        return [field for field in CLASSMATE_ALLOWED_FIELDS if field in value]

    def validate_currentBranding(self, value):
        if not isinstance(value, dict) or not all(isinstance(v, str) for v in value.values()):
            raise serializers.ValidationError("Must be an object with text values.")
        return value

    def validate_defaultLanguage(self, value):
        if value not in self.instance.enabled_languages:
            enabled = ", ".join(self.instance.enabled_languages)
            raise serializers.ValidationError(f"Not an enabled language. Use one of: {enabled}.")
        return value
