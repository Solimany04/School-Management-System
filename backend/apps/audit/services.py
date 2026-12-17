"""Writing to the audit log. Every caller uses `record()`; nothing else creates rows.

    record(request, "create", target=obj, after=snapshot(obj))

Given a request (or a `RequestContext`) it works out the actor, their active membership, the
school, the IP and the request id by itself, so a call site only says WHAT happened.
"""

import ipaddress
import json
from dataclasses import dataclass

from django.conf import settings
from django.core.serializers.json import DjangoJSONEncoder
from django.db import models

from apps.tenancy.context import RequestContext, get_context

from .models import AuditLog

# Any key containing one of these words is dropped from every snapshot, whatever its value.
SENSITIVE_WORDS = ("password", "token", "secret")
# Bookkeeping timestamps change on every save, so they would hide "nothing really changed".
SKIPPED_FIELDS = {"created_at", "updated_at"}
# A person's profile row (Teacher, Student, Parent) holds no name: it lives on the User. These
# User fields are copied in as "user.<name>" so renaming someone shows in the log.
USER_FIELDS = ("username", "first_name", "last_name", "email")


def _sensitive(name: str) -> bool:
    lowered = name.lower()
    return any(word in lowered for word in SENSITIVE_WORDS)


def _json_safe(value):
    """Round-trip through JSON so dates, decimals and UUIDs become plain strings."""
    return json.loads(json.dumps(value, cls=DjangoJSONEncoder))


def _scrub(value):
    """Remove sensitive keys at any depth (a safety net: snapshots never add them)."""
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items() if not _sensitive(str(k))}
    if isinstance(value, list):
        return [_scrub(v) for v in value]
    return value


def snapshot(instance, school=None) -> dict:
    """The concrete fields of `instance` as a JSON-safe dict.

    Foreign keys appear as ids (`school_class_id`); many-to-many fields as sorted id lists.
    With `school`, a many-to-many list only holds rows of that school, so a person who works
    in two schools never leaks the other school's ids into this school's log.
    """
    opts = instance._meta
    data = {}
    for field in opts.concrete_fields:
        if field.name in SKIPPED_FIELDS or _sensitive(field.name):
            continue
        data[field.attname] = field.value_from_object(instance)
    user_field = next((f for f in opts.concrete_fields if f.name == "user"), None)
    if user_field is not None and instance.user_id:
        for name in USER_FIELDS:
            data[f"user.{name}"] = getattr(instance.user, name)
    if instance.pk is not None:
        for field in opts.many_to_many:
            related = getattr(instance, field.name)
            if school is not None and any(f.name == "school" for f in related.model._meta.fields):
                related = related.filter(school=school)
            # values_list always asks the database (a prefetched .all() could be stale).
            data[field.name] = sorted(related.values_list("pk", flat=True))
    return _json_safe(data)


def diff(before: dict, after: dict) -> tuple[dict, dict]:
    """Only the keys whose value differs, as (before, after). Both empty = nothing changed."""
    changed = [k for k in before.keys() | after.keys() if before.get(k) != after.get(k)]
    return (
        {k: before.get(k) for k in sorted(changed)},
        {k: after.get(k) for k in sorted(changed)},
    )


@dataclass(frozen=True)
class Target:
    """What an action was done to, captured as plain text so it outlives the row itself."""

    type: str
    id: str
    label: str
    school_id: int | None = None


def describe(instance) -> Target:
    """Capture the identity of `instance`. Call it BEFORE deleting (delete clears the pk)."""
    return Target(
        type=instance._meta.label_lower,  # "academics.lesson"
        id=str(instance.pk),
        label=str(instance)[:255],
        school_id=getattr(instance, "school_id", None),
    )


def client_ip(request) -> str | None:
    """The caller's IP, or None when it is missing or not a valid address."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    # First entry = the original client; the rest are proxies it passed through.
    raw = forwarded.split(",")[0].strip() if settings.TRUST_X_FORWARDED_FOR else ""
    raw = raw or request.META.get("REMOTE_ADDR", "")
    try:
        return str(ipaddress.ip_address(raw))
    except ValueError:
        return None


def record(
    source,
    action: str,
    target=None,
    before=None,
    after=None,
    school=None,
    actor=None,
    actor_label: str = "",
    membership=None,
) -> AuditLog:
    """Write one audit row.

    `source` is the request, a `RequestContext`, or None (a script or a test). Anything given
    explicitly (`school`, `actor`, `membership`) wins over what the request says. `target` is a
    model instance or a `Target`. The school defaults to the target's school, then the
    membership's school (the caller's active one unless given).
    """
    ctx = None
    request = None
    if isinstance(source, RequestContext):
        ctx = source
    elif source is not None:
        request = source
        ctx = get_context(request)
    if isinstance(target, models.Model):
        target = describe(target)

    if actor is None and ctx is not None and ctx.user and ctx.user.is_authenticated:
        actor = ctx.user
    if membership is None and ctx is not None:
        membership = ctx.membership
    school_id = getattr(school, "pk", school)
    if school_id is None and target is not None:
        school_id = target.school_id
    if school_id is None and membership is not None:
        school_id = membership.school_id
    if school_id is None and ctx is not None and ctx.school is not None:
        school_id = ctx.school.pk

    return AuditLog.objects.create(
        school_id=school_id,
        actor_user=actor,
        actor_label=(actor.get_username() if actor is not None else actor_label)[:150],
        acting_as_membership=membership,
        action=action,
        target_type=target.type if target else "",
        target_id=target.id if target else "",
        target_label=target.label if target else "",
        before=_json_safe(_scrub(before)) if before is not None else None,
        after=_json_safe(_scrub(after)) if after is not None else None,
        ip=client_ip(request) if request is not None else None,
        request_id=getattr(request, "request_id", "") if request is not None else "",
    )
