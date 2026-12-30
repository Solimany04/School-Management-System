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
from apps.audit.models import AuditLog
from apps.communication.models import Announcement, Event
from apps.people.models import Parent, Student, Teacher
from apps.people.services import add_membership
from apps.tenancy.models import PermissionRequest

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
    factory.student(
        school_class=demo_class, school=demo_class.school
    )  # would block --reset (PROTECT)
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


def test_every_seeded_person_has_the_matching_membership(seed):
    from apps.tenancy.models import Membership, School

    seed()
    school = School.objects.get(slug="demo-a")
    expected = {
        "admin": "manager",
        "teacher": "teacher",
        "student": "student",
        "parent": "guardian",
    }
    for username in LOGINS:
        membership = Membership.objects.get(user__username=username, school=school)
        assert membership.role.code == expected[username.rstrip("0123456789")]
        assert membership.is_active
    # One membership each, plus a second one for the shared teacher and parent.
    # (platform1 has none.)
    assert Membership.objects.count() == User.objects.count() + 2 - 1


def test_reset_and_wipe_drop_demo_memberships_but_keep_school_and_roles(seed):
    from apps.tenancy.models import Membership, Role, School

    seed()
    before = (Membership.objects.count(), Role.objects.count(), School.objects.count())
    for flag in ("--reset", "--wipe"):
        seed(flag, "--yes-really")
        assert (Membership.objects.count(), Role.objects.count(), School.objects.count()) == before
        assert not Membership.objects.filter(user__isnull=True).exists()


def test_wipe_leaves_other_schools_people_alone(seed, factory):
    from apps.tenancy.models import Membership
    from apps.tenancy.services import create_school

    seed()
    other = create_school(slug="other", name={"en": "Other"})
    teacher = factory.teacher(school=other)
    seed("--wipe", "--yes-really")
    assert Membership.objects.filter(user=teacher.user, school=other).exists()


def test_seeded_lessons_are_valid_after_a_visitor_changed_the_week(seed):
    from apps.tenancy.models import SchoolSettings

    seed()
    SchoolSettings.objects.update(working_days=["FRIDAY"], day_starts_at="12:00")
    seed("--wipe", "--yes-really")
    for lesson in Lesson.objects.all():
        lesson.full_clean()  # working day, school hours and no overlaps


def test_two_schools_with_their_own_branding_and_week(seed):
    from apps.tenancy.models import SchoolSettings

    seed()
    a, b = (SchoolSettings.objects.get(school__slug=slug) for slug in ("demo-a", "demo-b"))
    for field in ("contract_branding", "current_branding"):
        assert getattr(a, field) and getattr(b, field)
        assert getattr(a, field) != getattr(b, field)
    assert a.contract_branding != a.current_branding
    assert b.working_days == ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"]
    assert Lesson.objects.filter(school__slug="demo-b").exists()
    for lesson in Lesson.objects.all():
        lesson.full_clean()  # own school's week and hours; no teacher in two places at once


def test_teacher_and_parent_are_shared_between_the_schools(seed):
    from apps.tenancy.models import Membership

    seed()
    for username, role in (("teacher1", "teacher"), ("parent1", "guardian")):
        memberships = Membership.objects.filter(user__username=username, is_active=True)
        assert {(m.school.slug, m.role.code) for m in memberships} == {
            ("demo-a", role),
            ("demo-b", role),
        }
    for slug in ("demo-a", "demo-b"):
        assert Lesson.objects.filter(school__slug=slug, teacher__user__username="teacher1").exists()
        assert Student.objects.filter(school__slug=slug, parent__user__username="parent1").exists()


def test_each_manager_manages_one_school_and_sees_only_its_students(seed, api):
    from apps.tenancy.models import Membership

    seed()
    for username, slug in (("admin1", "demo-a"), ("admin2", "demo-b")):
        assert [
            (m.school.slug, m.role.code)
            for m in Membership.objects.filter(user__username=username, is_active=True)
        ] == [(slug, "manager")]
        api.force_authenticate(User.objects.get(username=username))
        response = api.get("/api/students/?page_size=100")
        assert response.status_code == 200
        seen = {row["id"] for row in response.json()["results"]}
        mine = Student.objects.filter(school__slug=slug).values_list("pk", flat=True)
        assert seen == set(mine)


