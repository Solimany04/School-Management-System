"""The platform admin's schools API: who may call it, creating a school, suspending one."""

import pytest

from apps.accounts.models import RoleKind, User
from apps.audit.models import AuditLog
from apps.tenancy.models import Membership, PermissionRequest, Role, School, SchoolSettings
from apps.tenancy.services import create_school
from tests.conftest import PASSWORD

STRONG = "Str0ng-Manager-Pass!"


@pytest.fixture
def platform_admin(db):
    return User.objects.create_user(username="root", password=PASSWORD, is_platform_admin=True)


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


def new_school_body(**overrides):
    body = {
        "slug": "nile",
        "name": {"en": "Nile School", "ar": "مدرسة النيل"},
        "timezone": "Africa/Cairo",
        "contractStart": "2026-09-01",
        "contractEnd": "2027-06-30",
        "manager": {
            "username": "nile_manager",
            "password": STRONG,
            "firstName": "Mona",
            "lastName": "Said",
            "email": "mona@nile.example",
        },
    }
    return {**body, **overrides}


# ------------------------------------------------------------------ who may call /api/platform/


PLATFORM_URLS = [
    "/api/platform/schools/",
    "/api/platform/schools/1/",
    "/api/platform/permission-requests/",
    "/api/platform/permission-requests/1/",
    "/api/platform/audit-log/",
]


@pytest.mark.parametrize("kind", [k.value for k in RoleKind])
def test_school_users_get_403_on_every_platform_route(kind, users, client_for):
    client = client_for(users[kind])
    for url in PLATFORM_URLS:
        assert client.get(url).status_code == 403, (kind, url)
    assert (
        client.post("/api/platform/schools/", new_school_body(), format="json").status_code == 403
    )
    assert client.post("/api/platform/permission-requests/1/approve/").status_code == 403
    assert client.post("/api/platform/permission-requests/1/execute/").status_code == 403


def test_anonymous_gets_401_or_403_on_every_platform_route(api):
    for url in PLATFORM_URLS:
        assert api.get(url).status_code in (401, 403), url
    assert api.post("/api/platform/schools/", {}, format="json").status_code in (401, 403)


def test_a_platform_admin_gets_403_on_school_routes(platform_admin, client_for):
    client = client_for(platform_admin)
    assert client.get("/api/grades/").status_code == 403
    assert client.get("/api/permission-requests/").status_code == 403


def test_me_reports_role_platform(platform_admin, client_for):
    body = client_for(platform_admin).get("/api/auth/me/").json()
    assert body["role"] == "platform"
    assert body["isPlatformAdmin"] is True and body["school"] is None


# --------------------------------------------------------------------- list / retrieve / update


def test_list_shape_filters_and_search(platform_admin, school, school_b, client_for, users):
    school_b.status = School.Status.SUSPENDED
    school_b.save()
    client = client_for(platform_admin)
    data = client.get("/api/platform/schools/").json()
    assert data["count"] == 2
    first = data["results"][0]
    assert set(first) == {
        "id", "slug", "name", "status", "timezone", "contractStart", "contractEnd",
        "memberCount", "createdAt",
    }  # fmt: skip
    assert first["memberCount"] == len(users)  # one active membership per kind in school A
    ids = lambda r: [s["slug"] for s in r.json()["results"]]  # noqa: E731
    assert ids(client.get("/api/platform/schools/?status=suspended")) == ["school-b"]
    assert ids(client.get("/api/platform/schools/?search=school-a")) == ["school-a"]
    assert ids(client.get("/api/platform/schools/?search=School B")) == ["school-b"]  # by name
    assert client.get(f"/api/platform/schools/{school.pk}/").json()["slug"] == "school-a"


def test_schools_cannot_be_deleted_or_replaced(platform_admin, school, client_for):
    client = client_for(platform_admin)
    url = f"/api/platform/schools/{school.pk}/"
    assert client.delete(url).status_code == 405
    assert client.put(url, {}, format="json").status_code == 405
    assert School.objects.filter(pk=school.pk).exists()


def test_patch_updates_fields_and_writes_an_audit_row(platform_admin, school, client_for):
    res = client_for(platform_admin).patch(
        f"/api/platform/schools/{school.pk}/",
        {"name": {"en": "Renamed"}, "timezone": "Europe/London", "contractEnd": "2030-01-01"},
        format="json",
    )
    assert res.status_code == 200, res.json()
    school.refresh_from_db()
    assert (school.name, school.timezone) == ({"en": "Renamed"}, "Europe/London")
    row = AuditLog.objects.get(action="platform.school.update")
    assert (row.school, row.actor_user, row.acting_as_membership) == (school, platform_admin, None)
    assert row.after["timezone"] == "Europe/London" and row.before["timezone"] == "Africa/Cairo"


