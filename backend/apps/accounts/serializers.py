from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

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


class RoleTokenObtainPairSerializer(TokenObtainPairSerializer):
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        # Extra claim: services can read the kind of the user's first membership without a DB
        # hit. It is only a hint; every request re-validates the membership (tenancy.context).
        valid = valid_memberships(user)
        kind = kind_for(valid[0].role.portal, valid[0].role.reach) if valid else None
        token["role"] = str(kind) if kind else (PLATFORM_ROLE if user.is_platform_admin else None)
        return token
