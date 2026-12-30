"""School isolation: a member of school A must never see or touch anything of school B.

The list endpoints are collected from the URL configuration, so a NEW endpoint is included
automatically (and fails here until it is isolated). The matrix is every list endpoint x every
kind of user, all logged in to school A, over a database that also holds a full school B.
"""

import re
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
from django.urls import Resolver404, URLPattern, URLResolver, get_resolver, resolve
from rest_framework import serializers

from apps.accounts.models import RoleKind
from apps.audit.models import AuditLog
from apps.audit.services import record
from apps.core.api import SchoolScopedPrimaryKeyRelatedField
from apps.core.models import week_start
from apps.people.models import Parent, Teacher
from apps.tenancy.models import Membership, PermissionRequest, TenantModel
from apps.tenancy.services import create_school

KINDS = [kind.value for kind in RoleKind]


# ----------------------------------------------------------------------- the two schools


def build_school(factory, make_user, school, tag):
    """A full school: every kind of row, plus one login of each kind."""
    s = {"school": school}
    teacher = factory.teacher(**s)
    parent = factory.parent(**s)
    grade = factory.grade(**s)
    subject = factory.subject(**s)
    teacher.subjects.add(subject)
    school_class = factory.school_class(grade=grade, supervisor=teacher, **s)
    student = factory.student(parent=parent, school_class=school_class, **s)
    lesson = factory.lesson(subject=subject, school_class=school_class, teacher=teacher, **s)
    exam = factory.exam(lesson=lesson, **s)
    assignment = factory.assignment(lesson=lesson, **s)
    when = datetime(2026, 5, 1, 9, tzinfo=UTC)
    admin = make_user("admin", username=f"admin_{tag}", school=school)
    return SimpleNamespace(
        school=school,
        teacher=teacher, parent=parent, student=student, grade=grade, subject=subject,
        school_class=school_class, lesson=lesson, exam=exam, assignment=assignment,
        exam_result=factory.result(score=80, exam=exam, student=student),
        assignment_result=factory.result(score=70, assignment=assignment, student=student),
        attendance=factory.attendance(
            date=week_start(date.today()), present=True, student=student, lesson=lesson
        ),
        event=factory.event(
            title="E", description="-", start_time=when, end_time=when + timedelta(hours=1),
            school_class=school_class, **s,
        ),
        wide_event=factory.event(
            title="W", description="-", start_time=when, end_time=when + timedelta(hours=1), **s
        ),
        announcement=factory.announcement(
            title="A", description="-", date=when, school_class=school_class, **s
        ),
        wide_announcement=factory.announcement(title="B", description="-", date=when, **s),
        audit_log=[
            record(None, "create", school=school, actor_label=f"seed-{tag}"),
            record(None, "auth.login", school=school, actor_label=f"seed-{tag}"),
        ],
        permission_request=PermissionRequest.objects.create(
            school=school,
            requested_by=Membership.objects.get(user=admin, school=school),
            action_type="reset_password",
            target={"userId": teacher.user.pk},
            reason=f"seed-{tag}",
        ),
        users={
            "admin": admin,
            "teacher": teacher.user,
            "student": student.user,
            "parent": parent.user,
        },
    )  # fmt: skip


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


@pytest.fixture
def world(factory, make_user, school, school_b):
    # B gets two extra students so its dashboard numbers differ from A's.
    b = build_school(factory, make_user, school_b, "b")
    factory.student(school_class=b.school_class, school=school_b, sex="MALE")
    factory.student(school_class=b.school_class, school=school_b, sex="MALE")
    a = build_school(factory, make_user, school, "a")
    return SimpleNamespace(a=a, b=b)


# ------------------------------------------------- collecting the list endpoints from urls


def _route(pattern) -> str:
    text = str(pattern.pattern)
    return re.sub(r"^\^|\$$|\\Z$", "", text)


def _walk(resolver, prefix=""):
    for entry in resolver.url_patterns:
        if isinstance(entry, URLResolver):
            yield from _walk(entry, prefix + _route(entry))
        elif isinstance(entry, URLPattern):
            yield prefix + _route(entry), entry.callback


def school_endpoints():
    """(url, view class) for every plain GET list/aggregate route of our school API."""
    found = {}
    for route, callback in _walk(get_resolver()):
        cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
        actions = getattr(callback, "actions", None)
        if cls is None or not hasattr(cls, "read_roles"):
            continue  # login, docs, health, admin... (they have no read_roles)
        if "<" in route or "(?P" in route:
            continue  # detail routes and format suffixes
        if actions is not None and "get" not in actions:
            continue  # POST-only actions such as attendance/bulk
        found["/" + route] = cls
    return found


