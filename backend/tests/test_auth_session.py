import pytest
from rest_framework.test import APIClient
from rest_framework.throttling import ScopedRateThrottle

from apps.accounts.models import RoleKind
from tests.conftest import PASSWORD

ME_KEYS = {
    "id", "username", "role", "first_name", "last_name", "email",
    "isPlatformAdmin", "school", "membershipId", "memberships",
}  # fmt: skip
ROLES = [r.value for r in RoleKind]


def test_csrf_sets_cookie_for_anonymous(api):
    response = api.get("/api/auth/csrf/")
    assert response.status_code == 204
    assert "csrftoken" in response.cookies


@pytest.mark.parametrize("role", ROLES)
def test_csrf_works_for_every_role(api, users, role):
    api.force_login(users[role])
    assert api.get("/api/auth/csrf/").status_code == 204


@pytest.mark.parametrize("role", ROLES)
def test_login_success_returns_me_payload(api, users, role):
    response = api.post("/api/auth/login/", {"username": f"{role}1", "password": PASSWORD})
    assert response.status_code == 200
    assert set(response.json()) == ME_KEYS
    assert response.json()["role"] == role
    assert "sessionid" in response.cookies


@pytest.mark.parametrize("username", ["teacher1", "ghost"])
def test_login_bad_credentials_is_generic_400(api, users, username):
    response = api.post("/api/auth/login/", {"username": username, "password": "wrong"})
    assert response.status_code == 400
    assert response.json() == {"detail": "Invalid username or password."}
    assert "sessionid" not in response.cookies


def test_login_missing_fields_400(api, users):
    assert api.post("/api/auth/login/", {"username": "teacher1"}).status_code == 400


def test_login_inactive_user_rejected(api, users):
    users["student"].is_active = False
    users["student"].save()
    response = api.post("/api/auth/login/", {"username": "student1", "password": PASSWORD})
    assert response.status_code == 400


def test_login_requires_csrf_token(csrf_api, users):
    body = {"username": "admin1", "password": PASSWORD}
    assert csrf_api.post("/api/auth/login/", body).status_code == 403


def test_full_browser_flow_with_csrf(csrf_api, users):
    # 1. get the cookie, 2. send it back in the header, 3. use the session.
    token = csrf_api.get("/api/auth/csrf/").cookies["csrftoken"].value
    body = {"username": "teacher1", "password": PASSWORD}
    response = csrf_api.post("/api/auth/login/", body, HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 200
    assert csrf_api.get("/api/auth/me/").json()["role"] == "teacher"
    # logout is a POST by a logged-in user, so CSRF is enforced there too
    assert csrf_api.post("/api/auth/logout/").status_code == 403
    token = csrf_api.cookies["csrftoken"].value  # login rotated the token
    assert csrf_api.post("/api/auth/logout/", HTTP_X_CSRFTOKEN=token).status_code == 204
    assert csrf_api.get("/api/auth/me/").status_code == 403


@pytest.mark.parametrize("role", ROLES)
def test_logout_authenticated(api, users, role):
    api.force_login(users[role])
    assert api.post("/api/auth/logout/").status_code == 204
    assert api.get("/api/auth/me/").status_code == 403  # session is gone


def test_logout_anonymous_denied(api):
    assert api.post("/api/auth/logout/").status_code == 403


@pytest.mark.parametrize("role", ROLES)
def test_me_returns_own_user(api, users, role):
    api.force_login(users[role])
    response = api.get("/api/auth/me/")
    assert response.status_code == 200
    assert response.json()["role"] == role
    assert response.json()["id"] == users[role].id


def test_me_anonymous_is_403(api):
    # DRF picks the status from the FIRST authentication class. SessionAuthentication sends no
    # WWW-Authenticate header, so "not logged in" is 403, not 401. Frontend: treat both alike.
    assert api.get("/api/auth/me/").status_code == 403


def test_login_is_throttled(users, monkeypatch):
    # DRF reads the rates into a class attribute at import time, so patch that dict.
    rates = {**ScopedRateThrottle.THROTTLE_RATES, "login": "2/min"}
    monkeypatch.setattr(ScopedRateThrottle, "THROTTLE_RATES", rates)
    body = {"username": "admin1", "password": "wrong"}
    codes = [APIClient().post("/api/auth/login/", body).status_code for _ in range(3)]
    assert codes == [400, 400, 429]
