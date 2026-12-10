from io import StringIO

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection

from apps.academics.models import (
    Assignment,
    Attendance,
    Exam,
    Grade,
    Lesson,
    Result,
    SchoolClass,
    Subject,
)
from apps.accounts.models import User
from apps.communication.models import Announcement, Event
from apps.people.models import Parent, Student, Teacher

MODELS = [
    User, Grade, Subject, SchoolClass, Teacher, Parent, Student, Lesson,
    Exam, Assignment, Result, Attendance, Event, Announcement,
]  # fmt: skip
LOGINS = ["admin1", "teacher1", "student1", "parent1"]


@pytest.fixture
def seed(db, monkeypatch):
    # pytest-django runs with DEBUG=False, so the password must come from the environment.
    monkeypatch.setenv("DEMO_PASSWORD", "demo-test-pass")

    def run(*args):
        call_command("seed_demo", "--small", *args, stdout=StringIO())

    return run


def counts():
    return {m.__name__: m.objects.count() for m in MODELS}


def test_every_role_can_log_in(seed, api):
    seed()
    for username in LOGINS:
        response = api.post(
            "/api/auth/login/", {"username": username, "password": "demo-test-pass"}
        )
        assert response.status_code == 200, username
        assert response.json()["role"] == username.rstrip("0123456789")


def test_creates_data_for_every_model(seed):
    seed()
    assert all(n > 0 for n in counts().values()), counts()


def test_second_run_changes_nothing(seed):
    seed()
    first = counts()
    seed()
    assert counts() == first


def test_database_constraints_hold(seed):
    seed()
    # Every result has exactly one source and belongs to a student of that lesson's class.
    for r in Result.objects.select_related("exam__lesson", "assignment__lesson", "student"):
        assert bool(r.exam_id) != bool(r.assignment_id)
        lesson = (r.exam or r.assignment).lesson
        assert lesson.school_class_id == r.student.school_class_id
    # Attendance students are in the lesson's class; classes are within capacity.
    for a in Attendance.objects.select_related("student", "lesson"):
        assert a.student.school_class_id == a.lesson.school_class_id
    for c in SchoolClass.objects.all():
        assert c.students.count() <= c.capacity
    # Postgres re-checks every CHECK/UNIQUE constraint on the existing rows.
    with connection.cursor() as cursor:
        cursor.execute("SET CONSTRAINTS ALL IMMEDIATE")


def test_no_timetable_overlaps(seed):
    seed()
    for field in ("school_class_id", "teacher_id"):
        seen = set()
        for lesson in Lesson.objects.all():
            key = (getattr(lesson, field), lesson.day, lesson.start_time)
            assert key not in seen
            seen.add(key)


def test_password_required_outside_debug(db, monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo", "--small")


def test_reset_refused_without_debug_or_flag(seed):
    seed()
    with pytest.raises(CommandError, match="--yes-really"):
        seed("--reset")
    assert User.objects.filter(username="teacher1").exists()


def test_reset_with_flag_rebuilds_same_data(seed):
    seed()
    first = counts()
    seed("--reset", "--yes-really")
    assert counts() == first


def test_reset_keeps_unrelated_data(seed, factory):
    seed()
    other = factory.student()
    seed("--reset", "--yes-really")
    assert Student.objects.filter(pk=other.pk).exists()


def test_wipe_refused_without_debug_or_flag(seed):
    seed()
    with pytest.raises(CommandError, match="--yes-really"):
        seed("--wipe")


def test_wipe_removes_visitor_changes_and_rebuilds(seed, factory):
    """The nightly demo reset: whatever visitors did, the demo comes back exactly as seeded."""
    seed()
    first = counts()
    demo_class = SchoolClass.objects.order_by("pk").first()
    factory.student(school_class=demo_class)  # would block --reset (PROTECT)
    demo_class.name = "Renamed by a visitor"
    demo_class.save()
    User.objects.filter(username="teacher1").update(is_active=False)  # "deleted" in the UI
    seed("--wipe", "--yes-really")
    assert counts() == first
    assert User.objects.get(username="teacher1").is_active
    assert not SchoolClass.objects.filter(name="Renamed by a visitor").exists()


def test_wipe_keeps_the_owners_superuser(seed):
    seed()
    owner = User.objects.create_superuser("owner", "owner@example.com", "x")
    seed("--wipe", "--yes-really")
    assert User.objects.filter(pk=owner.pk).exists()
