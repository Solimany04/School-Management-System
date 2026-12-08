import pytest

from apps.accounts.models import Role, User


def test_create_user_requires_role(db):
    with pytest.raises(ValueError):
        User.objects.create_user("nobody", password="x")


def test_create_superuser_is_admin_staff(db):
    user = User.objects.create_superuser("root", "root@example.com", "x")
    assert (user.role, user.is_staff, user.is_superuser) == (Role.ADMIN, True, True)


def test_updated_at_changes_on_save(make_user):
    user = make_user("teacher")
    first = user.updated_at
    user.first_name = "Ada"
    user.save()
    user.refresh_from_db()
    assert user.updated_at > first
