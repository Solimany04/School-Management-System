"""Step 2 of 3: give every existing school-owned row to "demo-a".

Before tenancy the database held exactly one (implicit) school. If any school-owned rows
exist, create that school and assign them all to it; an empty database gets no school.

This one migration sits between the other apps' "add nullable school" and "make it required"
migrations (see their `dependencies`), so the backfill lives in a single place.
"""

from django.db import migrations

SCHOOL_SLUG = "demo-a"
SCHOOL_NAME = {"en": "Demo School A"}
# (app label, model name) of every table that has a school column.
TENANT_MODELS = [
    ("academics", "Grade"),
    ("academics", "Subject"),
    ("academics", "SchoolClass"),
    ("academics", "Lesson"),
    ("academics", "Exam"),
    ("academics", "Assignment"),
    ("academics", "Result"),
    ("academics", "Attendance"),
    ("communication", "Event"),
    ("communication", "Announcement"),
    ("people", "Student"),
]


def assign_existing_rows_to_demo_school(apps, schema_editor):
    # `apps` holds the HISTORICAL models as they were at this point in the migration graph,
    # not the current classes (which may change later), so use apps.get_model().
    models = [apps.get_model(app, name) for app, name in TENANT_MODELS]
    if not any(m.objects.exists() for m in models):
        return
    School = apps.get_model("tenancy", "School")
    SchoolSettings = apps.get_model("tenancy", "SchoolSettings")
    school, _ = School.objects.get_or_create(slug=SCHOOL_SLUG, defaults={"name": SCHOOL_NAME})
    SchoolSettings.objects.get_or_create(school=school)
    for model in models:
        model.objects.filter(school__isnull=True).update(school=school)


class Migration(migrations.Migration):

    dependencies = [
        ("tenancy", "0001_school_and_settings"),
        ("academics", "0004_school_nullable"),
        ("communication", "0002_school_nullable"),
        ("people", "0002_school_nullable"),
    ]

    operations = [
        # Going back needs no data change: the school column is dropped by the earlier steps.
        migrations.RunPython(assign_existing_rows_to_demo_school, migrations.RunPython.noop),
    ]
