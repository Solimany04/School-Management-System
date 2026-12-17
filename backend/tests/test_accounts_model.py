from apps.accounts.models import User


def test_create_user_needs_no_role(db):
    user = User.objects.create_user("nobody", password="x")
    assert not user.is_platform_admin and not user.memberships.exists()


def test_create_superuser_is_staff_not_platform_admin(db):
    user = User.objects.create_superuser("root", "root@example.com", "x")
    assert (user.is_staff, user.is_superuser, user.is_platform_admin) == (True, True, False)


def test_updated_at_changes_on_save(make_user):
    user = make_user("teacher")
    first = user.updated_at
    user.first_name = "Ada"
    user.save()
    user.refresh_from_db()
    assert user.updated_at > first
