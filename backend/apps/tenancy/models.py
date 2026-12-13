"""Multi-school tenancy (ADR-013): one shared database, a `school` column on school-owned rows.

This app sits right above `apps.core` (it imports only core), so every domain app can import
`TenantModel` from here without an import cycle.
"""

from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models

from apps.core.models import TimeStampedModel


class School(TimeStampedModel):
    class Status(models.TextChoices):
        ONBOARDING = "onboarding", "Onboarding"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    slug = models.SlugField(unique=True)  # URL-safe id, e.g. "demo-a"
    # One value per language, e.g. {"en": "Demo School A", "ar": "..."}.
    name = models.JSONField(default=dict)
    status = models.CharField(max_length=10, choices=Status, default=Status.ACTIVE)
    timezone = models.CharField(max_length=64, default="Africa/Cairo")
    contract_start = models.DateField(null=True, blank=True)
    contract_end = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["id"]

    @property
    def display_name(self) -> str:
        name = self.name or {}
        if isinstance(name, dict):
            return name.get("en") or next(iter(name.values()), self.slug)
        return str(name)

    def __str__(self):
        return self.display_name


def default_languages():
    # JSONField defaults must be callables, otherwise every row would share one mutable list.
    return ["en"]


class SchoolSettings(TimeStampedModel):
    """Per-school options. One row per school (`school` is also the primary key)."""

    school = models.OneToOneField(
        School, primary_key=True, on_delete=models.CASCADE, related_name="settings"
    )
    enabled_languages = models.JSONField(default=default_languages)
    default_language = models.CharField(max_length=8, default="en")
    contract_branding = models.JSONField(default=dict, blank=True)  # set by the contract
    current_branding = models.JSONField(default=dict, blank=True)  # what the school shows now

    class Meta:
        verbose_name_plural = "school settings"

    def __str__(self):
        return f"Settings of {self.school}"


def check_same_school(instance) -> None:
    """Raise a ValidationError for every foreign key that points into ANOTHER school.

    A database foreign key only proves the target row exists, not that it belongs to the same
    school, so a Lesson could point at another school's class. This looks at every concrete
    ForeignKey / OneToOneField whose target is also a TenantModel and compares `school_id`.
    It is a function (not only a method) so a model that cannot inherit TenantModel can reuse it.
    """
    if instance.school_id is None:
        return  # the missing school is reported as a required-field error
    errors = {}
    for field in instance._meta.concrete_fields:
        # OneToOneField is a subclass of ForeignKey, so this covers both.
        if not isinstance(field, models.ForeignKey) or field.name == "school":
            continue
        if not issubclass(field.related_model, TenantModel):
            continue  # global tables (users, teachers, parents) have no school
        if getattr(instance, field.attname) is None:
            continue
        related = getattr(instance, field.name)
        if related.school_id != instance.school_id:
            errors[field.name] = "Must belong to the same school."
    if errors:
        raise ValidationError(errors)


class TenantModel(TimeStampedModel):
    """Base class for every row that belongs to exactly one school."""

    # PROTECT: deleting a school must never silently delete its data.
    # related_name="+" means no reverse accessor (school.grade_set) is created on School.
    school = models.ForeignKey("tenancy.School", on_delete=models.PROTECT, related_name="+")

    class Meta:
        abstract = True

    def clean(self):
        # Subclasses call super().clean() first, so this check runs for every model.
        super().clean()
        check_same_school(self)

    def validate_constraints(self, exclude=None):
        # full_clean() runs this to check Meta.constraints in Python before the database does.
        # "Unique per school" rules (school + one field) would otherwise come back as a
        # form-level error; report them on that one field, as the old `unique=True` did, so
        # API clients keep seeing e.g. {"name": ["Subject with this Name already exists."]}.
        try:
            super().validate_constraints(exclude=exclude)
        except ValidationError as e:
            errors = {}
            for field, messages in e.error_dict.items():
                for error in messages:
                    check = (error.params or {}).get("unique_check")
                    if (
                        field == NON_FIELD_ERRORS
                        and check
                        and "school" in check
                        and len(check) == 2
                    ):
                        (field_name,) = (name for name in check if name != "school")
                        error = self.unique_error_message(type(self), (field_name,))
                        errors.setdefault(field_name, []).extend(error.error_list)
                    else:
                        errors.setdefault(field, []).append(error)
            raise ValidationError(errors) from e
