"""The audit log: what gets written, what never leaks into it, who may read it, and that it
cannot be changed afterwards."""

from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from django.db import DatabaseError, connection, transaction
from django.test.utils import CaptureQueriesContext

from apps.accounts.models import User
from apps.audit.models import AuditLog, AuditLogImmutable
from apps.audit.services import record, snapshot
from apps.tenancy.models import Membership
from apps.tenancy.services import create_school
from tests.conftest import PASSWORD, join

PERSON = {"address": "1 Main St", "bloodType": "A+", "sex": "FEMALE", "birthday": "2012-03-04"}


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


@pytest.fixture
def admin(users):
    return users["admin"]


@pytest.fixture
def platform_admin(db):
    return User.objects.create_user(username="root", password=PASSWORD, is_platform_admin=True)


def only(**filters) -> AuditLog:
    """The one and only audit row matching `filters` (fails when there are none or several)."""
    return AuditLog.objects.get(**filters)


# ----------------------------------------------------------- API writes: create / update / delete


def test_create_writes_one_row_with_the_after_snapshot(admin, school, client_for):
    res = client_for(admin).post("/api/grades/", {"level": 7}, format="json")
    assert res.status_code == 201
    row = only(action="create")
    assert (row.school, row.actor_user, row.actor_label) == (school, admin, "admin1")
    assert row.acting_as_membership == Membership.objects.get(user=admin)
    assert (row.target_type, row.target_id) == ("academics.grade", str(res.json()["id"]))
    assert row.target_label  # str(obj) at the time
    assert row.before is None
    assert row.after["level"] == 7 and row.after["school_id"] == school.pk
    assert "created_at" not in row.after  # bookkeeping timestamps are left out


def test_update_stores_only_the_changed_fields(admin, factory, client_for):
    grade = factory.grade(level=3)
    res = client_for(admin).patch(f"/api/grades/{grade.pk}/", {"level": 9}, format="json")
    assert res.status_code == 200
    row = only(action="update")
    assert row.target_id == str(grade.pk)
    assert row.before == {"level": 3} and row.after == {"level": 9}


def test_an_update_that_changes_nothing_writes_no_row(admin, factory, client_for):
    grade = factory.grade(level=3)
    res = client_for(admin).patch(f"/api/grades/{grade.pk}/", {"level": 3}, format="json")
    assert res.status_code == 200
    assert not AuditLog.objects.filter(action="update").exists()


def test_delete_stores_the_before_snapshot_and_the_label(admin, factory, client_for):
    grade = factory.grade(level=5)
    label = str(grade)
    assert client_for(admin).delete(f"/api/grades/{grade.pk}/").status_code == 204
    row = only(action="delete")
    assert row.target_id == str(grade.pk) and row.target_label == label[:255]
    assert row.before["level"] == 5 and row.after is None


def test_a_refused_delete_writes_nothing(admin, factory, client_for):
    school_class = factory.school_class()  # the grade is in use, so PROTECT refuses
    res = client_for(admin).delete(f"/api/grades/{school_class.grade_id}/")
    assert res.status_code == 409
    assert not AuditLog.objects.filter(action="delete").exists()


def test_a_failed_validation_writes_nothing(admin, client_for):
    assert client_for(admin).post("/api/grades/", {"level": "x"}, format="json").status_code == 400
    assert AuditLog.objects.count() == 0


def test_m2m_fields_are_id_lists(admin, factory, client_for):
    subject = factory.subject()
    body = {
        "username": "new_t", "password": PASSWORD, "name": "Mona", "surname": "Kamel",
        "subjectIds": [subject.pk], **PERSON,
    }  # fmt: skip
    assert client_for(admin).post("/api/teachers/", body, format="json").status_code == 201
    row = only(action="create", target_type="people.teacher")
    assert row.after["subjects"] == [subject.pk]
    assert row.after["user.username"] == "new_t" and row.after["user.first_name"] == "Mona"


def test_a_person_update_shows_user_fields_and_flags_a_password_change(admin, people, client_for):
    url = f"/api/students/{people.student_profile.pk}/"
    res = client_for(admin).patch(
        url, {"name": "Renamed", "password": PASSWORD + "x"}, format="json"
    )
    assert res.status_code == 200, res.json()
    row = only(action="update")
    assert row.after == {"user.first_name": "Renamed", "credentials_changed": True}
    assert set(row.before) == {"user.first_name"}
    assert PASSWORD not in str(row.after)