def test_a_plain_run_moves_an_old_second_manager_to_school_b(seed):
    from apps.tenancy.models import Membership, School
    from apps.tenancy.services import create_school

    # What an earlier full seed left behind: admin2 as a second manager of school A.
    school_a = create_school(slug="demo-a", name={"en": "Demo School A"})
    old = User.objects.create_superuser("admin2", "admin2@example.com", "x")
    add_membership(old, school_a, "manager")
    seed()
    active = Membership.objects.filter(user=old, is_active=True)
    assert [m.school for m in active] == [School.objects.get(slug="demo-b")]


def test_wipe_restores_both_schools_settings_and_keeps_audit_rows(seed):
    from apps.tenancy.models import School, SchoolSettings

    seed()

    def snapshot():
        return list(
            SchoolSettings.objects.order_by("school__slug").values(
                "school__slug", "school__name", "school__status", "enabled_languages",
                "default_language", "classmate_fields", "working_days", "day_starts_at",
                "day_ends_at", "contract_branding", "current_branding",
            )
        )  # fmt: skip

    first, rows = snapshot(), counts()
    SchoolSettings.objects.update(
        enabled_languages=["ar"], default_language="ar", classmate_fields=[],
        working_days=["SATURDAY"], day_starts_at="12:00", day_ends_at="13:00",
        contract_branding={}, current_branding={"primaryColor": "#000000"},
    )  # fmt: skip
    School.objects.update(status=School.Status.SUSPENDED, name={"en": "Renamed"})
    manager = User.objects.get(username="admin2")
    membership = manager.memberships.get()
    PermissionRequest.objects.create(
        school=membership.school, requested_by=membership, action_type="reset_password",
        target={"userId": 1}, reason="please",
    )  # fmt: skip
    entry = AuditLog.objects.create(
        school=membership.school, actor_user=manager, actor_label="admin2",
        acting_as_membership=membership, action="update",
    )  # fmt: skip
    seed("--wipe", "--yes-really")
    assert snapshot() == first
    assert counts() == rows
    assert not PermissionRequest.objects.exists()
    entry.refresh_from_db()  # still there, with the label but without the deleted user
    assert (entry.actor_label, entry.actor_user_id) == ("admin2", None)


def test_wipe_never_touches_a_non_demo_school(seed, factory):
    from apps.tenancy.services import create_school

    seed()
    other = create_school(slug="other", name={"en": "Other"})
    student = factory.student(school=other)
    seed("--wipe", "--yes-really")
    seed("--reset", "--yes-really")
    assert Student.objects.filter(pk=student.pk, school=other).exists()


def test_platform_admin_has_the_flag_and_no_membership(seed, api):
    seed()
    user = User.objects.get(username="platform1")
    assert user.is_platform_admin
    assert list(User.objects.filter(is_demo_readonly=True)) == [user]
    assert not user.memberships.exists()
    response = api.post("/api/auth/login/", {"username": "platform1", "password": "demo-test-pass"})
    assert response.json()["role"] == "platform"


def test_no_demo_account_is_staff_or_superuser(seed):
    seed()
    assert not User.objects.filter(is_superuser=True).exists()
    assert not User.objects.filter(is_staff=True).exists()


@pytest.mark.parametrize("flags", [(), ("--reset", "--yes-really"), ("--wipe", "--yes-really")])
def test_an_old_superuser_admin1_loses_django_admin_access(seed, flags):
    seed()
    User.objects.filter(username="admin1").update(is_superuser=True, is_staff=True)
    seed(*flags)
    admin = User.objects.get(username="admin1")
    assert not admin.is_superuser and not admin.is_staff
