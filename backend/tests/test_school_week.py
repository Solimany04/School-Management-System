"""The school week runs Sunday..Thursday (owner, 2026-12-10)."""

from datetime import date

import pytest

from apps.core.models import Weekday, school_weekday, week_start

# 2026-12-06 is a Sunday.
SUNDAY = date(2026, 12, 6)


def test_weekday_order():
    assert [d.value for d in Weekday] == ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY"]


@pytest.mark.parametrize("offset", range(7))
def test_week_start_is_the_sunday_on_or_before(offset):
    assert week_start(date(2026, 12, 6 + offset)) == SUNDAY


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 6), Weekday.SUNDAY),
        (date(2026, 12, 10), Weekday.THURSDAY),
        (date(2026, 12, 11), None),  # Friday
        (date(2026, 12, 12), None),  # Saturday
    ],
)
def test_school_weekday(day, expected):
    assert school_weekday(day) == expected


def test_friday_lesson_is_rejected(people, client_for, factory):
    body = {
        "name": "Math", "day": "FRIDAY", "startTime": "09:00", "endTime": "10:00",
        "subjectId": factory.subject().pk, "classId": people.school_class.pk,
        "teacherId": people.teacher.pk,
    }  # fmt: skip
    res = client_for(people.admin).post("/api/lessons/", body, format="json")
    assert res.status_code == 400 and "day" in res.json()