ENDPOINTS = school_endpoints()
LIST_ENDPOINTS = {url: cls for url, cls in ENDPOINTS.items() if hasattr(cls, "queryset")}
DASHBOARD = {url: cls for url, cls in ENDPOINTS.items() if not hasattr(cls, "queryset")}


def other_school_ids(model, school_b) -> set[int]:
    """Every id of `model` that belongs to school B (and to no other school)."""
    if issubclass(model, TenantModel) or model is AuditLog:  # the log's school is nullable
        return set(model.objects.filter(school=school_b).values_list("pk", flat=True))
    # Teachers and parents are global rows: they "belong" to the schools they have memberships in.
    return set(
        model.objects.filter(user__memberships__school=school_b).values_list("pk", flat=True)
    )


def rows(response) -> list[dict]:
    data = response.json()
    return data["results"] if isinstance(data, dict) and "results" in data else data


def test_the_endpoint_collection_found_the_api():
    # If this shrinks, the collector (not the API) broke and the matrix below proves nothing.
    assert len(LIST_ENDPOINTS) >= 18, sorted(LIST_ENDPOINTS)
    assert "/api/students/classmates/" in LIST_ENDPOINTS
    assert "/api/lookups/lessons/" in LIST_ENDPOINTS
    assert len(DASHBOARD) == 3


# --------------------------------------------------------------------------- the matrix


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("url", sorted(LIST_ENDPOINTS))
def test_lists_never_contain_rows_of_another_school(url, kind, world, client_for):
    model = LIST_ENDPOINTS[url].queryset.model
    foreign = other_school_ids(model, world.b.school)
    response = client_for(world.a.users[kind]).get(url, {"page_size": 100})
    assert response.status_code in (200, 403), (url, kind, response.status_code)
    if response.status_code == 403:
        return
    ids = {row["id"] for row in rows(response)}
    assert not ids & foreign, (url, kind, ids & foreign)


@pytest.mark.parametrize("url", sorted(LIST_ENDPOINTS))
def test_school_b_really_has_rows_of_every_listed_type(url, world):
    # Guard against a vacuous matrix: if B had nothing, "no B rows returned" would be trivial.
    model = LIST_ENDPOINTS[url].queryset.model
    assert other_school_ids(model, world.b.school), model


@pytest.mark.parametrize("url", sorted(LIST_ENDPOINTS))
def test_admin_of_a_sees_a_rows_in_every_list(url, world, client_for):
    model = LIST_ENDPOINTS[url].queryset.model
    if url.endswith("/classmates/"):
        pytest.skip("students only")
    response = client_for(world.a.users["admin"]).get(url, {"page_size": 100})
    if response.status_code == 403:
        pytest.skip("admin may not read this")
    assert response.status_code == 200
    mine = other_school_ids(model, world.a.school)
    assert mine and {row["id"] for row in rows(response)} == mine


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("url", sorted(LIST_ENDPOINTS))
def test_detail_of_a_row_of_another_school_is_404(url, kind, world, client_for):
    model = LIST_ENDPOINTS[url].queryset.model
    foreign = sorted(other_school_ids(model, world.b.school))
    client = client_for(world.a.users[kind])
    if client.get(url).status_code != 200:
        return  # this kind may not even list it
    for pk in foreign:
        try:
            match = resolve(f"{url}{pk}/")
        except Resolver404:
            return  # lookups and other lists have no detail route
        if getattr(match.func, "cls", None) is not LIST_ENDPOINTS[url]:
            return
        assert client.get(f"{url}{pk}/").status_code == 404, (url, kind, pk)


def test_dashboard_numbers_count_only_the_callers_school(world, client_for):
    admin = client_for(world.a.users["admin"])
    counts = admin.get("/api/dashboard/counts/").json()
    assert counts == {"admin": 1, "teacher": 1, "student": 1, "parent": 1}
    assert admin.get("/api/dashboard/gender-counts/").json() == {"boys": 0, "girls": 1}
    week = admin.get("/api/dashboard/weekly-attendance/").json()
    assert sum(day["present"] for day in week) == 1  # B has an attendance row too


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("url", sorted(DASHBOARD))
def test_every_dashboard_endpoint_answers_for_every_kind(url, kind, world, client_for):
    # Allowed or 403, never an error and never another school's numbers (checked above).
    assert client_for(world.a.users[kind]).get(url).status_code in (200, 403)


