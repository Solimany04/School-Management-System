"""Permission requests: filing, the registry's rules, the state machine and the full flow."""

import json

import pytest
from django.db import IntegrityError, connection, transaction

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.tenancy.actions import Action, ActionResult, AuditEntry, all_actions, get_action, register
from apps.tenancy.models import Membership, PermissionRequest
from apps.tenancy.services import create_school
from tests.conftest import PASSWORD, join

URL = "/api/permission-requests/"
PLATFORM = "/api/platform/permission-requests/"


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


@pytest.fixture
def platform_admin(db):
    return User.objects.create_user(username="root", password=PASSWORD, is_platform_admin=True)


@pytest.fixture
def manager(make_user):
    return make_user("admin", username="manager_a")


@pytest.fixture
def shared_teacher(make_user, school, school_b):
    """A teacher with an active membership in BOTH schools."""
    user = make_user("teacher", username="shared", school=school)
    join(user, "teacher", school_b)
    return user


def file_request(client, user_id, reason="Locked out", **extra):
    body = {"actionType": "reset_password", "target": {"userId": user_id}, "reason": reason}
    return client.post(URL, {**body, **extra}, format="json")


@pytest.fixture
def filed(manager, shared_teacher, client_for):
    """A pending reset_password request of school A for `shared_teacher`."""
    res = file_request(client_for(manager), shared_teacher.pk)
    assert res.status_code == 201, res.json()
    return PermissionRequest.objects.get(pk=res.json()["id"])


@pytest.fixture
def approved(filed, platform_admin, client_for):
    res = client_for(platform_admin).post(f"{PLATFORM}{filed.pk}/approve/", {"note": "ok"})
    assert res.status_code == 200
    return filed


# --------------------------------------------------------------------------- filing


def test_a_manager_files_a_pending_request(manager, shared_teacher, school, client_for):
    res = file_request(client_for(manager), shared_teacher.pk)
    assert res.status_code == 201
    body = res.json()
    assert body["status"] == "pending" and body["actionType"] == "reset_password"
    assert body["target"] == {"userId": shared_teacher.pk} and body["schoolId"] == school.pk
    assert body["requestedBy"] == {"id": manager.pk, "label": "manager_a"}
    assert body["decidedBy"] is None and body["executedAt"] is None and body["result"] is None
    obj = PermissionRequest.objects.get()
    assert obj.requested_by == Membership.objects.get(user=manager)
    row = AuditLog.objects.get(action="permission_request.create")
    assert (row.school, row.actor_user, row.target_id) == (school, manager, str(obj.pk))


def test_only_managers_use_the_school_endpoints(users, shared_teacher, client_for):
    for kind in ("teacher", "student", "parent"):
        client = client_for(users[kind])
        assert client.get(URL).status_code == 403
        assert file_request(client, shared_teacher.pk).status_code == 403
        assert client.get(f"{URL}action-types/").status_code == 403


def test_action_types_are_listed(manager, client_for):
    res = client_for(manager).get(f"{URL}action-types/")
    assert res.status_code == 200
    assert res.json()[0]["code"] == "reset_password" and res.json()[0]["label"]


def test_list_filters_and_no_update_or_delete(manager, filed, client_for):
    client = client_for(manager)
    assert client.get(URL).json()["count"] == 1
    assert client.get(URL, {"status": "approved"}).json()["count"] == 0
    assert client.get(URL, {"actionType": "reset_password"}).json()["count"] == 1
    assert client.get(f"{URL}{filed.pk}/").json()["id"] == filed.pk
    assert client.patch(f"{URL}{filed.pk}/", {"reason": "x"}, format="json").status_code == 405
    assert client.delete(f"{URL}{filed.pk}/").status_code == 405


@pytest.mark.parametrize("reason", ["", "   "])
def test_a_reason_is_required(reason, manager, shared_teacher, client_for):
    assert file_request(client_for(manager), shared_teacher.pk, reason=reason).status_code == 400


def test_unknown_action_type_is_a_400(manager, client_for):
    res = client_for(manager).post(
        URL, {"actionType": "delete_school", "target": {}, "reason": "x"}, format="json"
    )
    assert res.status_code == 400 and "actionType" in res.json()


