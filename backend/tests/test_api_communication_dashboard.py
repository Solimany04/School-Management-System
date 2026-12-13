"""Events, announcements and dashboard aggregates."""

from datetime import UTC, datetime, timedelta

import pytest
from django.utils.timezone import localdate

from apps.communication.models import Event
from apps.core.models import week_start
from apps.tenancy.models import School

ROLES = ["admin", "teacher", "student", "parent"]


def ids(res):
    assert res.status_code == 200, res.json()
    return sorted(row["id"] for row in res.json()["results"])


def event(school_class=None, start=datetime(2026, 6, 1, 9, tzinfo=UTC), **kw):
    school = school_class.school if school_class else School.objects.get()
    return Event.objects.create(
        school=school, title=kw.pop("title", "Event"), description="d", start_time=start,
        end_time=start + timedelta(hours=1), school_class=school_class, **kw,
    )  # fmt: skip


@pytest.fixture
def notices(people, factory):
    other_class = factory.school_class()
    return {
        "school_wide": event(),
        "mine": event(people.school_class),
        "other": event(other_class),
        "ann_mine": factory.announcement(
            title="A",
            description="d",
            date=datetime(2026, 6, 1, tzinfo=UTC),
            school_class=people.school_class,
        ),  # fmt: skip
        "ann_other": factory.announcement(
            title="B",
            description="d",
            date=datetime(2026, 6, 2, tzinfo=UTC),
            school_class=other_class,
        ),  # fmt: skip
    }


# ---------------------------------------------------------------------- permissions


@pytest.mark.parametrize("url", ["/api/events/", "/api/announcements/"])
@pytest.mark.parametrize("role", ROLES)
def test_everyone_reads_only_admin_writes(people, client_for, url, role):
    client = client_for(getattr(people, role))
    assert client.get(url).status_code == 200
    body = {"title": "t", "description": "d", "date": "2026-06-01T00:00:00Z",
            "startTime": "2026-06-01T09:00:00Z", "endTime": "2026-06-01T10:00:00Z"}  # fmt: skip
    assert client.post(url, body, format="json").status_code == (201 if role == "admin" else 403)


# -------------------------------------------------------------------------- scoping


def test_student_and_parent_see_school_wide_and_own_class(people, client_for, notices):
    expected = sorted([notices["school_wide"].pk, notices["mine"].pk])
    assert ids(client_for(people.student).get("/api/events/")) == expected
    assert ids(client_for(people.parent).get("/api/events/")) == expected
    assert ids(client_for(people.student).get("/api/announcements/")) == [notices["ann_mine"].pk]


def test_teacher_sees_classes_they_teach(people, client_for, factory, notices):
    client = client_for(people.teacher)
    assert ids(client.get("/api/events/")) == [notices["school_wide"].pk]  # teaches nothing yet
    factory.lesson(teacher=people.teacher_profile, school_class=people.school_class)
    assert ids(client.get("/api/events/")) == sorted(
        [notices["school_wide"].pk, notices["mine"].pk]
    )


def test_admin_sees_everything(people, client_for, notices):
    assert len(ids(client_for(people.admin).get("/api/events/"))) == 3


def test_student_cannot_open_other_class_event(people, client_for, notices):
    url = f"/api/events/{notices['other'].pk}/"
    assert client_for(people.student).get(url).status_code == 404


# ------------------------------------------------------------------ shape & filters


def test_event_create_school_wide_and_validation(people, client_for):
    client = client_for(people.admin)
    body = {"title": "Fair", "description": "d", "startTime": "2026-06-01T09:00:00Z",
            "endTime": "2026-06-01T10:00:00Z", "classId": None}  # fmt: skip
    res = client.post("/api/events/", body, format="json")
    assert res.status_code == 201 and res.json()["class"] is None
    body["endTime"] = "2026-06-01T08:00:00Z"
    assert client.post("/api/events/", body, format="json").status_code == 400


