"""Top-level URL routes. Everything lives under /api/ (production only routes /api/* to Django)."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

urlpatterns = [
    path(
        "api/",
        include(
            [
                path("", include("apps.core.urls")),  # api/health/
                path("auth/", include("apps.accounts.urls")),  # api/auth/...
                path("", include("apps.academics.urls")),  # api/grades|subjects|classes/
                path("", include("apps.people.urls")),  # api/teachers|students|parents/
                path("", include("apps.communication.urls")),  # api/events|announcements/
                path("", include("apps.audit.urls")),  # api/audit-log/
                path("", include("apps.tenancy.urls")),  # api/school/, api/permission-requests/
                path("platform/", include("apps.tenancy.platform_urls")),  # api/platform/...
                path("lookups/", include("apps.academics.lookup_urls")),  # dropdown options
                path("dashboard/", include("apps.academics.dashboard_urls")),  # aggregates
                path("admin/", admin.site.urls),  # Django admin site
                # OpenAPI schema (machine readable) and Swagger UI (human readable).
                # Public for now so the docs are viewable without logging in.
                path(
                    "schema/",
                    SpectacularAPIView.as_view(permission_classes=[AllowAny]),
                    name="schema",
                ),
                path(
                    "docs/",
                    SpectacularSwaggerView.as_view(
                        url_name="schema", permission_classes=[AllowAny]
                    ),
                    name="docs",
                ),
            ]
        ),
    ),
]

# Django's own 404/500 pages are HTML. API clients expect JSON, so under /api/ we answer in the
# same {"detail": ...} shape DRF uses. Only active when DEBUG=False (production, tests).
handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
