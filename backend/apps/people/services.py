"""Creating a person = a User row + a profile row. Both or neither (one transaction)."""

from datetime import date

from django.db import transaction

from apps.academics.models import SchoolClass
from apps.accounts.models import Role, User
from apps.core.models import Sex

from .models import Parent, Student, Teacher


def _create_user(
    *, role: Role, username: str, password: str, first_name: str, last_name: str, email: str
) -> User:
    return User.objects.create_user(
        username=username, email=email, password=password, role=role,
        first_name=first_name, last_name=last_name,
    )  # fmt: skip


def create_parent(
    *,
    username: str,
    password: str,
    first_name: str,
    last_name: str,
    phone: str,
    address: str,
    email: str = "",
) -> Parent:
    # atomic(): if anything inside raises, every DB write inside is rolled back.
    with transaction.atomic():
        user = _create_user(
            role=Role.PARENT, username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        parent = Parent(user=user, phone=phone, address=address)
        parent.full_clean()  # runs field validation, unique checks and clean()
        parent.save(force_insert=True)
        return parent


def create_teacher(
    *,
    username: str,
    password: str,
    first_name: str,
    last_name: str,
    address: str,
    blood_type: str,
    sex: Sex,
    birthday: date,
    phone: str | None = None,
    email: str = "",
    img: str = "",
    subject_ids: list[int] | None = None,
) -> Teacher:
    with transaction.atomic():
        user = _create_user(
            role=Role.TEACHER, username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        teacher = Teacher(
            user=user, phone=phone, address=address, img=img,
            blood_type=blood_type, sex=sex, birthday=birthday,
        )  # fmt: skip
        teacher.full_clean()
        teacher.save(force_insert=True)
        teacher.subjects.set(subject_ids or [])
        return teacher


def create_student(
    *,
    username: str,
    password: str,
    first_name: str,
    last_name: str,
    address: str,
    blood_type: str,
    sex: Sex,
    birthday: date,
    parent_id: int,
    class_id: int,
    phone: str | None = None,
    email: str = "",
    img: str = "",
) -> Student:
    with transaction.atomic():
        # select_for_update() locks the class row until the transaction ends, so two
        # concurrent requests can't both take the last seat.
        school_class = SchoolClass.objects.select_for_update().get(pk=class_id)
        user = _create_user(
            role=Role.STUDENT, username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        student = Student(
            user=user, phone=phone, address=address, img=img, blood_type=blood_type,
            sex=sex, birthday=birthday, parent_id=parent_id, school_class=school_class,
        )  # fmt: skip
        student.full_clean()  # includes the capacity check
        student.save(force_insert=True)
        return student
