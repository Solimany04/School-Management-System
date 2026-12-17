import itertools
from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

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
from apps.accounts.models import RoleKind, User
from apps.communication.models import Announcement, Event
from apps.people.models import Parent, Student, Teacher
from apps.tenancy.models import Membership, Role
from apps.tenancy.services import create_school

PASSWORD = "s3cret-Pass!"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Throttle counters live in the cache; clear it so tests don't affect each other.
    cache.clear()


@pytest.fixture(autouse=True)
def _fast_hasher(settings):
    # The default password hasher is deliberately slow; use a fast one in tests.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


# API kind -> code of the default role that has it.
ROLE_CODES = {"admin": "manager", "teacher": "teacher", "student": "student", "parent": "guardian"}


@pytest.fixture
def school(db):
    """The default school. Factories put every row they create in it unless told otherwise."""
    return create_school(slug="school-a", name={"en": "School A"})


@pytest.fixture
def make_user(db, school):
    """Factory fixture: `make_user("teacher")` creates a user who is a teacher in `school`.

    `kind` is one of admin / teacher / student / parent. Pass `school=other` to join another
    school, or `school=None` to create a user with no membership at all.
    """
    default = school

    def _make(kind, school=default, **extra):
        user = User.objects.create_user(
            username=extra.pop("username", f"{kind}1"), password=PASSWORD, **extra
        )
        if school is not None:
            join(user, kind, school)
        return user

    return _make


def join(user, kind, school):
    """Give `user` a membership in `school` with the default role of that kind."""
    role = Role.objects.get(school=school, code=ROLE_CODES[kind])
    return Membership.objects.create(user=user, school=school, role=role)


@pytest.fixture
def users(make_user):
    """One user per kind, keyed by kind value."""
    return {kind.value: make_user(kind.value) for kind in RoleKind}


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def csrf_api():
    """A client that enforces CSRF like a real browser (the default test clients skip it)."""
    return APIClient(enforce_csrf_checks=True)


# --- Domain factories: small functions that build valid rows; override what a test cares about.
# Defaults for related rows are built only when not passed (`kw.setdefault(k, make())` would
# build them every time, leaving stray rows that break count-based tests).
# Counter so unique fields (username, phone, names) never collide inside one test.
_seq = itertools.count(1)


