"""Working days and hours are per-school settings; Sunday..Thursday is only the default."""

from datetime import date, time

import pytest

from apps.core.models import Weekday, school_weekday, week_start
from apps.tenancy.models import DEFAULT_WORKING_DAYS, SchoolSettings
from apps.tenancy.services import create_school

# 2026-12-06 is a Sunday.
SUNDAY = date(2026, 12, 6)


def test_weekday_order():
    assert Weekday.values == [
        "SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY",
    ]  # fmt: skip


def test_default_week_is_sunday_to_thursday(school):
    settings = SchoolSettings.for_school(school.pk)
    assert settings.working_days == list(DEFAULT_WORKING_DAYS) == Weekday.values[:5]
    assert (settings.day_starts_at, settings.day_ends_at) == (time(7, 30), time(15))


@pytest.mark.parametrize("offset", range(7))
def test_week_start_is_the_sunday_on_or_before(offset):
    assert week_start(date(2026, 12, 6 + offset)) == SUNDAY


@pytest.mark.parametrize(
    ("day", "expected"),
    [
        (date(2026, 12, 6), Weekday.SUNDAY),
        (date(2026, 12, 10), Weekday.THURSDAY),
        (date(2026, 12, 11), Weekday.FRIDAY),
        (date(2026, 12, 12), Weekday.SATURDAY),
    ],
)
def test_school_weekday(day, expected):
    assert school_weekday(day) == expected


def lesson_body(people, factory, day="MONDAY", start="09:00", end="10:00"):
    return {
        "name": "Math", "day": day, "startTime": start, "endTime": end,
        "subjectId": factory.subject().pk, "classId": people.school_class.pk,
        "teacherId": people.teacher.pk,
    }  # fmt: skip


def post_lesson(people, client_for, factory, **kwargs):
    body = lesson_body(people, factory, **kwargs)
    return client_for(people.admin).post("/api/lessons/", body, format="json")


def set_week(school, **values):
    SchoolSettings.objects.filter(school=school).update(**values)


MONDAY_TO_FRIDAY = ["MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"]


def test_friday_lesson_is_rejected_by_default(people, client_for, factory):
    res = post_lesson(people, client_for, factory, day="FRIDAY")
    assert res.status_code == 400
    assert res.json()["day"] == ["This school does not work on that day."]


def test_each_school_has_its_own_week(people, school, client_for, factory):
    set_week(school, working_days=MONDAY_TO_FRIDAY)
    assert post_lesson(people, client_for, factory, day="FRIDAY").status_code == 201
    assert "day" in post_lesson(people, client_for, factory, day="SUNDAY").json()


def test_another_schools_week_does_not_apply(people, client_for, factory):
    other = create_school(slug="school-b", name={"en": "School B"})
    set_week(other, working_days=MONDAY_TO_FRIDAY)
    assert post_lesson(people, client_for, factory, day="SUNDAY").status_code == 201
    assert "day" in post_lesson(people, client_for, factory, day="FRIDAY").json()


def test_school_without_a_settings_row_uses_the_defaults(people, school, client_for, factory):
    SchoolSettings.objects.filter(school=school).delete()
    assert "day" in post_lesson(people, client_for, factory, day="FRIDAY").json()
    assert post_lesson(people, client_for, factory, day="SUNDAY").status_code == 201


@pytest.mark.parametrize(
    ("start", "end", "field"),
    [("07:29", "08:00", "startTime"), ("14:00", "15:01", "endTime")],
)
def test_lesson_outside_school_hours(start, end, field, people, client_for, factory):
    res = post_lesson(people, client_for, factory, start=start, end=end)
    assert res.status_code == 400
    assert res.json()[field] == ["Lessons must be within school hours (07:30-15:00)."]


def test_lesson_may_fill_the_whole_school_day(people, client_for, factory):
    res = post_lesson(people, client_for, factory, start="07:30", end="15:00")
    assert res.status_code == 201, res.json()


def test_hours_message_uses_the_schools_hours(people, school, client_for, factory):
    set_week(school, day_starts_at=time(8), day_ends_at=time(13, 15))
    res = post_lesson(people, client_for, factory, start="13:00", end="14:00")
    assert res.json()["endTime"] == ["Lessons must be within school hours (08:00-13:15)."]


def test_removed_day_keeps_lessons_but_editing_needs_a_valid_day(
    people, school, client_for, factory
):
    lesson = factory.lesson(school_class=people.school_class, day="SUNDAY")
    set_week(school, working_days=MONDAY_TO_FRIDAY)
    client = client_for(people.admin)
    url = f"/api/lessons/{lesson.pk}/"
    assert client.get(url).json()["day"] == "SUNDAY"
    res = client.patch(url, {"name": "Algebra"}, format="json")
    assert res.status_code == 400 and "day" in res.json()
    res = client.patch(url, {"name": "Algebra", "day": "MONDAY"}, format="json")
    assert res.status_code == 200, res.json()


def test_weekly_attendance_lists_the_schools_working_days(people, school, client_for):
    set_week(school, working_days=MONDAY_TO_FRIDAY)
    data = client_for(people.admin).get("/api/dashboard/weekly-attendance/").json()
    assert [d["name"] for d in data] == ["Mon", "Tue", "Wed", "Thu", "Fri"]
