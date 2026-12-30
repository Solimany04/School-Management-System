from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsPlatformAdmin(BasePermission):
    """Only the people who run the whole service (`User.is_platform_admin`).

    Platform endpoints live under /api/platform/ and are not tied to one school, so they do
    not use the role/membership permission of the school API. A read-only demo account
    (`User.is_demo_readonly`) may only use safe methods, on every platform view.
    """

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated and user.is_platform_admin):
            return False
        if user.is_demo_readonly and request.method not in SAFE_METHODS:
            self.message = "The demo platform account is read-only."  # DRF builds one per request
            return False
        return True
