"""Turn every user's `role` into a membership of the one existing school.

Before memberships the database held one implicit school and each user had a single role.
If any users exist: make sure that school ("demo-a", the same one tenancy 0002 creates) is
there, give EVERY school its four default roles, and add one membership per user in demo-a:
admin -> manager, teacher -> teacher, parent -> guardian, student -> student. An empty
database stays empty. accounts 0004 removes `User.role` afterwards.
"""

from django.db import migrations

SCHOOL_SLUG = "demo-a"
SCHOOL_NAME = {"en": "Demo School A"}
# (code, name, portal, reach). Same four roles as apps.tenancy.services.DEFAULT_ROLES; copied
# here on purpose, because a migration must keep working when the app code changes later.
DEFAULT_ROLES = [
    ("manager", {"en": "Manager"}, "staff", "school"),
    ("teacher", {"en": "Teacher"}, "staff", "own_sections"),
    ("guardian", {"en": "Guardian"}, "guardian", "own_children"),
    ("student", {"en": "Student"}, "student", "self"),
]
# User.role value -> code of the default role.
ROLE_TO_CODE = {"admin": "manager", "teacher": "teacher", "parent": "guardian", "student": "student"}
CODE_TO_ROLE = {code: role for role, code in ROLE_TO_CODE.items()}


def users_to_memberships(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    School = apps.get_model("tenancy", "School")
    SchoolSettings = apps.get_model("tenancy", "SchoolSettings")
    Role = apps.get_model("tenancy", "Role")
    Membership = apps.get_model("tenancy", "Membership")
    if not User.objects.exists():
        return
    school, _ = School.objects.get_or_create(slug=SCHOOL_SLUG, defaults={"name": SCHOOL_NAME})
    SchoolSettings.objects.get_or_create(school=school)
    for any_school in School.objects.all():
        for code, name, portal, reach in DEFAULT_ROLES:
            Role.objects.get_or_create(
                school=any_school,
                code=code,
                defaults={"name": name, "portal": portal, "reach": reach, "is_default": True},
            )
    roles = {r.code: r for r in Role.objects.filter(school=school)}
    new = [
        Membership(school=school, user=user, role=roles[ROLE_TO_CODE[user.role]])
        for user in User.objects.all()
        if user.role in ROLE_TO_CODE
    ]
    Membership.objects.bulk_create(new, ignore_conflicts=True, batch_size=500)


def memberships_to_roles(apps, schema_editor):
    """Best effort: copy each user's first membership back into `role`.

    A user with several memberships keeps only the first one, and users without any keep the
    empty value accounts 0004's reverse leaves; this is meant for undoing a fresh deploy.
    """
    User = apps.get_model("accounts", "User")
    Membership = apps.get_model("tenancy", "Membership")
    seen = set()
    for membership in Membership.objects.select_related("role").order_by("id"):
        if membership.user_id in seen:
            continue
        seen.add(membership.user_id)
        role = CODE_TO_ROLE.get(membership.role.code)
        if role:
            User.objects.filter(pk=membership.user_id).update(role=role)


class Migration(migrations.Migration):

    dependencies = [
        ("tenancy", "0003_role_and_membership"),
        ("accounts", "0003_user_is_platform_admin"),
    ]

    operations = [
        migrations.RunPython(users_to_memberships, memberships_to_roles),
    ]
