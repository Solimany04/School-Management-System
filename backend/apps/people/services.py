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
    user = User(
        username=username, email=email, role=role, first_name=first_name, last_name=last_name
    )
    user.set_password(password)
    # full_clean() first, so a taken username/email is a ValidationError (400), not an
    # IntegrityError (500), and nothing is written.
    user.full_clean()
    user.save()
    return user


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
    school=None,
) -> Student:
    with transaction.atomic():
        # select_for_update() locks the class row until the transaction ends, so two
        # concurrent requests can't both take the last seat.
        school_class = SchoolClass.objects.select_for_update().get(pk=class_id)
        user = _create_user(
            role=Role.STUDENT, username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        # No school given: the student joins their class's school.
        student = Student(
            school=school or school_class.school,
            user=user, phone=phone, address=address, img=img, blood_type=blood_type,
            sex=sex, birthday=birthday, parent_id=parent_id, school_class=school_class,
        )  # fmt: skip
        student.full_clean()  # includes the capacity check
        student.save(force_insert=True)
        return student


# --- Update and deactivate. Same rule as create: User and profile change together or not at all.

USER_FIELDS = ("username", "first_name", "last_name", "email")


def update_person(profile, *, password: str | None = None, subject_ids=None, **fields):
    """Apply `fields` to the profile's User (USER_FIELDS) and the profile (everything else).

    Both rows are validated with full_clean(), so unique username/email/phone and the
    profile's clean() rules (role match, class capacity) give a ValidationError, not a 500.
    """
    with transaction.atomic():
        if isinstance(profile, Student) and "school_class" in fields:
            # Moving class: lock the target class row first, like create_student.
            SchoolClass.objects.select_for_update().get(pk=fields["school_class"].pk)
        user = profile.user
        for name, value in fields.items():
            setattr(user if name in USER_FIELDS else profile, name, value)
        if password:
            user.set_password(password)  # hashes it; never store the raw password
        user.full_clean()
        profile.full_clean()
        user.save()
        profile.save()
        if subject_ids is not None:
            profile.subjects.set(subject_ids)
        return profile


def deactivate_person(profile) -> None:
    """Soft delete (ADR-011): the account can no longer log in and drops out of the API,
    but results, attendance and history that point at it stay intact."""
    user = profile.user
    user.is_active = False
    user.save(update_fields=["is_active", "updated_at"])
