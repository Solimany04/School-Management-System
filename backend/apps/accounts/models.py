from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q


class Role(models.TextChoices):
    # TextChoices = an enum stored as a string: (DB value, human label).
    ADMIN = "admin", "Admin"
    TEACHER = "teacher", "Teacher"
    STUDENT = "student", "Student"
    PARENT = "parent", "Parent"


class AccountManager(UserManager):
    """A manager is the object behind `User.objects`; this one makes `role` explicit."""

    def create_user(self, username, email=None, password=None, **extra_fields):
        # No silent default role: forgetting it is a bug, not "student".
        if not extra_fields.get("role"):
            raise ValueError("A user must have a role.")
        return super().create_user(username, email, password, **extra_fields)

    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # `manage.py createsuperuser` has no role prompt, so a superuser is always an admin.
        extra_fields["role"] = Role.ADMIN
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    # AbstractUser already gives username, password, names, email, is_active/is_staff,
    # date_joined and last_login. We only add what is specific to this project.
    role = models.CharField(max_length=10, choices=Role, db_index=True)  # no default on purpose
    is_platform_admin = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)  # set on every save(); costs one column

    objects = AccountManager()

    class Meta(AbstractUser.Meta):
        constraints = [
            # Conditional unique: emails are optional (''), but a given email can be used once.
            models.UniqueConstraint(
                fields=["email"], condition=~Q(email=""), name="user_email_unique_if_set"
            ),
        ]

    def __str__(self):
        return f"{self.username} ({self.role})"