# ------------------------------------------------------------------ invalid targets


def test_a_user_of_only_my_school_is_refused_with_a_hint(manager, users, client_for):
    res = file_request(client_for(manager), users["teacher"].pk)
    assert res.status_code == 400
    assert "belongs only to your school, so no platform request is needed." in str(res.json())
    assert "reset it yourself" not in str(res.json())


def test_an_inactive_other_membership_does_not_count(manager, shared_teacher, school_b, client_for):
    Membership.objects.get(user=shared_teacher, school=school_b).end()
    assert file_request(client_for(manager), shared_teacher.pk).status_code == 400


def test_a_user_of_another_school_gets_the_same_answer_as_an_unknown_id(
    manager, make_user, school_b, client_for
):
    outsider = make_user("teacher", username="outsider", school=school_b)
    join(outsider, "student", school_b)  # still only school B
    client = client_for(manager)
    other = file_request(client, outsider.pk)
    unknown = file_request(client, 987654)
    assert other.status_code == unknown.status_code == 400
    assert other.json() == unknown.json()
    assert not PermissionRequest.objects.exists()


def test_a_platform_admin_cannot_be_a_target(manager, platform_admin, school, school_b, client_for):
    join(platform_admin, "teacher", school)
    join(platform_admin, "teacher", school_b)
    res = file_request(client_for(manager), platform_admin.pk)
    assert res.status_code == 400
    assert res.json() == file_request(client_for(manager), 987654).json()


@pytest.mark.parametrize(
    "target", [{}, {"userId": "5"}, {"userId": True}, {"userId": 1, "x": 2}, [], "5", None]
)
def test_malformed_targets_are_a_400(target, manager, client_for):
    res = client_for(manager).post(
        URL, {"actionType": "reset_password", "target": target, "reason": "x"}, format="json"
    )
    assert res.status_code == 400


# ------------------------------------------------------------------------ the full flow


def test_full_flow_reset_password(
    manager, shared_teacher, filed, platform_admin, school, api, client_for
):
    admin_client = client_for(platform_admin)
    base = f"{PLATFORM}{filed.pk}/"

    res = admin_client.post(f"{base}approve/", {"note": "Verified by phone"})
    assert res.status_code == 200
    assert res.json()["status"] == "approved" and res.json()["decidedBy"]["label"] == "root"

    res = admin_client.post(f"{base}execute/")
    assert res.status_code == 200, res.json()
    body = res.json()
    temporary = body["temporaryPassword"]
    assert len(temporary) >= 12 and temporary != PASSWORD
    assert body["status"] == "done" and body["result"] == {"userId": shared_teacher.pk}
    assert body["executedBy"]["label"] == "root" and body["executedAt"]

    # The teacher signs in with the new password; the old one is dead.
    bad = api.post("/api/auth/login/", {"username": "shared", "password": PASSWORD}, format="json")
    assert bad.status_code == 400
    good = api.post(
        "/api/auth/login/", {"username": "shared", "password": temporary}, format="json"
    )
    assert good.status_code == 200

    # One audit row per step, all filed under the request's school, none with the secret.
    rows = {r.action: r for r in AuditLog.objects.filter(action__startswith="permission_request")}
    assert set(rows) == {
        "permission_request.create", "permission_request.approve", "permission_request.execute",
    }  # fmt: skip
    for action in ("approve", "execute"):
        row = rows[f"permission_request.{action}"]
        assert (row.school, row.actor_user, row.acting_as_membership) == (
            school,
            platform_admin,
            None,
        )
        assert row.target_id == str(filed.pk)
    reset = AuditLog.objects.get(action="user.password_reset")
    assert (reset.school, reset.actor_user) == (school, platform_admin)
    assert (reset.target_type, reset.target_id) == ("accounts.user", str(shared_teacher.pk))
    assert reset.after == {"temporary": True}

    # The secret is nowhere in the audit table, in the request row, or on later reads.
    assert temporary not in json.dumps(
        list(AuditLog.objects.values("before", "after", "target_label"))
    )
    filed.refresh_from_db()
    assert temporary not in json.dumps(
        {f.name: str(getattr(filed, f.name)) for f in filed._meta.concrete_fields}
    )
    assert "temporaryPassword" not in admin_client.get(base).json()
    assert "temporaryPassword" not in client_for(manager).get(f"{URL}{filed.pk}/").json()
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM audit_auditlog WHERE after::text LIKE %s", [f"%{temporary}%"]
        )
        assert cursor.fetchone()[0] == 0
    shared_teacher.refresh_from_db()
    assert shared_teacher.password != temporary  # only the hash is stored


