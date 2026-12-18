"""Roles, memberships, the per-request context, act-as and the JWT membership claims."""

from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.db.models import ProtectedError
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.models import User
from apps.people import services
from apps.tenancy.context import RequestContext, kind_for
from apps.tenancy.models import Membership, Role, School
from apps.tenancy.services import DEFAULT_ROLES, create_school, seed_default_roles
from tests.conftest import PASSWORD, join


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


@pytest.fixture
def admin_of(make_user):
    """`admin_of(school)` creates a manager of that school."""
    return lambda school: make_user("admin", username=f"admin_{school.slug}", school=school)


@pytest.fixture
def two_school_teacher(make_user, school, school_b):
    """One teacher user with a teacher membership in each of the two schools."""
    user = make_user("teacher", username="shared", school=school)
    join(user, "teacher", school_b)
    return user


def membership_in(user, school):
    return Membership.objects.get(user=user, school=school)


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
    user = make_user("teacher", username="aide1", school=None)
    Membership.objects.create(user=user, school=school, role=role)
    with pytest.raises(ProtectedError):  # PROTECT on Membership.role
        role.delete()
    Membership.objects.all().delete()
    role.delete()
    assert not Role.objects.filter(pk=role.pk).exists()


# ---------------------------------------------------------------------------- memberships


def test_membership_is_unique_per_user_school_role(make_user, school):
    user = make_user("teacher")  # already a teacher in `school`
    role = Role.objects.get(school=school, code="teacher")
    with pytest.raises(IntegrityError), transaction.atomic():
        Membership.objects.create(user=user, school=school, role=role)
    # The same user may hold a second, different role in the same school.
    join(user, "parent", school)


def test_membership_role_must_belong_to_the_same_school(make_user, school, school_b):
    user = make_user("teacher", school=None)
    foreign_role = Role.objects.get(school=school_b, code="teacher")
    with pytest.raises(ValidationError) as exc:
        Membership(user=user, school=school, role=foreign_role).full_clean()
    assert "role" in exc.value.message_dict


def test_membership_defaults(make_user, school):
    membership = Membership.objects.get(user=make_user("student"))
    assert membership.is_active and membership.left_on is None
    assert membership.joined_on == date.today()


@pytest.mark.parametrize(
    ("code", "kind"),
    [
        ("manager", "admin"), ("teacher", "teacher"), ("guardian", "parent"),
        ("student", "student"),
    ],
)  # fmt: skip
def test_default_roles_map_to_the_four_kinds(school, make_user, code, kind):
    user = make_user({"manager": "admin", "guardian": "parent"}.get(code, code))
    assert RequestContext(user=user, membership=membership_in(user, school)).kind == kind


def test_kind_is_none_for_reaches_not_implemented_yet():
    assert kind_for("staff", "stage") is None
    assert kind_for("staff", "grade") is None
    assert kind_for("staff", "class") is None


def test_a_role_with_an_unimplemented_reach_sees_no_rows(school, make_user, client_for):
    role = Role.objects.create(school=school, code="head", name={}, portal="staff", reach="grade")
    user = make_user("teacher", username="head1", school=None)
    Membership.objects.create(user=user, school=school, role=role)
    assert client_for(user).get("/api/grades/").status_code == 403  # no kind -> no endpoint


# ------------------------------------------------------------- the per-request context


def me(client):
    return client.get("/api/auth/me/").json()


def test_first_valid_membership_is_chosen_and_remembered(two_school_teacher, school, api):
    api.force_login(two_school_teacher)
    assert me(api)["school"]["slug"] == "school-a"
    assert api.session["membership_id"] == membership_in(two_school_teacher, school).pk


def test_a_remembered_membership_of_someone_else_is_ignored(
    two_school_teacher, make_user, school, school_b, api
):
    other = make_user("teacher", username="other", school=school_b)
    api.force_login(two_school_teacher)
    session = api.session
    session["membership_id"] = membership_in(other, school_b).pk
    session.save()
    assert me(api)["school"]["slug"] == "school-a"  # fell back to the user's own first


