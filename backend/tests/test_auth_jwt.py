import pytest
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import RoleKind
from tests.conftest import PASSWORD

ROLES = [r.value for r in RoleKind]


def obtain(api, role):
    return api.post("/api/auth/token/", {"username": f"{role}1", "password": PASSWORD}).json()


@pytest.mark.parametrize("role", ROLES)
def test_token_contains_role_claim(api, users, role):
    tokens = obtain(api, role)
    assert set(tokens) == {"access", "refresh"}
    assert AccessToken(tokens["access"])["role"] == role


def test_token_bad_credentials_401(api, users):
    response = api.post("/api/auth/token/", {"username": "admin1", "password": "nope"})
    assert response.status_code == 401


@pytest.mark.parametrize("role", ROLES)
def test_bearer_token_authenticates_me(api, users, role):
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {obtain(api, role)['access']}")
    response = api.get("/api/auth/me/")
    assert response.status_code == 200
    assert response.json()["role"] == role


def test_bad_bearer_token_rejected(api, users):
    api.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
    # 403 not 401: Session is the first auth class, so DRF has no WWW-Authenticate to send.
    assert api.get("/api/auth/me/").status_code == 403


def test_refresh_rotates_and_old_refresh_is_rejected(api, users):
    old = obtain(api, "teacher")["refresh"]
    response = api.post("/api/auth/token/refresh/", {"refresh": old})
    assert response.status_code == 200
    assert response.json()["refresh"] != old  # rotation: a new refresh token
    # BLACKLIST_AFTER_ROTATION: the old one is now revoked
    assert api.post("/api/auth/token/refresh/", {"refresh": old}).status_code == 401
    assert (
        api.post("/api/auth/token/refresh/", {"refresh": response.json()["refresh"]}).status_code
        == 200
    )


def test_blacklist_endpoint_revokes_refresh(api, users):
    refresh = obtain(api, "admin")["refresh"]
    assert api.post("/api/auth/token/blacklist/", {"refresh": refresh}).status_code == 200
    assert api.post("/api/auth/token/refresh/", {"refresh": refresh}).status_code == 401


def test_anonymous_cannot_use_garbage_refresh(api):
    assert api.post("/api/auth/token/refresh/", {"refresh": "x"}).status_code == 401