def test_event_date_filter_accepts_date_and_iso(people, client_for):
    on_day = event(start=datetime(2026, 6, 3, 9, tzinfo=UTC))
    event(start=datetime(2026, 6, 4, 9, tzinfo=UTC))
    client = client_for(people.admin)
    assert ids(client.get("/api/events/", {"date": "2026-06-03"})) == [on_day.pk]
    assert ids(client.get("/api/events/", {"date": "2026-06-03T12:00:00.000Z"})) == [on_day.pk]


def test_announcements_newest_first(people, client_for, notices):
    res = client_for(people.admin).get("/api/announcements/", {"ordering": "-date"})
    assert [a["id"] for a in res.json()["results"]] == [
        notices["ann_other"].pk,
        notices["ann_mine"].pk,
    ]


# ------------------------------------------------------------------------ dashboard


@pytest.mark.parametrize("url", ["/api/dashboard/counts/", "/api/dashboard/gender-counts/"])
@pytest.mark.parametrize("role", ROLES)
def test_admin_only_dashboard(people, client_for, url, role):
    res = client_for(getattr(people, role)).get(url)
    assert res.status_code == (200 if role == "admin" else 403)


def test_role_counts_ignore_inactive(people, client_for, factory):
    gone = factory.student()
    gone.user.is_active = False
    gone.user.save()
    counts = client_for(people.admin).get("/api/dashboard/counts/").json()
    # people fixture: 1 admin, 1 teacher, 1 student, 1 parent; `gone` brought its own parent.
    assert counts == {"admin": 1, "teacher": 1, "student": 1, "parent": 2}


def test_gender_counts(people, client_for, factory):
    factory.student(sex="MALE")
    res = client_for(people.admin).get("/api/dashboard/gender-counts/")
    assert res.json() == {"boys": 1, "girls": 1}


def test_weekly_attendance_this_week_only(people, client_for, factory):
    lesson = factory.lesson(teacher=people.teacher_profile, school_class=people.school_class)
    monday = week_start(localdate()) + timedelta(days=1)  # the week starts on Sunday
    mate = factory.student(school_class=people.school_class)
    factory.attendance(date=monday, present=True, student=people.student_profile,
                              lesson=lesson)  # fmt: skip
    factory.attendance(date=monday, present=False, student=mate, lesson=lesson)
    factory.attendance(date=monday - timedelta(days=7), present=True,
                              student=people.student_profile, lesson=lesson)  # fmt: skip
    data = client_for(people.admin).get("/api/dashboard/weekly-attendance/").json()
    assert [d["name"] for d in data] == ["Sun", "Mon", "Tue", "Wed", "Thu"]
    assert data[1] == {"name": "Mon", "present": 1, "absent": 1}
    assert all(d["present"] == d["absent"] == 0 for i, d in enumerate(data) if i != 1)
    # A student only counts their own rows.
    mine = client_for(people.student).get("/api/dashboard/weekly-attendance/").json()
    assert mine[1] == {"name": "Mon", "present": 1, "absent": 0}


def test_student_attendance_rate(people, client_for, factory):
    lesson = factory.lesson(school_class=people.school_class)
    url = f"/api/students/{people.student.pk}/attendance-rate/"
    assert client_for(people.student).get(url).json() == {"rate": None}
    jan_1 = localdate().replace(month=1, day=1)
    for i, present in enumerate([True, True, True, False]):
        factory.attendance(date=jan_1 + timedelta(days=i), present=present,
                                  student=people.student_profile, lesson=lesson)  # fmt: skip
    factory.attendance(
        date=jan_1 - timedelta(days=1), present=False, student=people.student_profile, lesson=lesson
    )  # last year: ignored
    assert client_for(people.parent).get(url).json() == {"rate": 75.0}


def test_attendance_rate_respects_scope(people, client_for, factory):
    stranger = factory.student()
    url = f"/api/students/{stranger.pk}/attendance-rate/"
    assert client_for(people.parent).get(url).status_code == 404
