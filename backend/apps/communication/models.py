from django.db import models
from django.db.models import F, Q

from apps.core.models import TimeStampedModel


class Event(TimeStampedModel):
    title = models.CharField(max_length=200)
    description = models.TextField()
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    # null = school-wide
    school_class = models.ForeignKey(
        "academics.SchoolClass",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="events",
    )

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="event_end_after_start"
            ),
        ]

    def __str__(self):
        return self.title


class Announcement(TimeStampedModel):
    title = models.CharField(max_length=200)
    description = models.TextField()
    date = models.DateTimeField()
    # null = school-wide
    school_class = models.ForeignKey(
        "academics.SchoolClass",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="announcements",
    )

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return self.title
