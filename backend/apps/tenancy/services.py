from django.db import transaction

from .models import Role, School, SchoolSettings

# (code, name, portal, reach). The four roles every school starts with.
DEFAULT_ROLES = [
    ("manager", {"en": "Manager"}, Role.Portal.STAFF, Role.Reach.SCHOOL),
    ("teacher", {"en": "Teacher"}, Role.Portal.STAFF, Role.Reach.OWN_SECTIONS),
    ("guardian", {"en": "Guardian"}, Role.Portal.GUARDIAN, Role.Reach.OWN_CHILDREN),
    ("student", {"en": "Student"}, Role.Portal.STUDENT, Role.Reach.SELF),
]


def seed_default_roles(school: School) -> list[Role]:
    """Give `school` its four default roles. Safe to call again: existing ones are kept."""
    roles = []
    for code, name, portal, reach in DEFAULT_ROLES:
        # get_or_create looks the row up first and only creates what is missing.
        role, _ = Role.objects.get_or_create(
            school=school,
            code=code,
            defaults={"name": name, "portal": portal, "reach": reach, "is_default": True},
        )
        roles.append(role)
    return roles


def create_school(slug: str, name: dict, **fields) -> School:
    """Create a School, its SchoolSettings and its default roles (all or nothing)."""
    with transaction.atomic():
        school = School(slug=slug, name=name, **fields)
        school.full_clean()
        school.save()
        SchoolSettings.objects.create(school=school)
        seed_default_roles(school)
        return school
