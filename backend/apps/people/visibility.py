"""What one student may see about their classmates.

Today this is one fixed choice (owner, 2026-12-10): name and photo only. With
multi-tenancy (ADR-013) each school will pick its own set from the admin dashboard,
so this becomes a per-school setting read here; callers do not change.
"""

# Every field a school could ever allow. Private data (address, birthday, blood type,
# phone, parent) is deliberately not in this list, so no setting can expose it.
CLASSMATE_ALLOWED_FIELDS = ("name", "surname", "img", "email")

DEFAULT_CLASSMATE_FIELDS = ("name", "surname", "img")


def classmate_fields(ctx) -> tuple[str, ...]:
    """Fields the caller (a RequestContext) may see on a classmate.

    Later: read `ctx.school`'s settings."""
    return DEFAULT_CLASSMATE_FIELDS
