"""Roles, memberships and the data migration that turns User.role into memberships."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import ProtectedError

from apps.tenancy.models import Membership, Role
from apps.tenancy.services import DEFAULT_ROLES, create_school, seed_default_roles


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


def hold(user, school, code):
    """Give `user` the default role `code` in `school`."""
    return Membership.objects.create(
        user=user, school=school, role=Role.objects.get(school=school, code=code)
    )


# -------------------------------------------------------------------------------- roles


def test_create_school_seeds_the_four_default_roles(school):
    roles = {r.code: r for r in Role.objects.filter(school=school)}
    assert set(roles) == {"manager", "teacher", "guardian", "student"}
    assert all(r.is_default for r in roles.values())
    assert (roles["manager"].portal, roles["manager"].reach) == ("staff", "school")
    assert (roles["teacher"].portal, roles["teacher"].reach) == ("staff", "own_sections")
    assert (roles["guardian"].portal, roles["guardian"].reach) == ("guardian", "own_children")
    assert (roles["student"].portal, roles["student"].reach) == ("student", "self")
    assert roles["manager"].name == {"en": "Manager"}


def test_seed_default_roles_is_idempotent(school):
    seed_default_roles(school)
    seed_default_roles(school)
    assert Role.objects.filter(school=school).count() == len(DEFAULT_ROLES)


def test_every_school_has_its_own_roles(school, school_b):
    assert (
        Role.objects.filter(school=school).count() == Role.objects.filter(school=school_b).count()
    )
    assert not set(Role.objects.filter(school=school)) & set(Role.objects.filter(school=school_b))


@pytest.mark.parametrize(
    ("portal", "reach"),
    [
        ("guardian", "school"), ("guardian", "self"), ("student", "school"),
        ("student", "own_children"), ("staff", "self"), ("staff", "own_children"),
    ],
)  # fmt: skip
def test_portal_and_reach_must_agree(school, portal, reach):
    with pytest.raises(IntegrityError), transaction.atomic():
        Role.objects.create(school=school, code="odd", name={}, portal=portal, reach=reach)


@pytest.mark.parametrize("reach", ["school", "stage", "grade", "class", "own_sections"])
def test_staff_may_use_every_staff_reach(school, reach):
    Role.objects.create(school=school, code=f"r-{reach}", name={}, portal="staff", reach=reach)


def test_role_code_is_unique_per_school_only(school, school_b):
    with pytest.raises(IntegrityError), transaction.atomic():
        Role.objects.create(school=school, code="teacher", name={}, portal="staff", reach="school")
    assert Role.objects.filter(code="teacher").count() == 2  # one per school


def test_default_role_cannot_be_deleted(school):
    role = Role.objects.get(school=school, code="teacher")
    with pytest.raises(ProtectedError):
        role.delete()
    with pytest.raises(ProtectedError):
        Role.objects.filter(school=school).delete()  # the bulk path is guarded too
    assert Role.objects.filter(school=school, code="teacher").exists()


def test_custom_role_can_be_deleted_until_someone_holds_it(school, make_user):
    role = Role.objects.create(school=school, code="aide", name={}, portal="staff", reach="class")
    user = make_user("teacher", username="aide1")
    Membership.objects.create(user=user, school=school, role=role)
    with pytest.raises(ProtectedError):  # PROTECT on Membership.role
        role.delete()
    Membership.objects.all().delete()
    role.delete()
    assert not Role.objects.filter(pk=role.pk).exists()


# ---------------------------------------------------------------------------- memberships


def test_membership_is_unique_per_user_school_role(make_user, school):
    user = make_user("teacher")
    hold(user, school, "teacher")
    role = Role.objects.get(school=school, code="teacher")
    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.create(user=user, school=school, role=role)
    # The same user may hold a second, different role in the same school.
    hold(user, school, "guardian")


def test_membership_role_must_belong_to_the_same_school(make_user, school, school_b):
    user = make_user("teacher")
    foreign_role = Role.objects.get(school=school_b, code="teacher")
    with pytest.raises(ValidationError) as exc:
        Membership(user=user, school=school, role=foreign_role).full_clean()
    assert "role" in exc.value.message_dict


def test_membership_defaults(make_user, school):
    membership = hold(make_user("student"), school, "student")
    assert membership.is_active and membership.left_on is None
    assert membership.joined_on == date.today()


# ------------------------------------------------------------------------ the migration

BEFORE = [("tenancy", "0003_role_and_membership"), ("accounts", "0003_user_is_platform_admin")]
AFTER = [("tenancy", "0004_backfill_memberships")]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return MigrationExecutor(connection).loader.project_state(targets).apps


@pytest.fixture
def before_backfill():
    """Roll the test database back to "users have a role, memberships do not exist yet"."""
    yield _migrate(BEFORE)
    _migrate(MigrationExecutor(connection).loader.graph.leaf_nodes())


@pytest.mark.django_db(transaction=True)
def test_backfill_gives_every_user_the_membership_of_their_old_role(before_backfill):
    User_ = before_backfill.get_model("accounts", "User")
    names = {"admin": "manager", "teacher": "teacher", "parent": "guardian", "student": "student"}
    for role in (*names, "admin"):
        User_.objects.create(username=f"{role}_{User_.objects.count()}", role=role)
    root = User_.objects.create(username="root", role="admin", is_superuser=True, is_staff=True)

    new = _migrate(AFTER)
    school = new.get_model("tenancy", "School").objects.get(slug="demo-a")
    assert school.name == {"en": "Demo School A"}
    assert new.get_model("tenancy", "SchoolSettings").objects.filter(school=school).exists()
    roles = new.get_model("tenancy", "Role").objects.filter(school=school)
    assert {r.code for r in roles} == {"manager", "teacher", "guardian", "student"}
    assert all(r.is_default for r in roles)

    memberships = new.get_model("tenancy", "Membership").objects.select_related("user", "role")
    assert memberships.count() == new.get_model("accounts", "User").objects.count() == 6
    for m in memberships:
        old_role = m.user.username.split("_")[0] if m.user.username != "root" else "admin"
        assert m.school_id == school.pk and m.is_active
        assert m.role.code == names[old_role], m.user.username
    assert memberships.get(user_id=root.pk).role.code == "manager"  # superusers too


@pytest.mark.django_db(transaction=True)
def test_backfill_seeds_roles_for_every_existing_school(before_backfill):
    School_ = before_backfill.get_model("tenancy", "School")
    School_.objects.create(slug="other", name={"en": "Other"})
    before_backfill.get_model("accounts", "User").objects.create(username="u", role="student")
    new = _migrate(AFTER)
    other = new.get_model("tenancy", "School").objects.get(slug="other")
    assert new.get_model("tenancy", "Role").objects.filter(school=other).count() == 4
    assert not new.get_model("tenancy", "Membership").objects.filter(school=other).exists()


@pytest.mark.django_db(transaction=True)
def test_backfill_does_nothing_on_an_empty_database(before_backfill):
    new = _migrate(AFTER)
    assert not new.get_model("tenancy", "School").objects.exists()
    assert not new.get_model("tenancy", "Role").objects.exists()


@pytest.mark.django_db(transaction=True)
def test_migration_reverses_back_to_the_role_column(before_backfill):
    User_ = before_backfill.get_model("accounts", "User")
    User_.objects.create(username="t", role="teacher")
    User_.objects.create(username="p", role="parent")
    _migrate(AFTER)
    old = _migrate(BEFORE)  # reverse: the data step copies the roles back
    roles = dict(old.get_model("accounts", "User").objects.values_list("username", "role"))
    assert roles == {"t": "teacher", "p": "parent"}
