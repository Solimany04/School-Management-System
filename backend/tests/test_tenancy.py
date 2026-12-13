"""Multi-school tenancy: per-school uniqueness, cross-school references, API school, backfill."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, connection, transaction
from django.db.migrations.executor import MigrationExecutor

from apps.academics.models import Grade, Result, SchoolClass, Subject
from apps.people.models import Student
from apps.tenancy.models import School, SchoolSettings
from apps.tenancy.services import create_school


@pytest.fixture
def school_b(db):
    return create_school(slug="school-b", name={"en": "School B"})


# --------------------------------------------------------------------- the School itself


def test_create_school_makes_its_settings(db):
    school = create_school(slug="x", name={"ar": "مدرسة", "en": "Xavier"})
    assert school.status == "active" and school.timezone == "Africa/Cairo"
    assert str(school) == school.display_name == "Xavier"
    settings = SchoolSettings.objects.get(school=school)
    assert settings.enabled_languages == ["en"] and settings.default_language == "en"
    assert create_school(slug="y", name={"ar": "مدرسة"}).display_name == "مدرسة"  # first value


def test_create_school_is_all_or_nothing(db):
    create_school(slug="x", name={"en": "X"})
    with pytest.raises(ValidationError):  # duplicate slug
        create_school(slug="x", name={"en": "Again"})
    assert School.objects.count() == 1 and SchoolSettings.objects.count() == 1


# ------------------------------------------------- uniqueness is per school, not global


def test_same_names_allowed_in_two_schools(factory, school, school_b):
    for school_ in (school, school_b):
        grade = factory.grade(level=1, school=school_)
        factory.subject(name="Math", school=school_)
        factory.school_class(name="1A", grade=grade, school=school_)
    assert Grade.objects.filter(level=1).count() == 2
    assert SchoolClass.objects.filter(name="1A").count() == 2


@pytest.mark.parametrize(
    "make",
    [
        lambda f, s: f.grade(level=7, school=s),
        lambda f, s: f.subject(name="Math", school=s),
        lambda f, s: f.school_class(name="1A", school=s),
    ],
    ids=["grade", "subject", "class"],
)
def test_duplicate_in_one_school_is_rejected_by_the_database(factory, school, make):
    make(factory, school)
    with pytest.raises(IntegrityError), transaction.atomic():
        make(factory, school)


def test_duplicate_in_one_school_is_a_field_error_in_full_clean(factory, school):
    factory.subject(name="Math")
    with pytest.raises(ValidationError) as exc:
        Subject(school=school, name="Math").full_clean()
    assert "name" in exc.value.message_dict


# ----------------------------------------------- references must stay inside one school


def test_lesson_cannot_use_another_schools_class(factory, school, school_b):
    lesson = factory.lesson()  # fully in `school`
    lesson.full_clean()
    lesson.school_class = factory.school_class(school=school_b)
    with pytest.raises(ValidationError) as exc:
        lesson.full_clean()
    assert exc.value.message_dict["school_class"] == ["Must belong to the same school."]


def test_student_cannot_join_another_schools_class(factory, school_b):
    student = factory.student()
    student.full_clean()
    student.school_class = factory.school_class(school=school_b)
    with pytest.raises(ValidationError) as exc:
        student.full_clean()
    assert "school_class" in exc.value.message_dict


def test_result_cannot_point_at_another_schools_exam(factory, school_b):
    student = factory.student()
    exam = factory.exam(lesson=factory.lesson(school_class=student.school_class))
    Result(school=student.school, score=80, student=student, exam=exam).full_clean()
    foreign_exam = factory.exam(school=school_b)
    with pytest.raises(ValidationError) as exc:
        Result(school=student.school, score=80, student=student, exam=foreign_exam).full_clean()
    assert "exam" in exc.value.message_dict


def test_global_teacher_is_allowed_in_any_school(factory, school_b):
    # Teachers have no school in v1.1, so a lesson in school B can use the same teacher.
    teacher = factory.teacher()
    factory.lesson(school=school_b, teacher=teacher).full_clean()


# ------------------------------------------------------- the API sets the school itself


def test_api_create_sets_the_school(people, client_for, school, school_b):
    client = client_for(people.admin)
    res = client.post("/api/grades/", {"level": 9}, format="json")
    assert res.status_code == 201, res.json()
    assert set(res.json()) == {"id", "level"}  # no `school` leaks into the response
    assert Grade.objects.get(pk=res.json()["id"]).school == school  # first school by id

    res = client.post("/api/subjects/", {"name": "Art"}, format="json")
    assert res.status_code == 201 and set(res.json()) == {"id", "name", "teacherIds", "teachers"}
    assert Subject.objects.get(name="Art").school == school


def test_api_ignores_a_school_sent_by_the_client(people, client_for, school, school_b):
    body = {"level": 8, "school": school_b.pk, "schoolId": school_b.pk}
    res = client_for(people.admin).post("/api/grades/", body, format="json")
    assert res.status_code == 201
    assert Grade.objects.get(level=8).school == school


def test_api_duplicate_name_is_still_a_field_error(people, client_for):
    body = {
        "name": people.school_class.name,
        "capacity": 20,
        "gradeId": people.school_class.grade_id,
    }
    res = client_for(people.admin).post("/api/classes/", body, format="json")
    assert res.status_code == 400 and "name" in res.json()


def test_api_create_student_sets_the_school(people, client_for, school):
    body = {
        "username": "new_kid", "password": "s3cret-Pass!", "name": "New", "surname": "Kid",
        "address": "1 Main St", "bloodType": "A+", "sex": "MALE", "birthday": "2012-02-02",
        "parentId": people.parent_profile.pk, "classId": people.school_class.pk,
    }  # fmt: skip
    res = client_for(people.admin).post("/api/students/", body, format="json")
    assert res.status_code == 201, res.json()
    assert "school" not in res.json()
    assert Student.objects.get(pk=res.json()["id"]).school == school


@pytest.mark.django_db
def test_api_without_any_school_answers_503(client_for, make_user):
    admin = make_user("admin")
    res = client_for(admin).post("/api/grades/", {"level": 1}, format="json")
    assert res.status_code == 503
    assert res.json() == {"detail": "No school is set up."}


def test_bulk_attendance_rows_get_the_lessons_school(people, client_for, factory):
    lesson = factory.lesson(teacher=people.teacher_profile, school_class=people.school_class)
    body = {
        "lessonId": lesson.pk, "date": "2026-06-01",
        "records": [{"studentId": people.student.pk, "present": True}],
    }  # fmt: skip
    res = client_for(people.admin).post("/api/attendance/bulk/", body, format="json")
    assert res.status_code == 201, res.json()
    assert lesson.attendances.get().school == lesson.school


# ------------------------------------------------------------------------- the backfill

BEFORE = [
    ("tenancy", "0001_school_and_settings"),
    ("academics", "0004_school_nullable"),
    ("communication", "0002_school_nullable"),
    ("people", "0002_school_nullable"),
]
BACKFILLED = [("tenancy", "0002_backfill_demo_school")]


def _migrate(targets):
    executor = MigrationExecutor(connection)
    executor.migrate(targets)
    return MigrationExecutor(connection).loader.project_state(targets).apps


@pytest.fixture
def at_backfill_step():
    """Roll the test database back to "school column exists but is nullable", then restore."""
    old_apps = _migrate(BEFORE)
    yield old_apps
    latest = MigrationExecutor(connection).loader.graph.leaf_nodes()
    _migrate(latest)


@pytest.mark.django_db(transaction=True)
def test_backfill_assigns_existing_rows_to_demo_a(at_backfill_step):
    old = at_backfill_step
    # `old` is the historical state: its models have a nullable school column.
    grade = old.get_model("academics", "Grade").objects.create(level=1)
    old.get_model("academics", "Subject").objects.create(name="Math")
    assert grade.school_id is None

    new = _migrate(BACKFILLED)
    school = new.get_model("tenancy", "School").objects.get()
    assert (school.slug, school.name) == ("demo-a", {"en": "Demo School A"})
    assert new.get_model("tenancy", "SchoolSettings").objects.filter(school=school).exists()
    assert new.get_model("academics", "Grade").objects.get().school_id == school.pk
    assert new.get_model("academics", "Subject").objects.get().school_id == school.pk


@pytest.mark.django_db(transaction=True)
def test_backfill_does_nothing_on_an_empty_database(at_backfill_step):
    new = _migrate(BACKFILLED)
    assert not new.get_model("tenancy", "School").objects.exists()