def test_ending_a_membership_takes_effect_on_the_next_request(
    two_school_teacher, school, school_b, api
):
    api.force_login(two_school_teacher)
    api.post("/api/auth/act-as/", {"membershipId": membership_in(two_school_teacher, school_b).pk})
    assert me(api)["school"]["slug"] == "school-b"
    membership_in(two_school_teacher, school_b).end()
    assert me(api)["school"]["slug"] == "school-a"  # still holding the old id in the session


def test_user_without_membership_gets_403_on_school_endpoints(make_user, client_for):
    nobody = make_user("teacher", school=None)
    client = client_for(nobody)
    for url in ("/api/grades/", "/api/lessons/", "/api/dashboard/counts/", "/api/lookups/grades/"):
        assert client.get(url).status_code == 403, url
    assert client.post("/api/grades/", {"level": 1}, format="json").status_code == 403


def test_platform_admin_has_no_school_data_but_a_me_payload(make_user, api):
    boss = make_user("teacher", username="boss", school=None, is_platform_admin=True)
    api.force_login(boss)
    assert api.get("/api/grades/").status_code == 403
    assert api.get("/api/students/").status_code == 403
    body = me(api)
    assert body["role"] == "platform" and body["isPlatformAdmin"] is True
    assert body["school"] is None and body["membershipId"] is None and body["memberships"] == []


def test_suspended_school_members_get_no_context(make_user, school, client_for):
    teacher = make_user("teacher")
    school.status = School.Status.SUSPENDED
    school.save()
    client = client_for(teacher)
    assert client.get("/api/lessons/").status_code == 403
    assert client.get("/api/auth/me/").json()["role"] is None


def test_suspended_school_is_skipped_for_the_next_valid_one(
    two_school_teacher, school, school_b, api
):
    school.status = School.Status.SUSPENDED
    school.save()
    api.force_login(two_school_teacher)
    body = me(api)
    assert body["school"]["slug"] == "school-b"
    assert [m["school"]["slug"] for m in body["memberships"]] == ["school-b"]


def test_context_is_built_once_per_request(two_school_teacher, rf, django_assert_num_queries):
    from apps.tenancy.context import get_context

    request = rf.get("/")
    request.user = two_school_teacher
    first = get_context(request)
    with django_assert_num_queries(0):
        assert get_context(request) is first


# ------------------------------------------------------------------------ me and login


def test_login_picks_first_membership_and_returns_the_new_fields(two_school_teacher, school, api):
    res = api.post("/api/auth/login/", {"username": "shared", "password": PASSWORD})
    body = res.json()
    assert res.status_code == 200
    assert body["role"] == "teacher" and body["isPlatformAdmin"] is False
    assert body["school"] == {"id": school.pk, "slug": "school-a", "name": "School A"}
    assert body["membershipId"] == membership_in(two_school_teacher, school).pk
    assert len(body["memberships"]) == 2
    first = body["memberships"][0]
    assert first["school"]["slug"] == "school-a"
    assert set(first["role"]) == {"id", "code", "name", "portal", "reach"}
    assert first["role"]["code"] == "teacher" and first["role"]["name"] == "Teacher"
    assert api.session["membership_id"] == body["membershipId"]


def test_me_lists_only_active_memberships_of_unsuspended_schools(two_school_teacher, school_b, api):
    membership_in(two_school_teacher, school_b).end()
    api.force_login(two_school_teacher)
    assert len(me(api)["memberships"]) == 1


# ---------------------------------------------------------------------------- act-as


def test_act_as_switches_the_school_of_every_endpoint(
    two_school_teacher, factory, school, school_b, api
):
    teacher = factory.teacher_for(two_school_teacher)
    mine_a = factory.lesson(teacher=teacher, school=school)
    mine_b = factory.lesson(teacher=teacher, school=school_b)
    api.force_login(two_school_teacher)
    ids = lambda: {r["id"] for r in api.get("/api/lessons/").json()["results"]}  # noqa: E731
    assert ids() == {mine_a.pk}
    res = api.post(
        "/api/auth/act-as/", {"membershipId": membership_in(two_school_teacher, school_b).pk}
    )
    assert res.status_code == 200 and res.json()["school"]["slug"] == "school-b"
    assert ids() == {mine_b.pk}
    api.post("/api/auth/act-as/", {"membershipId": membership_in(two_school_teacher, school).pk})
    assert ids() == {mine_a.pk}


