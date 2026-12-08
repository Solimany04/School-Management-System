import itertools
from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.academics.models import Assignment, Exam, Grade, Lesson, SchoolClass, Subject
from apps.accounts.models import Role, User
from apps.people.models import Parent, Student, Teacher

PASSWORD = "s3cret-Pass!"


@pytest.fixture(autouse=True)
def _clear_cache():
    # Throttle counters live in the cache; clear it so tests don't affect each other.
    cache.clear()


@pytest.fixture(autouse=True)
def _fast_hasher(settings):
    # The default password hasher is deliberately slow; use a fast one in tests.
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def make_user(db):
    """Factory fixture: `make_user("teacher")` creates and returns a user with that role."""

    def _make(role, **extra):
        return User.objects.create_user(
            username=extra.pop("username", f"{role}1"), password=PASSWORD, role=role, **extra
        )

    return _make


@pytest.fixture
def users(make_user):
    """One user per role, keyed by role value."""
    return {role.value: make_user(role.value) for role in Role}


@pytest.fixture
def api():
    return APIClient()


@pytest.fixture
def csrf_api():
    """A client that enforces CSRF like a real browser (the default test clients skip it)."""
    return APIClient(enforce_csrf_checks=True)


# --- Domain factories: small functions that build valid rows; override what a test cares about.
# Counter so unique fields (username, phone, names) never collide inside one test.
_seq = itertools.count(1)


@pytest.fixture
def factory(db, make_user):
    class Factory:
        def grade(self, **kw):
            return Grade.objects.create(**{"level": next(_seq), **kw})

        def subject(self, **kw):
            return Subject.objects.create(**{"name": f"Subject {next(_seq)}", **kw})

        def teacher(self, **kw):
            n = next(_seq)
            user = make_user("teacher", username=f"teacher_{n}")
            return Teacher.objects.create(
                **{"user": user, "address": "1 Main St", "blood_type": "A+", "sex": "MALE",
                   "birthday": date(1980, 1, 1), **kw}
            )  # fmt: skip

        def parent(self, **kw):
            n = next(_seq)
            user = make_user("parent", username=f"parent_{n}")
            return Parent.objects.create(
                **{"user": user, "phone": f"+20100{n:07d}", "address": "1 Main St", **kw}
            )

        def school_class(self, **kw):
            kw.setdefault("grade", self.grade())
            return SchoolClass.objects.create(
                **{"name": f"Class {next(_seq)}", "capacity": 30, **kw}
            )

        def student(self, **kw):
            n = next(_seq)
            user = make_user("student", username=f"student_{n}")
            kw.setdefault("parent", self.parent())
            kw.setdefault("school_class", self.school_class())
            return Student.objects.create(
                **{"user": user, "address": "1 Main St", "blood_type": "O+", "sex": "FEMALE",
                   "birthday": date(2012, 1, 1), **kw}
            )  # fmt: skip

        def lesson(self, **kw):
            kw.setdefault("subject", self.subject())
            kw.setdefault("school_class", self.school_class())
            kw.setdefault("teacher", self.teacher())
            return Lesson.objects.create(
                **{"name": "Lesson", "day": "MONDAY", "start_time": time(9), "end_time": time(10),
                   **kw}
            )  # fmt: skip

        def exam(self, **kw):
            kw.setdefault("lesson", self.lesson())
            start = datetime(2026, 5, 1, 9, tzinfo=UTC)
            return Exam.objects.create(
                **{"title": "Exam", "start_time": start, "end_time": start + timedelta(hours=1),
                   **kw}
            )  # fmt: skip

        def assignment(self, **kw):
            kw.setdefault("lesson", self.lesson())
            start = datetime(2026, 5, 1, 9, tzinfo=UTC)
            return Assignment.objects.create(
                **{"title": "HW", "start_date": start, "due_date": start + timedelta(days=7), **kw}
            )  # fmt: skip

    return Factory()
