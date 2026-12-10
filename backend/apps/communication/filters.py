import django_filters as filters
from django.utils.dateparse import parse_date, parse_datetime
from django.utils.timezone import localdate

from .models import Announcement, Event


def _day(value):
    """Accept `2026-12-10` or a full ISO datetime (what the calendar sends)."""
    dt = parse_datetime(value)
    return localdate(dt) if dt and dt.tzinfo else (dt.date() if dt else parse_date(value))


class EventFilter(filters.FilterSet):
    classId = filters.NumberFilter(field_name="school_class")
    # ?date=...: events starting on that day (in the school's time zone).
    date = filters.CharFilter(method="filter_date")

    class Meta:
        model = Event
        fields = []

    def filter_date(self, qs, name, value):
        day = _day(value)
        return qs.filter(start_time__date=day) if day else qs.none()


class AnnouncementFilter(filters.FilterSet):
    classId = filters.NumberFilter(field_name="school_class")

    class Meta:
        model = Announcement
        fields = []
