import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.test import APIRequestFactory

from apps.accounts.models import Role
from apps.accounts.permissions import HasRole, IsAdmin, IsParent, IsStudent, IsTeacher

SINGLE = {
    Role.ADMIN: IsAdmin,
    Role.TEACHER: IsTeacher,
    Role.STUDENT: IsStudent,
    Role.PARENT: IsParent,
}


def check(permission_class, user):
    request = APIRequestFactory().get("/")
    request.user = user
    return permission_class().has_permission(request, view=None)


@pytest.mark.parametrize("allowed_role", list(Role))
@pytest.mark.parametrize("user_role", list(Role))
def test_single_role_permissions(users, allowed_role, user_role):
    assert check(SINGLE[allowed_role], users[user_role.value]) is (allowed_role == user_role)


@pytest.mark.parametrize("permission_class", SINGLE.values())
def test_anonymous_denied(permission_class):
    assert check(permission_class, AnonymousUser()) is False


def test_has_role_accepts_several_roles(users):
    staff = HasRole(Role.ADMIN, Role.TEACHER)
    assert check(staff, users["admin"]) and check(staff, users["teacher"])
    assert not check(staff, users["student"]) and not check(staff, users["parent"])