# ------------------------------------------------------ writing with another school's ids


@pytest.fixture
def writes(world):
    """(url, body) pairs for an admin of A that each carry exactly ONE id of school B."""
    a, b = world.a, world.b
    when = "2026-05-02T09:00:00Z"
    person = {
        "password": "s3cret-Pass!", "name": "N", "surname": "S", "address": "x",
        "bloodType": "A+", "sex": "MALE", "birthday": "2000-01-01",
    }  # fmt: skip
    lesson = {
        "name": "L", "day": "TUESDAY", "startTime": "10:00", "endTime": "11:00",
        "subjectId": a.subject.pk, "classId": a.school_class.pk, "teacherId": a.teacher.pk,
    }  # fmt: skip
    cases = {
        "class.grade": ("/api/classes/", {"name": "X", "capacity": 5, "gradeId": b.grade.pk}),
        "class.supervisor": (
            "/api/classes/",
            {"name": "X", "capacity": 5, "gradeId": a.grade.pk, "supervisorId": b.teacher.pk},
        ),
        "subject.teachers": ("/api/subjects/", {"name": "Z", "teacherIds": [b.teacher.pk]}),
        "lesson.subject": ("/api/lessons/", {**lesson, "subjectId": b.subject.pk}),
        "lesson.class": ("/api/lessons/", {**lesson, "classId": b.school_class.pk}),
        "lesson.teacher": ("/api/lessons/", {**lesson, "teacherId": b.teacher.pk}),
        "exam.lesson": (
            "/api/exams/",
            {
                "title": "T",
                "startTime": when,
                "endTime": "2026-05-02T10:00:00Z",
                "lessonId": b.lesson.pk,
            },
        ),  # fmt: skip
        "assignment.lesson": (
            "/api/assignments/",
            {
                "title": "T",
                "startDate": when,
                "dueDate": "2026-05-09T10:00:00Z",
                "lessonId": b.lesson.pk,
            },
        ),  # fmt: skip
        "result.exam": (
            "/api/results/",
            {"score": 5, "studentId": a.student.pk, "examId": b.exam.pk},
        ),  # fmt: skip
        "result.assignment": (
            "/api/results/",
            {"score": 5, "studentId": a.student.pk, "assignmentId": b.assignment.pk},
        ),  # fmt: skip
        "result.student": (
            "/api/results/",
            {"score": 5, "studentId": b.student.pk, "examId": a.exam.pk},
        ),  # fmt: skip
        "attendance.student": (
            "/api/attendance/",
            {
                "date": "2026-05-04",
                "present": True,
                "studentId": b.student.pk,
                "lessonId": a.lesson.pk,
            },
        ),  # fmt: skip
        "attendance.lesson": (
            "/api/attendance/",
            {
                "date": "2026-05-04",
                "present": True,
                "studentId": a.student.pk,
                "lessonId": b.lesson.pk,
            },
        ),  # fmt: skip
        "attendance.bulk": (
            "/api/attendance/bulk/",
            {
                "lessonId": b.lesson.pk,
                "date": "2026-05-04",
                "records": [{"studentId": a.student.pk, "present": True}],
            },
        ),  # fmt: skip
        "event.class": (
            "/api/events/",
            {
                "title": "T",
                "description": "d",
                "startTime": when,
                "endTime": "2026-05-02T10:00:00Z",
                "classId": b.school_class.pk,
            },
        ),  # fmt: skip
        "announcement.class": (
            "/api/announcements/",
            {"title": "T", "description": "d", "date": when, "classId": b.school_class.pk},
        ),  # fmt: skip
        "teacher.subjects": (
            "/api/teachers/",
            {**person, "username": "nt", "subjectIds": [b.subject.pk]},
        ),
        "student.class": (
            "/api/students/",
            {**person, "username": "ns", "parentId": a.parent.pk, "classId": b.school_class.pk},
        ),
        "student.parent": (
            "/api/students/",
            {**person, "username": "ns", "parentId": b.parent.pk, "classId": a.school_class.pk},
        ),
    }
    return cases


WRITE_CASES = [
    "class.grade", "class.supervisor", "subject.teachers", "lesson.subject", "lesson.class",
    "lesson.teacher", "exam.lesson", "assignment.lesson", "result.exam", "result.assignment",
    "result.student", "attendance.student", "attendance.lesson", "attendance.bulk",
    "event.class", "announcement.class", "teacher.subjects", "student.class", "student.parent",
]  # fmt: skip


