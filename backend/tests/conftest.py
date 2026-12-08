import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.accounts.models import Role, User

PASSWORD = "s3cret-Pass!"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Throttle counters live in the cache; clear it so tests don't affect each other.
    cache.clear()


@pytest.fixture(autouse=True)
def _fast_hasher(settings):
    # The default password hasher is deliberately slow; use a fast one in tests.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def make_user(db):
    """Factory fixture: `make_user("teacher")` creates and returns a user with that role."""

    def _make(role, **extra):
        return User.objects.create_user(
            username=extra.pop("username", f"{role}1"), password=PASSWORD, role=role, **extra
        )

    return _make


@pytest.fixture
def users(make_user):
    """One user per role, keyed by role value."""
    return {role.value: make_user(role.value) for role in Role}


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def csrf_api():
    """A client that enforces CSRF like a real browser (the default test clients skip it)."""
    return APIClient(enforce_csrf_checks=True)
