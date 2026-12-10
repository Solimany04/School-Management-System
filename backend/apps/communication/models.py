from django.db import models
from django.db.models import F, Q

from apps.accounts.models import Role
from apps.core.models import TimeStampedModel
from apps.core.querysets import ScopedQuerySet


class ClassNoticeQuerySet(ScopedQuerySet):
    """Events and announcements: school-wide rows (no class) plus the user's classes."""

    def for_user(self, user):
        if user.role == Role.ADMIN:
            return self
        school_wide = Q(school_class__isnull=True)
        if user.role == Role.TEACHER:
            mine = Q(school_class__lessons__teacher=user.pk) | Q(school_class__supervisor=user.pk)
        elif user.role == Role.STUDENT:
            mine = Q(school_class__students=user.pk)
        elif user.role == Role.PARENT:
            mine = Q(school_class__students__parent=user.pk)
        else:
            return self.none()
        # distinct(): joining through lessons/students can repeat a row.
        return self.filter(school_wide | mine).distinct()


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

    objects = ClassNoticeQuerySet.as_manager()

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

    objects = ClassNoticeQuerySet.as_manager()

    class Meta:
        ordering = ["-date"]

    def __str__(self):
        return self.title
