"""What one student may see about their classmates.

Each school picks its own set (`SchoolSettings.classmate_fields`); a manager changes it with
PATCH /api/school/settings/. The list of fields a school can choose from is fixed in
`apps.tenancy.models` (people may import tenancy, never the other way round).
"""

from apps.tenancy.models import CLASSMATE_ALLOWED_FIELDS, DEFAULT_CLASSMATE_FIELDS

__all__ = ["CLASSMATE_ALLOWED_FIELDS", "DEFAULT_CLASSMATE_FIELDS", "classmate_fields"]


def classmate_fields(ctx) -> tuple[str, ...]:
    """Fields the caller (a RequestContext) may see on a classmate, from their school's
    settings. The default applies when there is no school or no settings row."""
    # A missing one-to-one row raises an AttributeError subclass, so getattr gives None.
    settings = getattr(ctx.school, "settings", None)
    if settings is None:
        return DEFAULT_CLASSMATE_FIELDS
    return tuple(settings.classmate_fields)
