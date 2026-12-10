from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from apps.accounts.models import Role
from apps.core.models import Sex, TimeStampedModel
from apps.core.querysets import ScopedQuerySet


class TeacherQuerySet(ScopedQuerySet):
    def for_user(self, user):
        if user.role in (Role.ADMIN, Role.TEACHER):
            return self
        return self.none()  # students/parents: widened in the people PR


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

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


class Teacher(Profile, PersonDetails):
    ROLE = Role.TEACHER
    subjects = models.ManyToManyField("academics.Subject", blank=True, related_name="teachers")

    objects = TeacherQuerySet.as_manager()

    class Meta:
        ordering = ["user__last_name", "user__first_name"]


class Student(Profile, PersonDetails):
    ROLE = Role.STUDENT
    # PROTECT: you cannot delete a parent/class that still has students.
    parent = models.ForeignKey("Parent", on_delete=models.PROTECT, related_name="students")
    school_class = models.ForeignKey(
        "academics.SchoolClass", on_delete=models.PROTECT, related_name="students"
    )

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
            taken = self.school_class.students.exclude(pk=self.pk).count()
            if taken >= self.school_class.capacity:
                raise ValidationError({"school_class": "This class is full."})
