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
    """School days, in order. The school week is Sunday to Thursday (owner, 2026-12-10)."""

    SUNDAY = "SUNDAY", "Sunday"
    MONDAY = "MONDAY", "Monday"
    TUESDAY = "TUESDAY", "Tuesday"
    WEDNESDAY = "WEDNESDAY", "Wednesday"
    THURSDAY = "THURSDAY", "Thursday"


def week_start(day: date) -> date:
    """The Sunday on or before `day`: the first school day of its week."""
    # date.weekday() counts Monday=0 .. Sunday=6, so Sunday is (weekday + 1) % 7 days back.
    return day - timedelta(days=(day.weekday() + 1) % 7)


def school_weekday(day: date) -> "Weekday | None":
    """The Weekday for a calendar date, or None on a weekend (Friday, Saturday)."""
    offset = (day - week_start(day)).days  # 0 = Sunday .. 6 = Saturday
    days = list(Weekday)
    return days[offset] if offset < len(days) else None


def weekday_order(field: str = "day"):
    """Sort key for a Weekday column in school order (Sunday first), not alphabetical."""
    return models.Case(
        *(models.When(**{field: day}, then=i) for i, day in enumerate(Weekday.values)),
        output_field=models.IntegerField(),
    )
