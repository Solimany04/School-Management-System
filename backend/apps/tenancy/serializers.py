"""Permission request API shapes (camelCase). The school side and the platform side share them."""

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.accounts.serializers import SchoolRefSerializer

from .actions import all_actions, get_action
from .models import PermissionRequest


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
