"""The audit log: what gets written, what never leaks into it, who may read it, and that it
cannot be changed afterwards."""

import pytest
from django.db import DatabaseError, connection, transaction

from apps.audit.models import AuditLog, AuditLogImmutable
from apps.audit.services import record, snapshot
from apps.tenancy.models import Membership


def test_record_never_stores_a_secret(users):
    # The safety net: even a caller that passes a secret in by hand cannot store it.
    row = record(None, "x", after={"password": "p", "nested": {"api_token": "t", "ok": 1}})
    assert row.after == {"nested": {"ok": 1}}
    assert not any("password" in key for key in snapshot(users["admin"]))


# ------------------------------------------------------------------------ request id


@pytest.mark.parametrize("sent", ["", "has space", "x" * 65, "semi;colon"])
def test_a_missing_or_insane_request_id_is_replaced(db, api, sent):
    res = api.get("/api/health/", HTTP_X_REQUEST_ID=sent)
    assert res["X-Request-ID"] != sent and len(res["X-Request-ID"]) == 32


# ---------------------------------------------------------------------------- append-only


@pytest.fixture
def row(school):
    return record(None, "create", school=school, actor_label="seed")


def test_a_saved_row_cannot_be_saved_again(row):
    row.action = "tampered"
    with pytest.raises(AuditLogImmutable):
        row.save()


def test_a_row_cannot_be_deleted(row):
    with pytest.raises(AuditLogImmutable):
        row.delete()


def test_the_queryset_refuses_update_delete_and_bulk_update(row):
    with pytest.raises(AuditLogImmutable):
        AuditLog.objects.update(action="x")
    with pytest.raises(AuditLogImmutable):
        AuditLog.objects.all().delete()
    with pytest.raises(AuditLogImmutable):
        AuditLog.objects.bulk_update([row], ["action"])


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_auditlog SET action = 'tampered'",
        "UPDATE audit_auditlog SET actor_label = 'someone else'",
        "UPDATE audit_auditlog SET school_id = NULL",
        "DELETE FROM audit_auditlog",
    ],
)
def test_the_database_itself_refuses_raw_update_and_delete(row, sql):
    # The inner atomic() is a savepoint: after the error only it is rolled back, so the
    # test's own transaction stays usable.
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute(sql)
    assert AuditLog.objects.filter(pk=row.pk, action="create").exists()


def test_deleting_a_user_keeps_their_history(users, school):
    admin = users["admin"]
    membership = Membership.objects.get(user=admin)
    row = record(None, "create", school=school, actor=admin, membership=membership)
    admin.delete()  # SET_NULL on the actor: the one UPDATE the trigger allows
    row = AuditLog.objects.get(pk=row.pk)
    assert row.actor_user is None and row.acting_as_membership is None
    assert row.actor_label == "admin1" and row.action == "create"


def test_only_nulling_the_links_is_allowed_not_setting_them(users, row):
    # Allowed: ... = NULL (what SET_NULL does). Not allowed: pointing the row at someone else.
    with pytest.raises(DatabaseError, match="append-only"), transaction.atomic():
        with connection.cursor() as cursor:
            cursor.execute("UPDATE audit_auditlog SET actor_user_id = %s", [users["admin"].pk])