@pytest.mark.parametrize("case", WRITE_CASES)
def test_writing_another_schools_id_is_a_400(case, writes, world, client_for):
    url, body = writes[case]
    response = client_for(world.a.users["admin"]).post(url, body, format="json")
    assert response.status_code == 400, (case, response.status_code, response.json())
    # The answer is the same "does not exist" as for an id nobody ever used.
    assert "Invalid pk" in str(response.json()) or "does not exist" in str(response.json())


def test_an_id_that_never_existed_gets_the_same_answer(world, client_for):
    # Existence of school B's rows must not be distinguishable from an unused id.
    admin = client_for(world.a.users["admin"])
    body = {"name": "X", "capacity": 5}
    foreign = admin.post("/api/classes/", {**body, "gradeId": world.b.grade.pk}, format="json")
    unused = admin.post("/api/classes/", {**body, "gradeId": 987654}, format="json")
    strip = lambda r: re.sub(r"\d+", "N", str(r.json()))  # noqa: E731
    assert foreign.status_code == unused.status_code == 400
    assert strip(foreign) == strip(unused)


def test_updating_with_another_schools_id_is_a_400(world, client_for):
    admin = client_for(world.a.users["admin"])
    url = f"/api/classes/{world.a.school_class.pk}/"
    res = admin.patch(url, {"gradeId": world.b.grade.pk}, format="json")
    assert res.status_code == 400


def test_a_school_b_row_cannot_be_edited_or_deleted_from_a(world, client_for):
    admin = client_for(world.a.users["admin"])
    url = f"/api/classes/{world.b.school_class.pk}/"
    assert admin.patch(url, {"name": "Hacked"}, format="json").status_code == 404
    assert admin.delete(url).status_code == 404
    world.b.school_class.refresh_from_db()
    assert world.b.school_class.name != "Hacked"


def test_every_writable_relation_field_is_school_scoped():
    """A plain PrimaryKeyRelatedField would accept ids of any school: none may exist."""

    def subclasses(cls):
        for sub in cls.__subclasses__():
            yield sub
            yield from subclasses(sub)

    offenders = []
    for cls in set(subclasses(serializers.BaseSerializer)):
        if not cls.__module__.startswith("apps."):
            continue
        try:
            fields = cls().get_fields()
        except Exception:  # abstract helpers that need a Meta; they have no fields to check
            continue
        for name, field in fields.items():
            relation = getattr(field, "child_relation", field)
            if isinstance(relation, serializers.PrimaryKeyRelatedField) and not field.read_only:
                if not isinstance(relation, SchoolScopedPrimaryKeyRelatedField):
                    offenders.append(f"{cls.__name__}.{name}")
    assert not offenders, offenders


# ------------------------------------------------------------- teachers and parents are global


def test_a_teacher_of_both_schools_shows_only_the_requested_schools_data(world, client_for):
    from tests.conftest import join

    # The same person teaches in A and in B (subjects and a class in each).
    shared = world.a.teacher
    join(shared.user, "teacher", world.b.school)
    shared.subjects.add(world.b.subject)
    world.b.school_class.supervisor = shared
    world.b.school_class.save()
    admin_a = client_for(world.a.users["admin"])
    data = admin_a.get(f"/api/teachers/{shared.pk}/").json()
    assert [s["id"] for s in data["subjects"]] == [world.a.subject.pk]
    assert [c["id"] for c in data["classes"]] == [world.a.school_class.pk]
    assert (data["subjectCount"], data["classCount"], data["lessonCount"]) == (1, 1, 1)


def test_parent_list_shows_only_children_of_the_callers_school(world, factory, client_for):
    from tests.conftest import join

    shared = world.a.parent
    join(shared.user, "parent", world.b.school)
    child_b = factory.student(
        parent=shared, school=world.b.school, school_class=world.b.school_class
    )
    admin_a = client_for(world.a.users["admin"])
    parent = next(p for p in rows(admin_a.get("/api/parents/")) if p["id"] == shared.pk)
    assert [s["id"] for s in parent["students"]] == [world.a.student.pk]
    assert child_b.pk not in {s["id"] for s in parent["students"]}


def test_a_context_without_a_school_sees_no_teachers_or_parents(world):
    from apps.tenancy.context import RequestContext

    nobody = RequestContext(user=world.a.users["admin"])
    for model in (Teacher, Parent):
        assert not model.objects.for_user(nobody).exists()
