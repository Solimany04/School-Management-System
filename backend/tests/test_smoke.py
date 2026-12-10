"""Smoke tests: the project boots and its public endpoints answer."""

from unittest.mock import patch

import pytest
from django.db.utils import OperationalError

from config import __version__


# The `client` fixture is Django's test client; `django_db` allows DB access (a temporary test DB).
@pytest.mark.django_db
def test_health_ok(client):
    response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__}


def test_health_reports_db_down(client):
    with patch("apps.core.views.connection.ensure_connection", side_effect=OperationalError):
        response = client.get("/api/health/")
    assert response.status_code == 503
    assert response.json() == {"status": "db_unavailable", "version": __version__}


def test_schema_is_served(client):
    response = client.get("/api/schema/")
    assert response.status_code == 200


def test_swagger_docs_are_served(client):
    response = client.get("/api/docs/")
    assert response.status_code == 200
