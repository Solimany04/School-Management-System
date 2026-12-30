from rest_framework import viewsets

from apps.accounts.models import RoleKind
from apps.core.api import RolePermission
from apps.tenancy.context import get_context
from apps.tenancy.permissions import IsPlatformAdmin

from .filters import AuditLogFilter, PlatformAuditLogFilter
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/audit-log/: the history of the caller's school (managers only).

    Read-only by construction: a ReadOnlyModelViewSet has no create/update/delete routes.
    `write_roles` is empty so RolePermission would also refuse a write if one were ever added.
    """

    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    filterset_class = AuditLogFilter
    permission_classes = [RolePermission]
    read_roles = (RoleKind.ADMIN,)
    write_roles = ()
    ordering_fields = ["at"]

    def get_queryset(self):
        qs = super().get_queryset()
        if getattr(self, "swagger_fake_view", False):  # drf-spectacular building the schema
            return qs.none()
        return qs.for_user(get_context(self.request))

    def can_write_object(self, ctx, obj):
        return False


class PlatformAuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """GET /api/platform/audit-log/: every school's history plus platform-level events."""

    queryset = AuditLog.objects.all()
    serializer_class = AuditLogSerializer
    filterset_class = PlatformAuditLogFilter
    permission_classes = [IsPlatformAdmin]
    ordering_fields = ["at"]

    def get_serializer_context(self):
        context = super().get_serializer_context()
        # Only a normal platform admin sees IPs; the public read-only demo account does not.
        user = getattr(self.request, "user", None)
        context["show_ip"] = not getattr(user, "is_demo_readonly", True)
        return context