@pytest.fixture
def factory(db, make_user, school):
    class Factory:
        # Every school-owned row gets `school` unless the test passes its own (`school=other`).
        # Related rows built by default join the same school, so cross-school mixes only
        # happen when a test asks for them.
        def __init__(self):
            self.school = school

        def _school(self, kw):
            kw.setdefault("school", self.school)
            return kw["school"]

        def grade(self, **kw):
            self._school(kw)
            return Grade.objects.create(**{"level": next(_seq), **kw})

        def subject(self, **kw):
            self._school(kw)
            return Subject.objects.create(**{"name": f"Subject {next(_seq)}", **kw})

        def teacher(self, **kw):
            n = next(_seq)
            user = make_user(
                "teacher", username=f"teacher_{n}", school=kw.pop("school", self.school)
            )
            return Teacher.objects.create(
                **{"user": user, "address": "1 Main St", "blood_type": "A+", "sex": "MALE",
                   "birthday": date(1980, 1, 1), **kw}
            )  # fmt: skip

        def teacher_for(self, user, **kw):
            """A Teacher profile for an existing user (who may belong to several schools)."""
            return Teacher.objects.create(
                **{"user": user, "address": "1 Main St", "blood_type": "A+", "sex": "MALE",
                   "birthday": date(1980, 1, 1), **kw}
            )  # fmt: skip

        def parent(self, **kw):
            n = next(_seq)
            user = make_user("parent", username=f"parent_{n}", school=kw.pop("school", self.school))
            return Parent.objects.create(
                **{"user": user, "phone": f"+20100{n:07d}", "address": "1 Main St", **kw}
            )

        def school_class(self, **kw):
            school = self._school(kw)
            if "grade" not in kw:
                kw["grade"] = self.grade(school=school)
            return SchoolClass.objects.create(
                **{"name": f"Class {next(_seq)}", "capacity": 30, **kw}
            )

        def student(self, **kw):
            n = next(_seq)
            school = self._school(kw)
            user = make_user("student", username=f"student_{n}", school=school)
            if "parent" not in kw:
                kw["parent"] = self.parent(school=school)
            if "school_class" not in kw:
                kw["school_class"] = self.school_class(school=school)
            return Student.objects.create(
                **{"user": user, "address": "1 Main St", "blood_type": "O+", "sex": "FEMALE",
                   "birthday": date(2012, 1, 1), **kw}
            )  # fmt: skip

        def lesson(self, **kw):
            school = self._school(kw)
            if "subject" not in kw:
                kw["subject"] = self.subject(school=school)
            if "school_class" not in kw:
                kw["school_class"] = self.school_class(school=school)
            if "teacher" not in kw:
                kw["teacher"] = self.teacher(school=school)
            return Lesson.objects.create(
                **{"name": "Lesson", "day": "MONDAY", "start_time": time(9), "end_time": time(10),
                   **kw}
            )  # fmt: skip

        def exam(self, **kw):
            school = self._school(kw)
            if "lesson" not in kw:
                kw["lesson"] = self.lesson(school=school)
            start = datetime(2026, 5, 1, 9, tzinfo=UTC)
            return Exam.objects.create(
                **{"title": "Exam", "start_time": start, "end_time": start + timedelta(hours=1),
                   **kw}
            )  # fmt: skip

        def assignment(self, **kw):
            school = self._school(kw)
            if "lesson" not in kw:
                kw["lesson"] = self.lesson(school=school)
            start = datetime(2026, 5, 1, 9, tzinfo=UTC)
            return Assignment.objects.create(
                **{"title": "HW", "start_date": start, "due_date": start + timedelta(days=7), **kw}
            )  # fmt: skip

        def result(self, **kw):
            # The school follows the exam / assignment / student the result points at.
            source = kw.get("exam") or kw.get("assignment") or kw["student"]
            kw.setdefault("school", source.school)
            return Result.objects.create(**kw)

        def attendance(self, **kw):
            kw.setdefault("school", kw["lesson"].school)
            return Attendance.objects.create(**kw)

        def event(self, **kw):
            kw.setdefault(
                "school", kw["school_class"].school if kw.get("school_class") else self.school
            )
            return Event.objects.create(**kw)

        def announcement(self, **kw):
            kw.setdefault(
                "school", kw["school_class"].school if kw.get("school_class") else self.school
            )
            return Announcement.objects.create(**kw)

    return Factory()


@pytest.fixture
def client_for(db):
    """`client_for(user)` returns an APIClient already logged in as that user.

    The user acts as their first membership; pass `membership=` to act as another one.
    """

    def _client(user, membership=None):
        client = APIClient()
        client.force_authenticate(user)  # skips login + CSRF; auth itself is tested elsewhere
        if membership is not None:
            # The active membership lives in the session; the test client keeps its cookie.
            session = client.session
            session["membership_id"] = membership.pk
            session.save()
        return client

    return _client


@pytest.fixture
def people(factory, make_user):
    """One user per role with a real profile, wired together.

    `student` is in `school_class` and is the child of `parent`. `teacher` supervises
    nothing and teaches nothing yet; tests add what they need.
    """
    from types import SimpleNamespace

    parent = factory.parent()
    school_class = factory.school_class()
    student = factory.student(parent=parent, school_class=school_class)
    teacher = factory.teacher()
    admin = make_user("admin", username="admin_x")
    return SimpleNamespace(
        admin=admin, teacher=teacher.user, student=student.user, parent=parent.user,
        teacher_profile=teacher, student_profile=student, parent_profile=parent,
        school_class=school_class,
    )  # fmt: skip
