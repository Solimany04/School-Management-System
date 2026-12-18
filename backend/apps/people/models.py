from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.accounts.models import RoleKind
from apps.core.models import Sex, TimeStampedModel
from apps.core.querysets import ScopedQuerySet
from apps.tenancy.models import TenantModel


class ProfileQuerySet(ScopedQuerySet):
    def active_in(self, school):
        """People who currently belong to `school`: an active membership with this kind of role.

        "Deleting" a person ends their membership in that school (ADR-011), so they vanish
        from that school's API while their results, attendance and history stay. Several
        conditions inside ONE filter() call must match the SAME membership row, which is what
        we want (right school AND still active AND the right role).
        """
        if school is None:
            return self.none()
        return self.filter(
            user__is_active=True,
            user__memberships__school=school,
            user__memberships__is_active=True,
            user__memberships__role__code=self.model.ROLE_CODE,
        )

    def of_school(self, school):
        return self.active_in(school)


class TeacherQuerySet(ProfileQuerySet):
    def for_user(self, ctx):
        if ctx.kind in (RoleKind.ADMIN, RoleKind.TEACHER):
            return self.active_in(ctx.school)  # colleagues can see each other
        return self.none()


def _taught_by(user, prefix=""):
    """Q for rows in a class this teacher teaches a lesson in or supervises."""
    return Q(**{f"{prefix}school_class__lessons__teacher": user.pk}) | Q(
        **{f"{prefix}school_class__supervisor": user.pk}
    )


class StudentQuerySet(ProfileQuerySet):
    def of_school(self, school):
        # Students also carry a school column; check both it and the membership.
        return super().of_school(school).filter(school=school) if school else self.none()

    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind == RoleKind.ADMIN:
            return qs
        if ctx.kind == RoleKind.TEACHER:
            # distinct(): a class with 3 of the teacher's lessons would list a student 3 times.
            return qs.filter(_taught_by(ctx.user)).distinct()
        if ctx.kind == RoleKind.STUDENT:
            return qs.filter(pk=ctx.user.pk)
        if ctx.kind == RoleKind.PARENT:
            return qs.filter(parent=ctx.user.pk)
        return qs.none()


class ParentQuerySet(ProfileQuerySet):
    def for_user(self, ctx):
        qs = self.active_in(ctx.school)
        if ctx.kind == RoleKind.ADMIN:
            return qs
        if ctx.kind == RoleKind.TEACHER:
            # One filter() call so both conditions use the same `students` join: only
            # children in THIS school (a parent can have children in two schools).
            return qs.filter(
                _taught_by(ctx.user, prefix="students__"), students__school=ctx.school
            ).distinct()
        if ctx.kind == RoleKind.PARENT:
            return qs.filter(pk=ctx.user.pk)
        return qs.none()


class Profile(TimeStampedModel):
    """Shared base for people. Name, surname and email live on User, not here.

    `user` is the primary key, so profile.pk == user.pk (one row, one identity).
    Which role a person has in a school is a Membership, not a field here; `ROLE_CODE` is the
    code of the default role that goes with this kind of profile.
    """

    ROLE_CODE = None  # each subclass sets it ("teacher", "guardian", "student")

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.CASCADE, related_name="+"
    )
    address = models.CharField(max_length=255)

    class Meta:
        abstract = True

    def __str__(self):
        return self.user.get_full_name() or self.user.username


class PersonDetails(models.Model):
    """Fields teachers and students share."""

    # null (not "") for optional unique fields: many NULLs are allowed, many "" are not.
    phone = models.CharField(max_length=20, unique=True, null=True, blank=True)  # noqa: DJ001
    img = models.URLField(blank=True)
    blood_type = models.CharField(max_length=3)
    sex = models.CharField(max_length=6, choices=Sex)
    birthday = models.DateField()

    class Meta:
        abstract = True


class Parent(Profile):
    ROLE_CODE = "guardian"
    phone = models.CharField(max_length=20, unique=True)

    objects = ParentQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


class Teacher(Profile, PersonDetails):
    ROLE_CODE = "teacher"
    subjects = models.ManyToManyField("academics.Subject", blank=True, related_name="teachers")

    objects = TeacherQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


# TenantModel goes first so its school column and cross-school clean() are part of Student.
# Both bases inherit the same abstract TimeStampedModel, which Python's MRO handles cleanly,
# and every clean() calls super().clean(), so the whole chain runs.
class Student(TenantModel, Profile, PersonDetails):
    ROLE_CODE = "student"
    # PROTECT: you cannot delete a parent/class that still has students.
    parent = models.ForeignKey("Parent", on_delete=models.PROTECT, related_name="students")
    school_class = models.ForeignKey(
        "academics.SchoolClass", on_delete=models.PROTECT, related_name="students"
    )

    objects = StudentQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]

    @property
    def grade(self):
        # Derived from the class, so it can never disagree with it.
        return self.school_class.grade

    def clean(self):
        super().clean()
        if self.school_class_id:
            # Count the other students; exclude self so re-saving a member is fine.
            # Students who left the school (membership ended) do not hold a seat.
            taken = (
                self.school_class.students.active_in(self.school_class.school_id)
                .exclude(pk=self.pk)
                .count()
            )
            if taken >= self.school_class.capacity:
                raise ValidationError({"school_class": "This class is full."})
