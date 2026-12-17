"""Creating a person = a User row + a profile row + a Membership in the school.

All three or none (one transaction). In v1.1 these always create a NEW user; linking an
existing user (same phone number) to another school arrives in v1.2.
"""

from datetime import date

from django.db import transaction
from django.utils import timezone

from apps.academics.models import SchoolClass
from apps.accounts.models import User
from apps.core.models import Sex
from apps.tenancy.models import Membership, Role

from .models import Parent, Student, Teacher


def _create_user(
    *, school, role_code: str, username: str, password: str, first_name: str, last_name: str,
    email: str,
) -> User:  # fmt: skip
    user = User(username=username, email=email, first_name=first_name, last_name=last_name)
    user.set_password(password)
    # full_clean() first, so a taken username/email is a ValidationError (400), not an
    # IntegrityError (500), and nothing is written.
    user.full_clean()
    user.save()
    add_membership(user, school, role_code)
    return user


def create_manager(
    *, school, username: str, password: str, first_name: str, last_name: str, email: str = ""
) -> User:
    """A school manager is a plain User with a "manager" membership: there is no profile row."""
    with transaction.atomic():
        return _create_user(
            school=school, role_code="manager", username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip


def add_membership(user: User, school, role_code: str) -> Membership:
    """Make `user` a member of `school` with the school's default role `role_code`."""
    role = Role.objects.get(school=school, code=role_code)
    membership = Membership(user=user, school=school, role=role)
    membership.full_clean()  # same school for role and membership, unique per user+school+role
    membership.save()
    return membership


def create_parent(
    *,
    school,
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
            school=school, role_code="guardian", username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        parent = Parent(user=user, phone=phone, address=address)
        parent.full_clean()  # runs field validation, unique checks and clean()
        parent.save(force_insert=True)
        return parent


def create_teacher(
    *,
    school,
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
            school=school, role_code="teacher", username=username, password=password,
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
    school,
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
            school=school, role_code="student", username=username, password=password,
            first_name=first_name, last_name=last_name, email=email,
        )  # fmt: skip
        student = Student(
            school=school,
            user=user, phone=phone, address=address, img=img, blood_type=blood_type,
            sex=sex, birthday=birthday, parent_id=parent_id, school_class=school_class,
        )  # fmt: skip
        student.full_clean()  # includes the capacity check
        student.save(force_insert=True)
        return student


# --- Update and deactivate. Same rule as create: User and profile change together or not at all.

USER_FIELDS = ("username", "first_name", "last_name", "email")


def update_person(profile, *, password: str | None = None, subject_ids=None, school=None, **fields):
    """Apply `fields` to the profile's User (USER_FIELDS) and the profile (everything else).

    Both rows are validated with full_clean(), so unique username/email/phone and the
    profile's clean() rules (class capacity) give a ValidationError, not a 500.

    Name, phone and the other fields are GLOBAL in v1.1: a person who belongs to two schools
    has one profile, so an edit made from one school shows in the other. (Per-school
    profiles arrive in v1.2.) `subject_ids` are the exception: subjects belong to a school,
    so only the subjects of `school` are replaced and the other school's are left alone.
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
            mine = profile.subjects.filter(school=school) if school else profile.subjects.all()
            profile.subjects.remove(*mine.exclude(pk__in=subject_ids))
            profile.subjects.add(*subject_ids)
        return profile


def deactivate_person(profile, school) -> None:
    """Soft delete (ADR-011): the person leaves `school`, nothing else is removed.

    Their membership(s) of that kind in that school end (inactive, left today), so they drop
    out of this school's API while results, attendance and history that point at them stay.
    The User account is switched off only when no active membership is left anywhere: a
    teacher "deleted" by school A keeps working in school B.
    """
    with transaction.atomic():
        user = profile.user
        Membership.objects.filter(
            user=user, school=school, is_active=True, role__code=type(profile).ROLE_CODE
        ).update(is_active=False, left_on=timezone.localdate(), updated_at=timezone.now())
        if not Membership.objects.filter(user=user, is_active=True).exists():
            user.is_active = False
            user.save(update_fields=["is_active", "updated_at"])