def test_deleting_a_person_is_recorded_as_a_deactivation(admin, people, client_for):
    url = f"/api/students/{people.student_profile.pk}/"
    assert client_for(admin).delete(url).status_code == 204
    row = only(action="delete")
    assert row.target_type == "people.student"
    assert row.before["user.username"] == people.student.username
    # Truthful: the profile row still exists; the membership ended and the account was switched off.
    assert row.after == {"membership_active": False, "user_is_active": False}


def test_bulk_attendance_writes_one_summary_row(admin, factory, client_for):
    lesson = factory.lesson()
    kids = [factory.student(school_class=lesson.school_class) for _ in range(2)]
    body = {
        "lessonId": lesson.pk, "date": "2026-05-03",
        "records": [{"studentId": kids[0].pk, "present": True},
                    {"studentId": kids[1].pk, "present": False}],
    }  # fmt: skip
    client = client_for(admin)
    assert client.post("/api/attendance/bulk/", body, format="json").status_code == 201
    row = only(action="attendance.bulk")
    assert (row.target_type, row.target_id) == ("academics.lesson", str(lesson.pk))
    assert row.before is None
    assert row.after == {"date": "2026-05-03", "records": body["records"]}
    # Re-submitting a correction: one more row, whose before holds the replaced marks.
    body["records"][1]["present"] = True
    assert client.post("/api/attendance/bulk/", body, format="json").status_code == 201
    second = AuditLog.objects.filter(action="attendance.bulk").first()
    assert second.before["records"] == [
        {"studentId": kids[0].pk, "present": True},
        {"studentId": kids[1].pk, "present": False},
    ]


def test_secrets_never_appear_in_any_row(admin, people, factory, client_for):
    client = client_for(admin)
    teacher = {"username": "t_new", "password": PASSWORD, "name": "T", "surname": "S", **PERSON}
    student = {
        "username": "s_new", "password": PASSWORD, "name": "S", "surname": "S",
        "parentId": people.parent_profile.pk, "classId": people.school_class.pk, **PERSON,
    }  # fmt: skip
    assert client.post("/api/teachers/", teacher, format="json").status_code == 201
    assert client.post("/api/students/", student, format="json").status_code == 201
    pk = people.student_profile.pk
    assert client.patch(f"/api/students/{pk}/", {"password": PASSWORD + "2"}, format="json")
    dump = " ".join(f"{r.before} {r.after}" for r in AuditLog.objects.all()).lower()
    assert PASSWORD.lower() not in dump and "pbkdf2" not in dump and "md5$" not in dump
    assert "password" not in dump.replace("credentials_changed", "")
    # The safety net: even a caller that passes a secret in by hand cannot store it.
    row = record(None, "x", after={"password": "p", "nested": {"api_token": "t", "ok": 1}})
    assert row.after == {"nested": {"ok": 1}}
    assert not any("password" in key for key in snapshot(admin))


# -------------------------------------------------------------------------------- auth events


def test_login_success_and_failure_are_recorded(users, school, api):
    bad = api.post("/api/auth/login/", {"username": "admin1", "password": "nope"})
    assert bad.status_code == 400
    failed = only(action="auth.login_failed")
    assert failed.actor_user is None and failed.actor_label == "admin1" and failed.school is None
    assert "nope" not in str(failed.__dict__)
    assert (
        api.post("/api/auth/login/", {"username": "admin1", "password": PASSWORD}).status_code
        == 200
    )
    row = only(action="auth.login")
    assert row.actor_user == users["admin"] and row.school == school
    assert row.acting_as_membership.school == school


def test_a_failed_login_label_is_truncated(db, api):
    api.post("/api/auth/login/", {"username": "u" * 300, "password": "x"})
    assert len(only(action="auth.login_failed").actor_label) == 150


def test_platform_admin_login_has_no_school(platform_admin, api):
    api.post("/api/auth/login/", {"username": "root", "password": PASSWORD})
    row = only(action="auth.login")
    assert row.actor_user == platform_admin and row.school is None


def test_logout_is_recorded_with_the_user(users, api):
    api.post("/api/auth/login/", {"username": "teacher1", "password": PASSWORD})
    assert api.post("/api/auth/logout/").status_code == 204
    row = only(action="auth.logout")
    assert row.actor_user == users["teacher"]


