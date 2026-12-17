from django.db import models
from django.db.models import F, Q

from apps.accounts.models import RoleKind
from apps.core.querysets import ScopedQuerySet
from apps.tenancy.models import TenantModel


class ClassNoticeQuerySet(ScopedQuerySet):
    """Events and announcements: school-wide rows (no class) plus the user's classes."""

    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind == RoleKind.ADMIN:
            return qs
        school_wide = Q(school_class__isnull=True)
        user = ctx.user
        if ctx.kind == RoleKind.TEACHER:
            mine = Q(school_class__lessons__teacher=user.pk) | Q(school_class__supervisor=user.pk)
        elif ctx.kind == RoleKind.STUDENT:
            mine = Q(school_class__students=user.pk)
        elif ctx.kind == RoleKind.PARENT:
            mine = Q(school_class__students__parent=user.pk)
        else:
            return qs.none()
        # distinct(): joining through lessons/students can repeat a row.
        return qs.filter(school_wide | mine).distinct()


class Event(TenantModel):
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


class Announcement(TenantModel):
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
