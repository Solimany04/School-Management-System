"""Routes under /api/platform/: for the people who run the whole service, not one school.

New platform endpoints (school management, permission requests, ...) register here.
"""

from rest_framework.routers import SimpleRouter

from apps.audit.views import PlatformAuditLogViewSet

router = SimpleRouter()
router.register("audit-log", PlatformAuditLogViewSet, basename="platform-audit-log")

urlpatterns = router.urls
