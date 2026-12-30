from django.contrib.auth.models import update_last_login
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer, TokenObtainSerializer
from rest_framework_simplejwt.settings import api_settings

from apps.tenancy.context import get_context, kind_for, valid_memberships

from .models import User

PLATFORM_ROLE = "platform"


def role_label(ctx) -> str | None:
    """The `role` value clients see: the kind of the active membership, else "platform" for a
    platform admin without a school, else null."""
    if ctx.kind:
        return str(ctx.kind)
    if ctx.membership is None and ctx.is_platform_admin:
        return PLATFORM_ROLE
    return None


class SchoolRefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    slug = serializers.CharField()
    name = serializers.CharField(source="display_name")


class RoleRefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    code = serializers.CharField()
    name = serializers.CharField(source="display_name")
    portal = serializers.CharField()
    reach = serializers.CharField()


class MembershipSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    school = SchoolRefSerializer()
    role = RoleRefSerializer()


class UserSerializer(serializers.ModelSerializer):
    """The `me` payload. Read-only: it is only ever used to show the current user.

    The old fields keep their names; `role` is now the kind of the ACTIVE membership. The new
    camelCase fields say which school the user is acting in and which others they may switch to
    (`POST /api/auth/act-as/`). Needs `context["request"]` to know the active membership.
    """

    role = serializers.SerializerMethodField()
    isPlatformAdmin = serializers.BooleanField(source="is_platform_admin", read_only=True)
    school = serializers.SerializerMethodField()
    membershipId = serializers.SerializerMethodField()
    memberships = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id", "username", "role", "first_name", "last_name", "email",
            "isPlatformAdmin", "school", "membershipId", "memberships",
        ]  # fmt: skip
        read_only_fields = fields

    def _ctx(self):
        return get_context(self.context["request"])

    def get_role(self, user) -> str | None:
        return role_label(self._ctx())

    def get_school(self, user) -> dict | None:
        school = self._ctx().school
        return SchoolRefSerializer(school).data if school else None

    def get_membershipId(self, user) -> int | None:
        membership = self._ctx().membership
        return membership.pk if membership else None

    def get_memberships(self, user) -> list[dict]:
        return MembershipSerializer(self._ctx().memberships, many=True).data


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class ActAsSerializer(serializers.Serializer):
    membershipId = serializers.IntegerField()


class RoleTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Login for services. Optional `membershipId` picks the school; default = the first one."""

    membershipId = serializers.IntegerField(required=False, write_only=True)

    @classmethod
    def get_token(cls, user, membership=None):
        token = super().get_token(user)
        # Extra claims: services can read the school and kind without a DB hit. They are only
        # hints; every request re-validates the membership (see tenancy.context).
        token["membership_id"] = membership.pk if membership else None
        kind = None
        if membership:
            kind = kind_for(membership.role.portal, membership.role.reach)
        token["role"] = str(kind) if kind else (PLATFORM_ROLE if user.is_platform_admin else None)
        return token

    def validate(self, attrs):
        membership_id = attrs.pop("membershipId", None)
        # Skip TokenObtainPairSerializer.validate (it would build a token for the user alone):
        # TokenObtainSerializer.validate only checks username + password and sets self.user.
        TokenObtainSerializer.validate(self, attrs)
        valid = valid_memberships(self.user)
        if membership_id is None:
            membership = valid[0] if valid else None
        else:
            membership = next((m for m in valid if m.pk == membership_id), None)
            if membership is None:  # someone else's, ended, suspended or unknown: same answer
                raise serializers.ValidationError({"membershipId": ["Invalid membership."]})
        self.membership = membership  # the view reads it for the audit log
        refresh = self.get_token(self.user, membership)
        if api_settings.UPDATE_LAST_LOGIN:
            update_last_login(None, self.user)
        return {"refresh": str(refresh), "access": str(refresh.access_token)}
