from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from apps.accounts.models import Role
from apps.core.models import Sex, TimeStampedModel
from apps.core.querysets import ScopedQuerySet
from apps.tenancy.models import TenantModel


class ProfileQuerySet(ScopedQuerySet):
    def active(self):
        # "Deleting" a person deactivates their User (ADR-011); they vanish from the API.
        return self.filter(user__is_active=True)


class TeacherQuerySet(ProfileQuerySet):
    def for_user(self, user):
        if user.role in (Role.ADMIN, Role.TEACHER):
            return self.active()  # colleagues can see each other
        return self.none()


def _taught_by(user, prefix=""):
    """Q for rows in a class this teacher teaches a lesson in or supervises."""
    return Q(**{f"{prefix}school_class__lessons__teacher": user.pk}) | Q(
        **{f"{prefix}school_class__supervisor": user.pk}
    )


class StudentQuerySet(ProfileQuerySet):
    def for_user(self, user):
        qs = self.active()
        if user.role == Role.ADMIN:
            return qs
        if user.role == Role.TEACHER:
            # distinct(): a class with 3 of the teacher's lessons would list a student 3 times.
            return qs.filter(_taught_by(user)).distinct()
        if user.role == Role.STUDENT:
            return qs.filter(pk=user.pk)
        if user.role == Role.PARENT:
            return qs.filter(parent=user.pk)
        return self.none()


class ParentQuerySet(ProfileQuerySet):
    def for_user(self, user):
        qs = self.active()
        if user.role == Role.ADMIN:
            return qs
        if user.role == Role.TEACHER:
            return qs.filter(_taught_by(user, prefix="students__")).distinct()
        if user.role == Role.PARENT:
            return qs.filter(pk=user.pk)
        return self.none()


class Profile(TimeStampedModel):
    """Shared base for people. Name, surname and email live on User, not here.

    `user` is the primary key, so profile.pk == user.pk (one row, one identity).
    """

    ROLE = None  # each subclass sets the role its User must have

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, primary_key=True, on_delete=models.CASCADE, related_name="+"
    )
    address = models.CharField(max_length=255)

    class Meta:
        abstract = True

    def clean(self):
        # clean() holds rules a DB constraint can't express; full_clean() calls it.
        super().clean()
        if self.user_id and self.user.role != self.ROLE:
            raise ValidationError({"user": f"User must have the role '{self.ROLE}'."})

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
    ROLE = Role.PARENT
    phone = models.CharField(max_length=20, unique=True)

    objects = ParentQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


class Teacher(Profile, PersonDetails):
    ROLE = Role.TEACHER
    subjects = models.ManyToManyField("academics.Subject", blank=True, related_name="teachers")

    objects = TeacherQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


# TenantModel goes first so its school column and cross-school clean() are part of Student.
# Both bases inherit the same abstract TimeStampedModel, which Python's MRO handles cleanly,
# and every clean() calls super().clean(), so the whole chain runs.
class Student(TenantModel, Profile, PersonDetails):
    ROLE = Role.STUDENT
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
            # Deactivated students do not hold a seat.
            taken = self.school_class.students.active().exclude(pk=self.pk).count()
            if taken >= self.school_class.capacity:
                raise ValidationError({"school_class": "This class is full."})
