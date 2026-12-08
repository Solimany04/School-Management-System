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
