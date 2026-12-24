"""The audit log: an append-only history of who did what, where and when.

A row is written once and never changes. Three layers enforce that, from the friendliest to
the strictest: `save()` / `delete()` raise in Python, the queryset's `update()` / `delete()`
raise too, and a trigger created in the migration makes PostgreSQL itself refuse UPDATE and
DELETE (so even raw SQL or the Django shell cannot rewrite history).
"""

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.accounts.models import RoleKind
from apps.core.querysets import ScopedQuerySet


class AuditLogImmutable(Exception):
    """Raised on any attempt to change or remove an audit row."""


class AuditLogQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        # Only a manager (kind "admin") may read the log, and only their own school's rows.
        # Rows with no school (platform events) are never in any school's view.
        if ctx.kind != RoleKind.ADMIN:
            return self.none()
        return self.in_school(ctx)

    # QuerySet.update()/delete() go straight to SQL and never call the model's save()/delete(),
    # so the model-level guards alone would not be enough.
    def update(self, **kwargs):
        raise AuditLogImmutable("Audit log rows cannot be updated.")

    def delete(self):
        raise AuditLogImmutable("Audit log rows cannot be deleted.")

    def bulk_update(self, objs, fields, batch_size=None):
        raise AuditLogImmutable("Audit log rows cannot be updated.")


class AuditLog(models.Model):
    # Not a TenantModel: `school` is NULL for platform-level events (a platform admin logging
    # in has no school). PROTECT: a school with history cannot be deleted by accident.
    school = models.ForeignKey(
        "tenancy.School", null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    # SET_NULL keeps the row when a user is deleted; `actor_label` is the username at the time,
    # so the history still says who it was. (The trigger allows exactly this one UPDATE.)
    actor_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    actor_label = models.CharField(max_length=150, blank=True)
    # The membership the actor was using ("acting as") when they did it.
    # v1.2 adds `acting_as_student` here, for family profiles. Not needed yet.
    acting_as_membership = models.ForeignKey(
        "tenancy.Membership", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    # Dotted verbs: "create", "update", "delete", "attendance.bulk", "auth.login", ...
    action = models.CharField(max_length=50, db_index=True)
    # What it was done to. target_id is text so any kind of primary key fits; target_label is
    # str(obj) at the time, because the object may be gone or renamed later.
    target_type = models.CharField(max_length=100, blank=True)  # "academics.lesson"
    target_id = models.CharField(max_length=64, blank=True)
    target_label = models.CharField(max_length=255, blank=True)

    # Field-level snapshots. An update stores only the fields that changed, a create only
    # `after`, a delete only `before`. Never holds passwords or tokens (see services.py).
    before = models.JSONField(null=True, blank=True)
    after = models.JSONField(null=True, blank=True)

    ip = models.GenericIPAddressField(null=True, blank=True)
    request_id = models.CharField(max_length=64, blank=True)
    at = models.DateTimeField(default=timezone.now, db_index=True)

    objects = AuditLogQuerySet.as_manager()

    class Meta:
        ordering = ["-at", "-id"]
        indexes = [models.Index(fields=["school", "-at"], name="audit_school_at_idx")]

    def __str__(self):
        return (
            f"{self.at:%Y-%m-%d %H:%M} {self.actor_label or '-'} {self.action} {self.target_type}"
        )

    def save(self, *args, **kwargs):
        # Only the first save (INSERT) is allowed; a row loaded from the database is not "adding".
        if not self._state.adding:
            raise AuditLogImmutable("Audit log rows cannot be updated.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise AuditLogImmutable("Audit log rows cannot be deleted.")
