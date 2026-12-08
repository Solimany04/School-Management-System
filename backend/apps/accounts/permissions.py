from rest_framework.permissions import BasePermission

from .models import Role


def HasRole(*roles):  # used like a class: permission_classes = [HasRole("admin")]
    """Build a DRF permission class allowing only authenticated users with one of `roles`."""

    class _HasRole(BasePermission):
        def has_permission(self, request, view):
            user = request.user
            return bool(user and user.is_authenticated and user.role in roles)

    _HasRole.__name__ = f"HasRole_{'_'.join(roles)}"
    return _HasRole


IsAdmin = HasRole(Role.ADMIN)
IsTeacher = HasRole(Role.TEACHER)
IsStudent = HasRole(Role.STUDENT)
IsParent = HasRole(Role.PARENT)
