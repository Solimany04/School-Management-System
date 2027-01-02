from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models
from django.db.models import Q


class RoleKind(models.TextChoices):
    """The four "kinds" of school user the API and the frontend know about.

    A user no longer HAS a role: they have memberships (`apps.tenancy.Membership`), each with
    a school and a tenancy `Role`. This enum is only the bridge between that data and the
    endpoint permission matrix (`read_roles` / `write_roles`), which keeps using these four
    values until per-permission codes arrive in v1.2.
    """

    # TextChoices = an enum stored as a string: (DB value, human label).
    ADMIN = "admin", "Admin"
    TEACHER = "teacher", "Teacher"
    STUDENT = "student", "Student"
    PARENT = "parent", "Parent"


class AccountManager(UserManager):
    """The manager behind `User.objects`.

    It adds nothing now that the role is gone. It stays (instead of using plain UserManager)
    because migration 0001 refers to it by name.
    """


class User(AbstractUser):
    # AbstractUser already gives username, password, names, email, is_active/is_staff,
    # date_joined and last_login. We only add what is specific to this project.
    # A platform admin runs the whole service (all schools). It is a flag on the person, not
    # a membership, because it belongs to no school.
    is_platform_admin = models.BooleanField(default=False)
    # The public demo platform login: may look at the platform pages, may change nothing, and
    # does not see IP addresses.
    is_demo_readonly = models.BooleanField(default=False)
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
        return self.username
