from datetime import date, timedelta

from django.db import models


class TimeStampedModel(models.Model):
    # abstract = no table of its own; subclasses get these columns.
    created_at = models.DateTimeField(auto_now_add=True)  # set once, on INSERT
    updated_at = models.DateTimeField(auto_now=True)  # refreshed on every save()

    class Meta:
        abstract = True


class Sex(models.TextChoices):
    MALE = "MALE", "Male"
    FEMALE = "FEMALE", "Female"


class Weekday(models.TextChoices):
    """Calendar days, Sunday first. Which of them a school works is its own setting
    (`SchoolSettings.working_days`)."""

    # The order matters: it matches week_start() and is the order used for sorting.
    SUNDAY = "SUNDAY", "Sunday"
    MONDAY = "MONDAY", "Monday"
    TUESDAY = "TUESDAY", "Tuesday"
    WEDNESDAY = "WEDNESDAY", "Wednesday"
    THURSDAY = "THURSDAY", "Thursday"
    FRIDAY = "FRIDAY", "Friday"
    SATURDAY = "SATURDAY", "Saturday"


def week_start(day: date) -> date:
    """The Sunday on or before `day`: the first day of its calendar week."""
    # date.weekday() counts Monday=0 .. Sunday=6, so Sunday is (weekday + 1) % 7 days back.
    return day - timedelta(days=(day.weekday() + 1) % 7)


def school_weekday(day: date) -> Weekday:
    """The Weekday of a calendar date (whether a school works it is the school's setting)."""
    return list(Weekday)[(day - week_start(day)).days]  # 0 = Sunday .. 6 = Saturday


def weekday_order(field: str = "day"):
    """Sort key for a Weekday column in school order (Sunday first), not alphabetical."""
    return models.Case(
        *(models.When(**{field: day}, then=i) for i, day in enumerate(Weekday.values)),
        output_field=models.IntegerField(),
    )