def test_act_as_records_old_and_new_membership(make_user, school, school_b, api):
    user = make_user("teacher", username="two")
    first = Membership.objects.get(user=user)
    second = join(user, "teacher", school_b)
    api.force_login(user)
    api.get("/api/auth/me/")  # picks and remembers the first membership
    assert api.post("/api/auth/act-as/", {"membershipId": second.pk}).status_code == 200
    row = only(action="auth.act_as")
    assert row.before == {"membership_id": first.pk} and row.after == {"membership_id": second.pk}
    assert row.school == school_b and row.acting_as_membership == second


def test_token_obtain_is_recorded_and_a_bad_one_fails_without_the_password(users, school, api):
    bad = api.post("/api/auth/token/", {"username": "admin1", "password": "wrong-pass"})
    assert bad.status_code == 401
    failed = only(action="auth.login_failed")
    assert failed.actor_user is None and failed.actor_label == "admin1"
    assert "wrong-pass" not in str(failed.__dict__)
    assert (
        api.post("/api/auth/token/", {"username": "admin1", "password": PASSWORD}).status_code
        == 200
    )
    row = only(action="auth.token")
    assert row.actor_user == users["admin"] and row.school == school


# ------------------------------------------------------------------------ request id and ip


def test_request_id_round_trip_and_stored(admin, client_for):
    client = client_for(admin)
    res = client.post("/api/grades/", {"level": 4}, format="json", HTTP_X_REQUEST_ID="abc-123")
    assert res["X-Request-ID"] == "abc-123"
    assert only(action="create").request_id == "abc-123"


@pytest.mark.parametrize("sent", ["", "has space", "x" * 65, "semi;colon"])
def test_a_missing_or_insane_request_id_is_replaced(db, api, sent):
    res = api.get("/api/health/", HTTP_X_REQUEST_ID=sent)
    assert res["X-Request-ID"] != sent and len(res["X-Request-ID"]) == 32