@pytest.mark.parametrize(
    "body",
    [
        {"status": "deleted"},
        {"timezone": "Mars/Base"},
        {"name": {"en": "  "}},
        {"name": "plain text"},
        {"contractStart": "2027-01-01", "contractEnd": "2026-01-01"},
    ],
)
def test_patch_rejects_bad_values(body, platform_admin, school, client_for):
    res = client_for(platform_admin).patch(
        f"/api/platform/schools/{school.pk}/", body, format="json"
    )
    assert res.status_code == 400


def test_the_slug_cannot_be_changed(platform_admin, school, client_for):
    client_for(platform_admin).patch(
        f"/api/platform/schools/{school.pk}/", {"slug": "other"}, format="json"
    )
    school.refresh_from_db()
    assert school.slug == "school-a"


# ----------------------------------------------------------------------------- create


def test_create_school_builds_everything_and_the_manager_can_log_in(
    platform_admin, client_for, api
):
    res = client_for(platform_admin).post(
        "/api/platform/schools/", new_school_body(), format="json"
    )
    assert res.status_code == 201, res.json()
    body = res.json()
    school = School.objects.get(slug="nile")
    assert body["id"] == school.pk and body["memberCount"] == 1
    assert body["name"] == {"en": "Nile School", "ar": "مدرسة النيل"}
    assert SchoolSettings.objects.filter(school=school).exists()
    assert set(Role.objects.filter(school=school).values_list("code", flat=True)) == {
        "manager", "teacher", "guardian", "student",
    }  # fmt: skip
    manager = User.objects.get(username="nile_manager")
    assert body["managerUserId"] == manager.pk
    membership = Membership.objects.get(user=manager)
    assert (membership.school, membership.role.code, membership.is_active) == (
        school, "manager", True,
    )  # fmt: skip
    assert not manager.is_platform_admin

    # The new manager signs in and sees an empty school.
    login = api.post(
        "/api/auth/login/", {"username": "nile_manager", "password": STRONG}, format="json"
    )
    assert login.status_code == 200 and login.json()["role"] == "admin"
    assert login.json()["school"]["slug"] == "nile"
    assert api.get("/api/students/").json()["count"] == 0
    assert api.get("/api/grades/").json()["count"] == 0

    row = AuditLog.objects.get(action="platform.school.create")
    assert (row.school, row.actor_user, row.acting_as_membership) == (school, platform_admin, None)
    assert STRONG not in str(row.after) and "password" not in str(row.after)


def test_duplicate_slug_is_a_400(platform_admin, school, client_for):
    res = client_for(platform_admin).post(
        "/api/platform/schools/", new_school_body(slug="school-a"), format="json"
    )
    assert res.status_code == 400 and "slug" in res.json()
    assert User.objects.filter(username="nile_manager").count() == 0


@pytest.mark.parametrize("password", ["short", "password", "12345678901", "nile_manager"])
def test_weak_password_is_a_400_and_nothing_is_created(password, platform_admin, client_for):
    body = new_school_body()
    body["manager"]["password"] = password
    res = client_for(platform_admin).post("/api/platform/schools/", body, format="json")
    assert res.status_code == 400 and "password" in res.json()["manager"]
    assert not School.objects.filter(slug="nile").exists()
    assert not User.objects.filter(username="nile_manager").exists()


def test_a_taken_manager_username_is_a_400(platform_admin, users, client_for):
    body = new_school_body()
    body["manager"]["username"] = users["teacher"].username
    res = client_for(platform_admin).post("/api/platform/schools/", body, format="json")
    assert res.status_code == 400 and "username" in res.json()["manager"]
    assert not School.objects.filter(slug="nile").exists()


@pytest.mark.parametrize("name", [{}, {"en": ""}, "x", None])
def test_a_school_needs_a_name_in_some_language(name, platform_admin, client_for):
    res = client_for(platform_admin).post(
        "/api/platform/schools/", new_school_body(name=name), format="json"
    )
    assert res.status_code == 400


