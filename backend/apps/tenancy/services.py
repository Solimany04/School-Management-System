from django.db import transaction

from .models import School, SchoolSettings


def create_school(slug: str, name: dict, **fields) -> School:
    """Create a School and its SchoolSettings together (both or neither)."""
    with transaction.atomic():
        school = School(slug=slug, name=name, **fields)
        school.full_clean()
        school.save()
        SchoolSettings.objects.create(school=school)
        return school
