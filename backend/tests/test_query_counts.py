"""N+1 guards: a list endpoint must run the same number of queries for 1 row as for many.

An N+1 bug is a serializer that touches a relation (`lesson.subject.name`) without the view's
queryset loading it up front (`select_related` / `prefetch_related`): Django then runs one
extra query per row. On a page of 100 rows against Neon that is 100 round trips.

Each test counts the queries for a list with one "batch" of data, adds two more batches, and
asserts (with pytest-django's `django_assert_num_queries`) that the count did not change.
The count itself is not hard-coded, so adding a field never breaks these tests; only a
per-row query does.
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

LISTS = [
    "grades", "subjects", "classes", "teachers", "students", "parents", "lessons", "exams",
    "assignments", "results", "attendance", "events", "announcements",
]  # fmt: skip
DASHBOARD = ["dashboard/counts", "dashboard/gender-counts", "dashboard/weekly-attendance"]


@pytest.fixture
def batches(factory, people):
    """`batches.add_batch()` adds one more of everything, all visible to every role in `people`.

    Every batch hangs off the same teacher, parent and student class, so the scoped lists of
    the teacher, student and parent grow too, not just the admin's.
    """
    teacher, parent = people.teacher_profile, people.parent_profile
    home_class = people.school_class
    home_class.supervisor = teacher
    home_class.save()

    class Batches:
        def add_batch(self):
            subject = factory.subject()
            teacher.subjects.add(subject)
            other_class = factory.school_class(supervisor=teacher)
            child = factory.student(parent=parent, school_class=home_class)
            factory.student(school_class=other_class)
            for cls in (home_class, other_class):
                lesson = factory.lesson(subject=subject, school_class=cls, teacher=teacher)
                exam = factory.exam(lesson=lesson)
                assignment = factory.assignment(lesson=lesson)
                for student in (people.student_profile, child):
                    factory.result(score=80, exam=exam, student=student)
                    factory.result(score=70, assignment=assignment, student=student)
                    factory.attendance(
                        date=date.today() - timedelta(days=_next_day()),
                        present=True, student=student, lesson=lesson,
                    )  # fmt: skip
            now = datetime.now(UTC)
            factory.event(
                title="Trip", description="-", start_time=now, end_time=now + timedelta(hours=1),
                school_class=home_class,
            )  # fmt: skip
            factory.announcement(title="News", description="-", date=now, school_class=home_class)

    return Batches()


_day = iter(range(1, 10_000))


def _next_day() -> int:
    """Each attendance row gets its own date, so (student, lesson, date) stays unique."""
    return next(_day)


def _count(client, url: str) -> int:
    with CaptureQueriesContext(connection) as ctx:
        response = client.get(url)
    assert response.status_code == 200, (url, response.status_code)
    return len(ctx.captured_queries)


def _assert_flat(client, url, batches, django_assert_num_queries):
    # Warm-up: the first request of a client creates its session (extra queries). Later ones
    # only read it, which is what a logged-in browser does all the time.
    client.get(url)
    batches.add_batch()
    expected = _count(client, url)
    batches.add_batch()
    batches.add_batch()
    with django_assert_num_queries(expected):
        client.get(url)


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["admin", "teacher", "student", "parent"])
@pytest.mark.parametrize("endpoint", LISTS)
def test_list_query_count_is_flat(
    endpoint, role, people, batches, client_for, django_assert_num_queries
):
    client = client_for(getattr(people, role))
    url = f"/api/{endpoint}/"
    if client.get(url).status_code == 403:
        pytest.skip(f"{role} may not list {endpoint}")
    _assert_flat(client, url, batches, django_assert_num_queries)


@pytest.mark.django_db
@pytest.mark.parametrize("endpoint", DASHBOARD)
def test_dashboard_query_count_is_flat(
    endpoint, people, batches, client_for, django_assert_num_queries
):
    _assert_flat(client_for(people.admin), f"/api/{endpoint}/", batches, django_assert_num_queries)
