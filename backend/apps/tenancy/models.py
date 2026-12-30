"""Multi-school tenancy (ADR-013): one shared database, a `school` column on school-owned rows.

This app sits right above `apps.core` (it imports only core), so every domain app can import
`TenantModel` from here without an import cycle.
"""

from datetime import time

from django.conf import settings
from django.core.exceptions import NON_FIELD_ERRORS, ValidationError
from django.db import models
from django.db.models import F, ProtectedError, Q
from django.utils import timezone

from apps.accounts.models import RoleKind
from apps.core.models import TimeStampedModel, Weekday
from apps.core.querysets import ScopedQuerySet


def validate_slug_has_letter(value):
    """An all-digit slug could not be told apart from a school id in `?school=` filters."""
    if not any(ch.isalpha() for ch in value):
        raise ValidationError("A slug needs at least one letter.")


class School(TimeStampedModel):
    class Status(models.TextChoices):
        ONBOARDING = "onboarding", "Onboarding"
        ACTIVE = "active", "Active"
        SUSPENDED = "suspended", "Suspended"

    slug = models.SlugField(
        unique=True, validators=[validate_slug_has_letter]
    )  # URL-safe id, e.g. "demo-a"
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


# Every classmate field a school could ever allow. Private data (address, birthday, blood type,
# phone, parent) is deliberately not in this list, so no setting can expose it.
CLASSMATE_ALLOWED_FIELDS = ("name", "surname", "img", "email")

DEFAULT_CLASSMATE_FIELDS = ("name", "surname", "img")


def default_classmate_fields():
    return list(DEFAULT_CLASSMATE_FIELDS)


def validate_classmate_fields(value):
    """A JSONField accepts any JSON, so check the shape ourselves."""
    if not isinstance(value, list) or any(f not in CLASSMATE_ALLOWED_FIELDS for f in value):
        allowed = ", ".join(CLASSMATE_ALLOWED_FIELDS)
        raise ValidationError(f"Must be a list using only: {allowed}.")


# Only the default: every school chooses its own working days (international schools differ).
DEFAULT_WORKING_DAYS = ("SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY")

# Demo defaults, not a rule: each school sets its own hours.
DEFAULT_DAY_STARTS_AT = time(7, 30)
DEFAULT_DAY_ENDS_AT = time(15, 0)


def default_working_days():
    return list(DEFAULT_WORKING_DAYS)


def validate_working_days(value):
    """A non-empty list of different Weekday values."""
    if (
        not isinstance(value, list)
        or not value
        or any(day not in Weekday.values for day in value)
        or len(set(value)) != len(value)
    ):
        allowed = ", ".join(Weekday.values)
        raise ValidationError(f"Must be a non-empty list without repeats, using only: {allowed}.")


class SchoolSettings(TimeStampedModel):
    """Per-school options. One row per school (`school` is also the primary key)."""

    school = models.OneToOneField(
        School, primary_key=True, on_delete=models.CASCADE, related_name="settings"
    )
    enabled_languages = models.JSONField(default=default_languages)
    default_language = models.CharField(max_length=8, default="en")
    contract_branding = models.JSONField(default=dict, blank=True)  # set by the contract
    current_branding = models.JSONField(default=dict, blank=True)  # what the school shows now
    # What a student sees about classmates. Field validators run in full_clean() (so also in
    # the Django admin). blank=True allows [], meaning "show only the id".
    classmate_fields = models.JSONField(
        default=default_classmate_fields, blank=True, validators=[validate_classmate_fields]
    )

    working_days = models.JSONField(
        default=default_working_days, validators=[validate_working_days]
    )
    day_starts_at = models.TimeField(default=DEFAULT_DAY_STARTS_AT)
    day_ends_at = models.TimeField(default=DEFAULT_DAY_ENDS_AT)

    class Meta:
        verbose_name_plural = "school settings"
        constraints = [
            models.CheckConstraint(
                condition=Q(day_ends_at__gt=F("day_starts_at")),
                name="school_day_ends_after_start",
            ),
        ]

    def clean(self):
        super().clean()
        # Store the days in week order. An invalid value is left for the validator to report.
        days = self.working_days
        if isinstance(days, list) and all(day in Weekday.values for day in days):
            self.working_days = sorted(days, key=Weekday.values.index)
        # Checked here so the error lands on one field; the constraint guards the database.
        starts, ends = self.day_starts_at, self.day_ends_at
        if starts and ends and ends <= starts:
            raise ValidationError({"day_ends_at": "The school day must end after it starts."})

    @classmethod
    def for_school(cls, school_id):
        """The school's settings; an unsaved object with the defaults if it has no row."""
        return cls.objects.filter(school_id=school_id).first() or cls(school_id=school_id)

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


class PermissionRequestQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        # Only a manager files and reads requests, and only their own school's.
        if ctx.kind != RoleKind.ADMIN:
            return self.none()
        return self.in_school(ctx)


class PermissionRequest(TenantModel):
    """A manager asks the platform admin to do something they may not do themselves.

    Life cycle: pending -> approved -> done, or pending -> rejected. The platform admin never
    changes data inside a school on their own: they carry out an APPROVED request, and every
    step is audit-logged. What can be asked for is the registry in `apps.tenancy.actions`
    (`action_type` is a plain text column so adding a type needs no migration).
    """

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        DONE = "done", "Done"

    # PROTECT: the history of who asked must outlive any attempt to delete a membership.
    requested_by = models.ForeignKey(
        Membership, on_delete=models.PROTECT, related_name="permission_requests"
    )
    action_type = models.CharField(max_length=50)
    target = models.JSONField(default=dict)  # what to act on, e.g. {"userId": 12}
    reason = models.TextField()
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)

    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.TextField(blank=True)  # required when rejecting

    executed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    executed_at = models.DateTimeField(null=True, blank=True)
    # What the action reports back, e.g. {"userId": 12}. NEVER a password or any secret: the
    # one-time secret is returned in the execute response and stored nowhere.
    result = models.JSONField(null=True, blank=True)

    objects = PermissionRequestQuerySet.as_manager()

    class Meta:
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["status", "created_at"], name="permreq_status_created_idx")]
        constraints = [
            models.CheckConstraint(condition=~Q(reason=""), name="permreq_reason_not_blank"),
            # Pending means nobody has decided yet; every other state has a decision.
            models.CheckConstraint(
                condition=(
                    Q(status="pending", decided_at__isnull=True, decided_by__isnull=True)
                    | (~Q(status="pending") & Q(decided_at__isnull=False, decided_by__isnull=False))
                ),
                name="permreq_decision_matches_status",
            ),
            # Rejecting needs a written reason.
            models.CheckConstraint(
                condition=~Q(status="rejected") | ~Q(decision_note=""),
                name="permreq_rejection_has_note",
            ),
            # Only a finished request has an execution record.
            models.CheckConstraint(
                condition=(
                    Q(status="done", executed_at__isnull=False, executed_by__isnull=False)
                    | (~Q(status="done") & Q(executed_at__isnull=True, executed_by__isnull=True))
                ),
                name="permreq_execution_matches_status",
            ),
        ]

    def __str__(self):
        return f"{self.action_type} #{self.pk} ({self.status})"