def test_execution_rechecks_the_target(
    approved, shared_teacher, school_b, platform_admin, client_for
):
    # Between approval and execution the teacher left school B: now it is a single-school user.
    Membership.objects.get(user=shared_teacher, school=school_b).end()
    before = shared_teacher.password
    res = client_for(platform_admin).post(f"{PLATFORM}{approved.pk}/execute/")
    assert res.status_code == 400
    approved.refresh_from_db()
    shared_teacher.refresh_from_db()
    assert approved.status == "approved" and shared_teacher.password == before
    assert not AuditLog.objects.filter(action="permission_request.execute").exists()


# --------------------------------------------------------------------- state machine


def test_rejecting_needs_a_note(filed, platform_admin, client_for):
    client = client_for(platform_admin)
    assert client.post(f"{PLATFORM}{filed.pk}/reject/", {}).status_code == 400
    assert client.post(f"{PLATFORM}{filed.pk}/reject/", {"note": "  "}).status_code == 400
    res = client.post(f"{PLATFORM}{filed.pk}/reject/", {"note": "Not verified"})
    assert res.status_code == 200
    assert res.json()["status"] == "rejected" and res.json()["decisionNote"] == "Not verified"
    assert (
        AuditLog.objects.filter(action="permission_request.reject", school=filed.school).count()
        == 1
    )


def test_approving_twice_is_a_409(filed, platform_admin, client_for):
    client = client_for(platform_admin)
    assert client.post(f"{PLATFORM}{filed.pk}/approve/").status_code == 200
    assert client.post(f"{PLATFORM}{filed.pk}/approve/").status_code == 409
    assert client.post(f"{PLATFORM}{filed.pk}/reject/", {"note": "late"}).status_code == 409


def test_executing_a_pending_request_is_a_409(filed, platform_admin, shared_teacher, client_for):
    before = shared_teacher.password
    assert client_for(platform_admin).post(f"{PLATFORM}{filed.pk}/execute/").status_code == 409
    shared_teacher.refresh_from_db()
    assert shared_teacher.password == before


def test_executing_twice_is_a_409(approved, platform_admin, client_for):
    client = client_for(platform_admin)
    assert client.post(f"{PLATFORM}{approved.pk}/execute/").status_code == 200
    assert client.post(f"{PLATFORM}{approved.pk}/execute/").status_code == 409
    assert AuditLog.objects.filter(action="user.password_reset").count() == 1


def test_a_rejected_request_cannot_be_executed(filed, platform_admin, client_for):
    client = client_for(platform_admin)
    client.post(f"{PLATFORM}{filed.pk}/reject/", {"note": "no"})
    assert client.post(f"{PLATFORM}{filed.pk}/execute/").status_code == 409


def test_unknown_request_is_a_404(platform_admin, client_for):
    assert client_for(platform_admin).post(f"{PLATFORM}999999/approve/").status_code == 404


def test_the_platform_list_sees_every_school_and_filters(
    filed, manager, platform_admin, school, school_b, make_user, client_for
):
    other_manager = make_user("admin", username="manager_b", school=school_b)
    teacher_b = make_user("teacher", username="shared_b", school=school_b)
    join(teacher_b, "teacher", school)
    other = file_request(client_for(other_manager), teacher_b.pk).json()
    client = client_for(platform_admin)
    assert client.get(PLATFORM).json()["count"] == 2
    one = client.get(PLATFORM, {"school": "school-b"}).json()
    assert [r["id"] for r in one["results"]] == [other["id"]]
    assert one["results"][0]["school"]["slug"] == "school-b"
    assert client.get(PLATFORM, {"school": school.pk}).json()["count"] == 1
    assert client.get(PLATFORM, {"status": "done"}).json()["count"] == 0
    assert client.get(PLATFORM, {"actionType": "reset_password"}).json()["count"] == 2
    assert client.get(f"{PLATFORM}{filed.pk}/").json()["school"]["slug"] == "school-a"