def test_a_failure_halfway_rolls_everything_back(platform_admin, client_for, monkeypatch):
    # The audit row is the LAST step; if it fails, the school, roles and manager must vanish.
    def boom(*args, **kwargs):
        raise RuntimeError("audit down")

    monkeypatch.setattr("apps.tenancy.platform_views.record", boom)
    with pytest.raises(RuntimeError):
        client_for(platform_admin).post("/api/platform/schools/", new_school_body(), format="json")
    assert not School.objects.filter(slug="nile").exists()
    assert not User.objects.filter(username="nile_manager").exists()
    assert not Role.objects.filter(school__slug="nile").exists()


# --------------------------------------------------------------------- suspend / activate


def test_suspending_a_school_blocks_its_members_and_activating_restores_them(
    platform_admin, school_b, make_user, client_for
):
    teacher = make_user("teacher", username="teacher_b", school=school_b)
    me = client_for(teacher)
    assert me.get("/api/lessons/").status_code == 200

    admin_client = client_for(platform_admin)
    url = f"/api/platform/schools/{school_b.pk}/"
    res = admin_client.patch(url, {"status": "suspended"}, format="json")
    assert res.status_code == 200 and res.json()["status"] == "suspended"
    assert me.get("/api/lessons/").status_code == 403

    assert admin_client.patch(url, {"status": "active"}, format="json").status_code == 200
    assert me.get("/api/lessons/").status_code == 200
    updates = AuditLog.objects.filter(action="platform.school.update", school=school_b)
    assert updates.count() == 2


@pytest.mark.parametrize("slug", ["2026", "0", "123-456"])
def test_a_slug_needs_at_least_one_letter(slug, platform_admin, client_for):
    res = client_for(platform_admin).post(
        "/api/platform/schools/", new_school_body(slug=slug), format="json"
    )
    assert res.status_code == 400
    assert "A slug needs at least one letter." in str(res.json())


def test_the_model_refuses_an_all_digit_slug_too(db):
    from django.core.exceptions import ValidationError

    from apps.tenancy.models import School

    with pytest.raises(ValidationError, match="at least one letter"):
        School(slug="2026", name={"en": "x"}).full_clean()
    School(slug="school-2026", name={"en": "x"}).full_clean(validate_unique=False)


# ------------------------------------------------------------------ the read-only demo account


@pytest.fixture
def demo_platform(db):
    return User.objects.create_user(
        username="platform-demo", password=PASSWORD, is_platform_admin=True, is_demo_readonly=True
    )


def test_read_only_demo_account_can_read_but_change_nothing(
    demo_platform, school_b, users, client_for
):
    pending = PermissionRequest.objects.create(
        school=school_b,
        requested_by=Membership.objects.get(user=users["admin"]),
        action_type="reset_password",
        reason="Forgot it.",
    )
    client = client_for(demo_platform)
    school_url = f"/api/platform/schools/{school_b.pk}/"
    request_url = f"/api/platform/permission-requests/{pending.pk}/"
    for url in [*PLATFORM_URLS[::2], school_url, request_url]:
        assert client.get(url).status_code == 200, url

    writes = [
        client.post("/api/platform/schools/", new_school_body(), format="json"),
        client.patch(school_url, {"status": "suspended"}, format="json"),
        client.put(school_url, {}, format="json"),
        client.delete(school_url),
        client.post(f"{request_url}approve/", {}, format="json"),
        client.post(f"{request_url}reject/", {"note": "no"}, format="json"),
        client.post(f"{request_url}execute/", {}, format="json"),
    ]
    for response in writes:
        assert response.status_code == 403, response.request["PATH_INFO"]
        assert response.json() == {"detail": "The demo platform account is read-only."}
    assert not School.objects.filter(slug="nile").exists()
    school_b.refresh_from_db()
    pending.refresh_from_db()
    assert (school_b.status, pending.status) == ("active", "pending")


def test_only_the_read_only_demo_account_gets_no_ip_in_the_audit_log(
    platform_admin, demo_platform, client_for
):
    AuditLog.objects.create(action="create", ip="203.0.113.9")
    for user, expected in ((platform_admin, "203.0.113.9"), (demo_platform, None)):
        client = client_for(user)
        rows = client.get("/api/platform/audit-log/?action=create").json()["results"]
        assert [row["ip"] for row in rows] == [expected]
        one = client.get(f"/api/platform/audit-log/{rows[0]['id']}/").json()
        assert one["ip"] == expected
