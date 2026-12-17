from rest_framework.permissions import BasePermission


class IsPlatformAdmin(BasePermission):
    """Only the people who run the whole service (`User.is_platform_admin`).

    Platform endpoints live under /api/platform/ and are not tied to one school, so they do
    not use the role/membership permission of the school API.
    """

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and user.is_platform_admin)
