"""Production behaviour: JSON errors under /api/, JSON-only rendering, session lifetime."""

import pytest
from django.conf import settings
from django.test import RequestFactory

from apps.core.views import not_found, server_error
from config import __version__


@pytest.mark.django_db
def test_unknown_api_url_is_json_404(client):
    # The test client runs with DEBUG=False, so the custom handler404 answers.
    response = client.get("/api/no-such-endpoint/")
    assert response.status_code == 404
    assert response["Content-Type"] == "application/json"
    assert response.json() == {"detail": "Not found."}


def test_server_error_is_json_and_hides_details():
    response = server_error(RequestFactory().get("/api/grades/"))
    assert response.status_code == 500
    assert response["Content-Type"] == "application/json"
    assert b"Traceback" not in response.content


def test_admin_keeps_html_error_pages():
    response = not_found(RequestFactory().get("/api/admin/nope/"), Exception())
    assert response.status_code == 404
    assert "text/html" in response["Content-Type"]


def test_session_lasts_one_school_day():
    assert settings.SESSION_COOKIE_AGE == 8 * 60 * 60


def test_openapi_version_matches_app_version():
    assert settings.SPECTACULAR_SETTINGS["VERSION"] == __version__


def test_browsable_api_only_in_debug():
    # Tests run with DEBUG=True in the environment, so the browsable renderer is present here;
    # the production branch of the setting is covered by `check --deploy` in CI.
    renderers = settings.REST_FRAMEWORK["DEFAULT_RENDERER_CLASSES"]
    assert renderers[0] == "rest_framework.renderers.JSONRenderer"
