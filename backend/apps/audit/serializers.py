"""Audit log API shapes: read-only, camelCase like the rest of the API."""

from rest_framework import serializers

from .models import AuditLog


class ActorSerializer(serializers.Serializer):
    # `id` is null once the user account was deleted; `label` (the username then) stays.
    id = serializers.IntegerField(source="actor_user_id", allow_null=True, read_only=True)
    label = serializers.CharField(source="actor_label", read_only=True)


class AuditLogSerializer(serializers.ModelSerializer):
    schoolId = serializers.IntegerField(source="school_id", read_only=True, allow_null=True)
    targetType = serializers.CharField(source="target_type", read_only=True)
    targetId = serializers.CharField(source="target_id", read_only=True)
    targetLabel = serializers.CharField(source="target_label", read_only=True)
    actor = ActorSerializer(source="*", read_only=True)
    actingAsMembershipId = serializers.IntegerField(
        source="acting_as_membership_id", read_only=True, allow_null=True
    )
    requestId = serializers.CharField(source="request_id", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id", "at", "schoolId", "action", "targetType", "targetId", "targetLabel", "actor",
            "actingAsMembershipId", "before", "after", "ip", "requestId",
        ]  # fmt: skip
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        # IP addresses are personal data. School managers don't need them, and on the public
        # demo one visitor could otherwise see another's. Hidden unless the view opts in.
        if not self.context.get("show_ip", False):
            data["ip"] = None
        return data