def test_act_as_someone_elses_membership_is_a_generic_400(
    two_school_teacher, make_user, school_b, api
):
    other = make_user("teacher", username="other", school=school_b)
    api.force_login(two_school_teacher)
    res = api.post("/api/auth/act-as/", {"membershipId": membership_in(other, school_b).pk})
    unknown = api.post("/api/auth/act-as/", {"membershipId": 999999})
    assert res.status_code == unknown.status_code == 400
    assert res.json() == unknown.json()  # does not reveal that the id exists
    assert me(api)["school"]["slug"] == "school-a"


def test_act_as_an_ended_membership_is_rejected(two_school_teacher, school_b, api):
    api.force_login(two_school_teacher)
    target = membership_in(two_school_teacher, school_b)
    target.end()
    assert api.post("/api/auth/act-as/", {"membershipId": target.pk}).status_code == 400


def test_act_as_needs_a_membership_id(two_school_teacher, api):
    api.force_login(two_school_teacher)
    assert api.post("/api/auth/act-as/", {}).status_code == 400


def test_act_as_requires_login(api):
    assert api.post("/api/auth/act-as/", {"membershipId": 1}).status_code == 403


def test_act_as_enforces_csrf(two_school_teacher, school_b, csrf_api):
    csrf_api.force_login(two_school_teacher)
    body = {"membershipId": membership_in(two_school_teacher, school_b).pk}
    assert csrf_api.post("/api/auth/act-as/", body).status_code == 403
    token = csrf_api.get("/api/auth/csrf/").cookies["csrftoken"].value
    assert csrf_api.post("/api/auth/act-as/", body, HTTP_X_CSRFTOKEN=token).status_code == 200


def test_act_as_is_session_only(two_school_teacher, school_b, api):
    token = api.post("/api/auth/token/", {"username": "shared", "password": PASSWORD}).json()
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {token['access']}")
    body = {"membershipId": membership_in(two_school_teacher, school_b).pk}
    assert api.post("/api/auth/act-as/", body).status_code == 403


# ------------------------------------------------------------------------------- JWT


def obtain(api, **extra):
    return api.post("/api/auth/token/", {"username": "shared", "password": PASSWORD, **extra})


def test_token_carries_membership_and_role_claims(two_school_teacher, school, api):
    claims = AccessToken(obtain(api).json()["access"])
    assert claims["membership_id"] == membership_in(two_school_teacher, school).pk
    assert claims["role"] == "teacher"


def test_token_with_membership_id_is_scoped_to_that_school(
    two_school_teacher, factory, school, school_b, api
):
    teacher = factory.teacher_for(two_school_teacher)
    factory.lesson(teacher=teacher, school=school)
    in_b = factory.lesson(teacher=teacher, school=school_b)
    wanted = membership_in(two_school_teacher, school_b)
    tokens = obtain(api, membershipId=wanted.pk).json()
    assert AccessToken(tokens["access"])["membership_id"] == wanted.pk
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    assert {r["id"] for r in api.get("/api/lessons/").json()["results"]} == {in_b.pk}
    assert api.get("/api/auth/me/").json()["school"]["slug"] == "school-b"


def test_token_with_a_bad_membership_id_is_400(two_school_teacher, make_user, school_b, api):
    other = make_user("teacher", username="other", school=school_b)
    assert obtain(api, membershipId=membership_in(other, school_b).pk).status_code == 400
    assert obtain(api, membershipId=999999).status_code == 400


def test_refresh_keeps_the_claims_and_the_school(two_school_teacher, school_b, api):
    wanted = membership_in(two_school_teacher, school_b)
    refresh = obtain(api, membershipId=wanted.pk).json()["refresh"]
    new_access = api.post("/api/auth/token/refresh/", {"refresh": refresh}).json()["access"]
    claims = AccessToken(new_access)
    assert claims["membership_id"] == wanted.pk and claims["role"] == "teacher"


def test_token_is_revalidated_when_the_membership_ends(two_school_teacher, school, school_b, api):
    wanted = membership_in(two_school_teacher, school_b)
    api.credentials(
        HTTP_AUTHORIZATION=f"Bearer {obtain(api, membershipId=wanted.pk).json()['access']}"
    )
    wanted.end()
    assert api.get("/api/auth/me/").json()["school"]["slug"] == "school-a"  # fell back