def test_a_manager_of_b_cannot_see_requests_of_a(filed, school_b, make_user, client_for):
    manager_b = make_user("admin", username="manager_b", school=school_b)
    client = client_for(manager_b)
    assert client.get(URL).json()["count"] == 0
    assert client.get(f"{URL}{filed.pk}/").status_code == 404


def test_school_managers_cannot_decide(manager, filed, client_for):
    for verb in ("approve", "reject", "execute"):
        assert (
            client_for(manager).post(f"{PLATFORM}{filed.pk}/{verb}/", {"note": "x"}).status_code
            == 403
        )


# ------------------------------------------------------------- database rules, registry


def test_the_database_refuses_inconsistent_states(filed, platform_admin):
    def fails(**changes):
        with pytest.raises(IntegrityError), transaction.atomic():
            PermissionRequest.objects.filter(pk=filed.pk).update(**changes)

    fails(status="approved")  # a decision with nobody who decided
    fails(status="done", decided_by=platform_admin, decided_at=filed.created_at)  # no executor
    fails(status="rejected", decided_by=platform_admin, decided_at=filed.created_at)  # no note
    fails(reason="")
    fails(executed_at=filed.created_at)  # an execution record on a pending request


def test_the_registry_makes_a_new_action_type_one_class(manager, school, client_for):
    class Ping(Action):
        code = "ping"
        label = "Ping"

        def validate_target(self, school, target):
            return {}

    from apps.tenancy import actions

    register(Ping())
    try:
        assert get_action("ping") and {a.code for a in all_actions()} >= {"reset_password", "ping"}
        res = client_for(manager).post(
            URL, {"actionType": "ping", "target": {}, "reason": "hi"}, format="json"
        )
        assert res.status_code == 201
    finally:
        actions._REGISTRY.pop("ping")


def test_a_new_action_type_runs_and_audits_without_the_view_knowing_it(
    manager, school, platform_admin, client_for
):
    """A target with no userId: the view only writes what the action returns."""
    from apps.audit.services import Target
    from apps.tenancy import actions

    class Archive(Action):
        code = "archive_thing"
        label = "Archive a thing"

        def validate_target(self, school, target):
            return {"thing": target["thing"]}

        def execute(self, perm_request, actor):
            who = Target(
                type="demo.thing", id="7", label="Thing 7", school_id=perm_request.school_id
            )
            return ActionResult(
                public={"archived": perm_request.target["thing"]},
                secret="one-time-secret",
                audit=(AuditEntry("thing.archived", who, {"by": "action"}),),
            )

    register(Archive())
    try:
        res = client_for(manager).post(
            URL,
            {"actionType": "archive_thing", "target": {"thing": "x"}, "reason": "tidy"},
            format="json",
        )
        assert res.status_code == 201, res.json()
        base = f"{PLATFORM}{res.json()['id']}/"
        admin_client = client_for(platform_admin)
        assert admin_client.post(f"{base}approve/", {"note": ""}).status_code == 200
        done = admin_client.post(f"{base}execute/")
        assert done.status_code == 200, done.json()
        body = done.json()
        assert body["status"] == "done" and body["result"] == {"archived": "x"}
        assert body["temporaryPassword"] == "one-time-secret"
        row = AuditLog.objects.get(action="thing.archived")
        assert (row.school, row.actor_user) == (school, platform_admin)
        assert (row.target_type, row.target_id, row.after) == ("demo.thing", "7", {"by": "action"})
        assert not AuditLog.objects.filter(action="user.password_reset").exists()
        assert "one-time-secret" not in json.dumps(list(AuditLog.objects.values("after")))
    finally:
        actions._REGISTRY.pop("archive_thing")


def test_the_platform_list_finds_a_school_by_id_or_slug(filed, school, platform_admin, client_for):
    client = client_for(platform_admin)
    assert len(client.get(PLATFORM, {"school": school.pk}).json()["results"]) == 1
    assert len(client.get(PLATFORM, {"school": school.slug}).json()["results"]) == 1
    assert client.get(PLATFORM, {"school": "999999"}).json()["results"] == []