def test_ip_comes_from_remote_addr_unless_the_proxy_header_is_trusted(admin, client_for, settings):
    client = client_for(admin)
    headers = {"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "203.0.113.9, 10.0.0.1"}
    settings.TRUST_X_FORWARDED_FOR = False
    client.post("/api/grades/", {"level": 1}, format="json", **headers)
    settings.TRUST_X_FORWARDED_FOR = True
    client.post("/api/grades/", {"level": 2}, format="json", **headers)
    ips = list(AuditLog.objects.order_by("id").values_list("ip", flat=True))
    assert ips == ["10.0.0.1", "203.0.113.9"]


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


# ---------------------------------------------------------------------------------- read API


@pytest.fixture
def two_schools(users, school, school_b, make_user):
    """School A (from `users`) and school B, each with a manager and one audit row."""
    admin_b = make_user("admin", username="admin_b", school=school_b)
    record(None, "create", school=school, actor_label="a-seed", target=None)
    record(None, "update", school=school_b, actor_label="b-seed")
    record(None, "auth.login", school=None, actor_label="platform-seed")
    return admin_b


def labels(res):
    assert res.status_code == 200, res.content
    return {r["actor"]["label"] for r in res.json()["results"]}


def test_a_manager_sees_only_their_own_schools_rows(two_schools, users, client_for):
    assert labels(client_for(users["admin"]).get("/api/audit-log/")) == {"a-seed"}
    assert labels(client_for(two_schools).get("/api/audit-log/")) == {"b-seed"}


def test_the_row_shape_is_camel_case(users, school, client_for, admin):
    record(None, "update", school=school, actor=admin, before={"a": 1}, after={"a": 2})
    (item,) = client_for(admin).get("/api/audit-log/").json()["results"]
    assert set(item) == {
        "id", "at", "schoolId", "action", "targetType", "targetId", "targetLabel", "actor",
        "actingAsMembershipId", "before", "after", "ip", "requestId",
    }  # fmt: skip
    assert item["actor"] == {"id": admin.pk, "label": "admin1"}
    assert item["before"] == {"a": 1} and item["schoolId"] == school.pk


@pytest.mark.parametrize("kind", ["teacher", "student", "parent"])
def test_other_kinds_are_forbidden(users, kind, client_for, school):
    row = record(None, "create", school=school)
    client = client_for(users[kind])
    assert client.get("/api/audit-log/").status_code == 403
    assert client.get(f"/api/audit-log/{row.pk}/").status_code == 403


def test_a_manager_never_sees_ip_addresses(admin, school, client_for):
    row = AuditLog.objects.create(school=school, action="create", ip="203.0.113.9")
    client = client_for(admin)
    (item,) = client.get("/api/audit-log/").json()["results"]
    assert item["ip"] is None
    assert client.get(f"/api/audit-log/{row.pk}/").json()["ip"] is None


def test_the_endpoint_is_read_only_and_anonymous_is_refused(admin, client_for, school, api):
    # 403 or 405: write_roles is empty so the permission check answers before the router does.
    row = record(None, "create", school=school)
    client = client_for(admin)
    assert client.post("/api/audit-log/", {}, format="json").status_code in (403, 405)
    assert client.delete(f"/api/audit-log/{row.pk}/").status_code in (403, 405)
    assert client.patch(f"/api/audit-log/{row.pk}/", {}, format="json").status_code in (403, 405)
    assert api.get("/api/audit-log/").status_code in (401, 403)


def test_a_row_of_another_school_is_a_404_not_a_403(two_schools, users, client_for):
    foreign = AuditLog.objects.get(actor_label="b-seed")
    assert client_for(users["admin"]).get(f"/api/audit-log/{foreign.pk}/").status_code == 404


def test_filters(admin, school, client_for):
    client = client_for(admin)
    other = User.objects.create_user(username="someone", password=PASSWORD)
    record(None, "create", school=school, actor=admin, target=None)
    # `at` is an ordinary column on insert, so an old row is just created with an old date.
    AuditLog.objects.create(
        school=school, actor_user=other, actor_label="someone", action="update",
        at=datetime(2026, 1, 15, 10, tzinfo=UTC),
    )  # fmt: skip

    def actions(**params):
        return {r["action"] for r in client.get("/api/audit-log/", params).json()["results"]}

    assert actions(action="update") == {"update"}
    assert actions(actor=other.pk) == {"update"}
    assert actions(actor=admin.pk) == {"create"}
    assert actions(dateTo="2026-02-01") == {"update"}
    assert actions(dateFrom="2026-02-01") == {"create"}
    assert actions(dateFrom="2026-01-15", dateTo="2026-01-15") == {"update"}
    # Rows are newest first.
    newest_first = [r["action"] for r in client.get("/api/audit-log/").json()["results"]]
    assert newest_first == ["create", "update"]


def test_filter_by_target(admin, factory, client_for):
    grade = factory.grade(level=2)
    client = client_for(admin)
    client.patch(f"/api/grades/{grade.pk}/", {"level": 8}, format="json")
    client.post("/api/subjects/", {"name": "Math"}, format="json")
    res = client.get("/api/audit-log/", {"targetType": "academics.grade", "targetId": grade.pk})
    assert [r["action"] for r in res.json()["results"]] == ["update"]


def test_the_list_is_paginated(admin, school, client_for):
    for _ in range(12):
        record(None, "create", school=school)
    data = client_for(admin).get("/api/audit-log/").json()
    assert data["count"] == 12 and len(data["results"]) == 10


# ----------------------------------------------------------------------------- platform API


def test_platform_admin_sees_every_school_and_the_platform_rows(
    two_schools, platform_admin, client_for
):
    res = client_for(platform_admin).get("/api/platform/audit-log/")
    assert labels(res) == {"a-seed", "b-seed", "platform-seed"}


def test_platform_admin_filters_by_school_id_or_slug(
    two_schools, platform_admin, school, school_b, client_for
):
    client = client_for(platform_admin)
    by_id = client.get("/api/platform/audit-log/", {"school": school_b.pk})
    by_slug = client.get("/api/platform/audit-log/", {"school": "school-a"})
    assert labels(by_id) == {"b-seed"} and labels(by_slug) == {"a-seed"}


@pytest.mark.parametrize("kind", ["admin", "teacher", "student", "parent"])
def test_everyone_else_is_forbidden_on_the_platform_endpoint(users, kind, client_for):
    assert client_for(users[kind]).get("/api/platform/audit-log/").status_code == 403


def test_a_platform_admin_has_no_school_so_the_school_endpoint_refuses_them(
    platform_admin, client_for
):
    assert client_for(platform_admin).get("/api/audit-log/").status_code == 403


# --------------------------------------------------------------------------- query counts


def test_the_audit_write_adds_a_bounded_number_of_queries(admin, client_for):
    client = client_for(admin)

    def post(level):
        with CaptureQueriesContext(connection) as queries:
            assert client.post("/api/grades/", {"level": level}, format="json").status_code == 201
        return len(queries)

    client.get("/api/auth/me/")  # warm up (session, membership) so only the write is measured
    with patch("apps.core.api.record"):  # the same request without the audit insert
        without = post(1)
    # The audit insert plus the savepoint around it (SAVEPOINT + RELEASE).
    assert post(2) - without <= 3
