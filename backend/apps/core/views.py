from django.db import connection
from django.db.utils import OperationalError
from django.http import JsonResponse
from django.views import defaults
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from config import __version__

# Describes the JSON shape for the OpenAPI docs (Swagger).
HealthResponse = inline_serializer(
    "Health", {"status": serializers.CharField(), "version": serializers.CharField()}
)


# @extend_schema documents the endpoint for Swagger; @api_view turns the function into a DRF view.
@extend_schema(responses={200: HealthResponse, 503: HealthResponse})
@api_view(["GET"])
@authentication_classes([])  # no login needed, so skip authentication entirely
@permission_classes([AllowAny])  # override the project-wide IsAuthenticated default
def health(request):
    """Liveness/readiness check: 200 if the app and database are reachable, else 503."""
    try:
        connection.ensure_connection()  # opens a DB connection if none exists; cheap
    except OperationalError:
        return Response(
            {"status": "db_unavailable", "version": __version__},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return Response({"status": "ok", "version": __version__})


def _wants_html(request) -> bool:
    """The Django admin is an HTML site; everything else under /api/ is the JSON API."""
    return request.path.startswith("/api/admin/")


def not_found(request, exception=None):
    """404 for any URL no route matches (DRF views make their own 404s)."""
    if _wants_html(request):
        return defaults.page_not_found(request, exception)
    return JsonResponse({"detail": "Not found."}, status=404)


def server_error(request):
    """500 for an unhandled exception. Never leaks the error; details go to the logs."""
    if _wants_html(request):
        return defaults.server_error(request)
    return JsonResponse({"detail": "Server error."}, status=500)