def test_token_for_a_user_without_membership_has_null_claims(make_user, api):
    make_user("teacher", username="shared", school=None)
    claims = AccessToken(obtain(api).json()["access"])
    assert claims["membership_id"] is None and claims["role"] is None


# ----------------------------------------------------------------- people and memberships


def test_services_create_the_membership_in_the_given_school(school, school_b):
    teacher = services.create_teacher(
        school=school_b, username="t9", password="s3cret-Pass!", first_name="A", last_name="B",
        address="x", blood_type="A+", sex="MALE", birthday=date(1990, 1, 1),
    )  # fmt: skip
    membership = teacher.user.memberships.get()
    assert (membership.school, membership.role.code) == (school_b, "teacher")


def test_a_failed_create_leaves_no_user_or_membership(school):
    with pytest.raises(ValidationError):
        services.create_parent(
            school=school, username="p9", password="x", first_name="A", last_name="B",
            phone="1" * 30, address="x",
        )  # fmt: skip
    assert not User.objects.filter(username="p9").exists()
    assert not Membership.objects.filter(user__username="p9").exists()


def test_deactivating_in_one_school_keeps_the_other_working(
    two_school_teacher, factory, admin_of, school, school_b, client_for
):
    teacher = factory.teacher_for(two_school_teacher)
    lesson_b = factory.lesson(teacher=teacher, school=school_b)
    services.deactivate_person(teacher, school)
    gone = membership_in(two_school_teacher, school)
    assert not gone.is_active and gone.left_on == date.today()
    two_school_teacher.refresh_from_db()
    assert two_school_teacher.is_active  # still a member of B
    # No longer listed by school A, still listed by school B.
    admin_a = client_for(admin_of(school))
    admin_b = client_for(admin_of(school_b))
    assert teacher.pk not in {t["id"] for t in admin_a.get("/api/teachers/").json()["results"]}
    assert teacher.pk in {t["id"] for t in admin_b.get("/api/teachers/").json()["results"]}
    # ...and can still work in B.
    assert {
        r["id"] for r in client_for(two_school_teacher).get("/api/lessons/").json()["results"]
    } == {lesson_b.pk}


def test_deactivating_the_last_membership_switches_the_user_off(factory, school):
    teacher = factory.teacher()
    services.deactivate_person(teacher, school)
    teacher.user.refresh_from_db()
    assert not teacher.user.is_active
    assert not teacher.user.memberships.filter(is_active=True).exists()


def test_deleting_a_person_through_the_api_ends_only_that_membership(
    two_school_teacher, factory, admin_of, school, school_b, client_for
):
    teacher = factory.teacher_for(two_school_teacher)
    res = client_for(admin_of(school)).delete(f"/api/teachers/{teacher.pk}/")
    assert res.status_code == 204
    assert not membership_in(two_school_teacher, school).is_active
    assert membership_in(two_school_teacher, school_b).is_active


def test_editing_subjects_from_one_school_leaves_the_other_schools_subjects(
    two_school_teacher, factory, admin_of, school, school_b, client_for
):
    teacher = factory.teacher_for(two_school_teacher)
    sub_a, sub_b = factory.subject(school=school), factory.subject(school=school_b)
    teacher.subjects.set([sub_a, sub_b])
    admin = client_for(admin_of(school))
    res = admin.patch(f"/api/teachers/{teacher.pk}/", {"subjectIds": []}, format="json")
    assert res.status_code == 200, res.json()
    assert list(teacher.subjects.all()) == [sub_b]


# ------------------------------------------------------------------------ the migration

BEFORE = [("tenancy", "0003_role_and_membership"), ("accounts", "0003_user_is_platform_admin")]
AFTER = [("tenancy", "0004_backfill_memberships"), ("accounts", "0004_remove_user_role")]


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
    old = _migrate(BEFORE)  # reverse: accounts 0004, then the data step
    roles = dict(old.get_model("accounts", "User").objects.values_list("username", "role"))
    assert roles == {"t": "teacher", "p": "parent"}
