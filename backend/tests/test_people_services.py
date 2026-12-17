import threading
from datetime import date

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from apps.accounts.models import User
from apps.people import services
from apps.people.models import Parent, Student, Teacher
from apps.tenancy.models import Membership

COMMON = {"password": "s3cret-Pass!", "first_name": "Ada", "last_name": "Lovelace"}
PERSON = {"address": "1 Main St", "blood_type": "A+", "sex": "FEMALE", "birthday": date(2000, 1, 1)}


def test_create_parent(db, school):
    parent = services.create_parent(
        school=school, username="p1", phone="+201", address="x", **COMMON
    )
    assert parent.pk == parent.user.pk
    assert Membership.objects.get(user=parent.user).role.code == "guardian"
    assert parent.user.check_password(COMMON["password"])


def test_create_teacher_with_subjects(factory, school):
    subject = factory.subject()
    teacher = services.create_teacher(
        school=school,
        username="t1",
        email="t@example.com",
        subject_ids=[subject.pk],
        **COMMON,
        **PERSON,
    )
    assert Membership.objects.get(user=teacher.user).role.code == "teacher"
    assert list(teacher.subjects.all()) == [subject]


def test_create_student(factory, school):
    student = services.create_student(
        school=school, username="s1", parent_id=factory.parent().pk,
        class_id=factory.school_class().pk,
        **COMMON, **PERSON,
    )  # fmt: skip
    assert Membership.objects.get(user=student.user).role.code == "student"
    assert Student.objects.count() == 1


def test_teacher_rolls_back_user_on_invalid_profile(db, school):
    bad = {**PERSON, "blood_type": "TOO LONG"}  # max_length=3 -> full_clean fails
    with pytest.raises(ValidationError):
        services.create_teacher(school=school, username="t1", **COMMON, **bad)
    assert not User.objects.filter(username="t1").exists()
    assert Teacher.objects.count() == 0


def test_parent_rolls_back_user_on_duplicate_phone(factory, school):
    factory.parent(phone="+201")
    with pytest.raises(ValidationError):
        services.create_parent(school=school, username="p2", phone="+201", address="x", **COMMON)
    assert not User.objects.filter(username="p2").exists()


def test_student_full_class_leaves_no_user(factory, school):
    school_class = factory.school_class(capacity=1)
    factory.student(school_class=school_class)
    with pytest.raises(ValidationError):
        services.create_student(
            school=school, username="late", parent_id=factory.parent().pk, class_id=school_class.pk,
            **COMMON, **PERSON,
        )  # fmt: skip
    assert not User.objects.filter(username="late").exists()
    assert school_class.students.count() == 1


def test_student_unknown_parent_leaves_no_user(factory, school):
    with pytest.raises(ValidationError):
        services.create_student(
            school=school, username="orphan", parent_id=999999, class_id=factory.school_class().pk,
            **COMMON, **PERSON,
        )  # fmt: skip
    assert not User.objects.filter(username="orphan").exists()


def test_duplicate_username_raises_and_creates_nothing(factory, school):
    services.create_parent(school=school, username="dup", phone="+201", address="x", **COMMON)
    # Caught by User.full_clean() before any INSERT, so the API can answer 400.
    with pytest.raises(ValidationError, match="username"):
        services.create_parent(school=school, username="dup", phone="+202", address="x", **COMMON)
    assert Parent.objects.count() == 1


@pytest.mark.django_db(transaction=True)
def test_concurrent_creates_cannot_exceed_capacity(factory, school):
    school_class = factory.school_class(capacity=1)
    parent = factory.parent()
    results = []

    def worker(n):
        try:
            services.create_student(
                school=school, username=f"race{n}", parent_id=parent.pk, class_id=school_class.pk,
                **COMMON, **PERSON,
            )  # fmt: skip
            results.append("ok")
        except ValidationError:
            results.append("full")
        finally:
            connection.close()  # each thread has its own DB connection

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(results) == ["full", "ok"]
