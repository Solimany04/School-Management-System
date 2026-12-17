"""Permission requests: filing, invalid targets, the database rules and the action registry."""

import pytest
from django.db import IntegrityError, transaction

from apps.accounts.models import User
from apps.audit.models import AuditLog
from apps.tenancy.actions import Action, all_actions, get_action, register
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
    assert "belongs only to your school" in str(res.json())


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


def test_a_manager_of_b_cannot_see_requests_of_a(filed, school_b, make_user, client_for):
    manager_b = make_user("admin", username="manager_b", school=school_b)
    client = client_for(manager_b)
    assert client.get(URL).json()["count"] == 0
    assert client.get(f"{URL}{filed.pk}/").status_code == 404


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
