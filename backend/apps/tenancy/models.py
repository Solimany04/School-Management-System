"""Multi-school tenancy (ADR-013): one shared database, a `school` column on school-owned rows.

This app sits right above `apps.core` (it imports only core), so every domain app can import
`TenantModel` from here without an import cycle.
"""

from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models
from django.db.models import ProtectedError, Q
from django.utils import timezone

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


class RoleQuerySet(models.QuerySet):
    def delete(self):
        # QuerySet.delete() never calls Role.delete(), so guard the bulk path too.
        if self.filter(is_default=True).exists():
            raise ProtectedError("Default roles cannot be deleted.", set(self))
        return super().delete()


class Role(TenantModel):
    """What a person IS in one school (manager, teacher, ...). Each school owns its roles.

    Two columns decide what the person gets: `portal` is which app they see, and `reach` is
    which rows they may read. (Per-permission codes arrive in v1.2.)
    """

    class Portal(models.TextChoices):
        STAFF = "staff", "Staff"
        GUARDIAN = "guardian", "Guardian"
        STUDENT = "student", "Student"

    class Reach(models.TextChoices):
        SCHOOL = "school", "Whole school"
        STAGE = "stage", "Stage"
        GRADE = "grade", "Grade"
        CLASS = "class", "Class"
        OWN_SECTIONS = "own_sections", "Own sections"
        OWN_CHILDREN = "own_children", "Own children"
        SELF = "self", "Self"

    # "manager" | "teacher" | "guardian" | "student" for the seeded defaults.
    code = models.SlugField(max_length=50)
    # One value per language, e.g. {"en": "Manager"}.
    name = models.JSONField(default=dict)
    portal = models.CharField(max_length=10, choices=Portal)
    # Only school, own_sections, own_children and self are implemented in v1.1. stage, grade
    # and class exist as choices so roles can be created now, but `for_user` returns no rows
    # for them until v1.2 adds MembershipScope (WHICH stage/grade/class a person covers).
    reach = models.CharField(max_length=15, choices=Reach)
    is_default = models.BooleanField(default=False)  # seeded roles cannot be deleted

    objects = RoleQuerySet.as_manager()

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="role_unique_code_per_school"),
            # The portal fixes what reach makes sense: a guardian only ever sees their own
            # children, a student only themselves, and staff never use those two.
            models.CheckConstraint(
                condition=(
                    Q(portal="guardian", reach="own_children")
                    | Q(portal="student", reach="self")
                    | (Q(portal="staff") & ~Q(reach__in=["own_children", "self"]))
                ),
                name="role_portal_matches_reach",
            ),
        ]

    @property
    def display_name(self) -> str:
        name = self.name or {}
        if isinstance(name, dict):
            return name.get("en") or next(iter(name.values()), self.code)
        return str(name)

    def delete(self, *args, **kwargs):
        if self.is_default:
            raise ProtectedError("Default roles cannot be deleted.", {self})
        return super().delete(*args, **kwargs)

    def __str__(self):
        return f"{self.display_name} ({self.school_id})"


class Membership(TenantModel):
    """A person's identity in one school: this user, in this school, with this role.

    Authentication says who you ARE (the User); a membership says what you ARE THERE. One
    user can have many (a teacher in two schools, or a teacher who is also a guardian).
    Ending a membership (is_active=False, left_on=...) removes the person from that school
    only; the User and their other schools are untouched.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    # PROTECT: a role that people still hold cannot be deleted.
    role = models.ForeignKey(Role, on_delete=models.PROTECT, related_name="memberships")
    is_active = models.BooleanField(default=True)
    joined_on = models.DateField(default=timezone.localdate)
    left_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["id"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "school", "role"], name="membership_unique_user_school_role"
            ),
        ]

    # TenantModel.clean() already checks role.school == school (Role is a TenantModel).

    def end(self) -> None:
        """Leave the school today."""
        self.is_active = False
        self.left_on = timezone.localdate()
        self.save(update_fields=["is_active", "left_on", "updated_at"])

    def __str__(self):
        return f"{self.user_id} in {self.school_id} as {self.role_id}"
