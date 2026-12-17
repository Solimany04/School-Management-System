"""Routes under /api/platform/: for the people who run the whole service, not one school.

New platform endpoints (school management, permission requests, ...) register here.
"""

from rest_framework.routers import SimpleRouter

from apps.audit.views import PlatformAuditLogViewSet

from .platform_views import PlatformPermissionRequestViewSet, PlatformSchoolViewSet

router = SimpleRouter()
router.register("audit-log", PlatformAuditLogViewSet, basename="platform-audit-log")
router.register("schools", PlatformSchoolViewSet, basename="platform-schools")
router.register(
    "permission-requests", PlatformPermissionRequestViewSet, basename="platform-permission-request"
)

urlpatterns = router.urls
