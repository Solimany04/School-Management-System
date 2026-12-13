"""Rules a DB constraint can't express live in clean(); full_clean() runs them."""

from datetime import date, time

import pytest
from django.core.exceptions import ValidationError

from apps.academics.models import Attendance, Result
from apps.people.models import Parent, Student, Teacher


def test_lesson_overlap_same_class(factory):
    school_class = factory.school_class()
    factory.lesson(school_class=school_class, start_time=time(9), end_time=time(10))
    clash = factory.lesson(school_class=school_class, start_time=time(9, 30), end_time=time(10, 30))
    with pytest.raises(ValidationError) as exc:
        clash.full_clean()
    assert "school_class" in exc.value.message_dict


def test_lesson_overlap_same_teacher(factory):
    teacher = factory.teacher()
    factory.lesson(teacher=teacher, start_time=time(9), end_time=time(10))
    clash = factory.lesson(teacher=teacher, start_time=time(8), end_time=time(9, 1))
    with pytest.raises(ValidationError) as exc:
        clash.full_clean()
    assert "teacher" in exc.value.message_dict


def test_lesson_adjacent_slots_allowed(factory):
    school_class, teacher = factory.school_class(), factory.teacher()
    factory.lesson(
        school_class=school_class, teacher=teacher, start_time=time(9), end_time=time(10)
    )
    nxt = factory.lesson(
        school_class=school_class, teacher=teacher, start_time=time(10), end_time=time(11)
    )
    nxt.full_clean()


def test_lesson_other_day_allowed(factory):
    school_class, teacher = factory.school_class(), factory.teacher()
    factory.lesson(school_class=school_class, teacher=teacher)
    other = factory.lesson(school_class=school_class, teacher=teacher, day="TUESDAY")
    other.full_clean()


def test_lesson_does_not_clash_with_itself(factory):
    factory.lesson().full_clean()  # self is excluded from the overlap query


def test_student_capacity(factory):
    school_class = factory.school_class(capacity=1)
    first = factory.student(school_class=school_class)
    first.full_clean()  # re-validating a member of a full class is fine
    second = factory.student(school_class=school_class)  # bypassed clean()
    with pytest.raises(ValidationError) as exc:
        second.full_clean()
    assert "school_class" in exc.value.message_dict


def test_attendance_student_must_be_in_lesson_class(factory):
    student = factory.student()
    ok = Attendance(school=student.school, student=student, date=date(2026, 5, 4),
                    lesson=factory.lesson(school_class=student.school_class))  # fmt: skip
    ok.full_clean()
    bad = Attendance(
        school=student.school, student=student, date=date(2026, 5, 4), lesson=factory.lesson()
    )
    with pytest.raises(ValidationError):
        bad.full_clean()


def test_result_student_must_be_in_lesson_class(factory):
    student = factory.student()
    own = factory.exam(lesson=factory.lesson(school_class=student.school_class))
    Result(school=student.school, score=80, student=student, exam=own).full_clean()
    other = factory.exam()
    with pytest.raises(ValidationError):
        Result(school=student.school, score=80, student=student, exam=other).full_clean()
    with pytest.raises(ValidationError):  # clean() also reports "neither set"
        Result(school=student.school, score=80, student=student).full_clean()


def test_profile_role_must_match_user(make_user):
    student_user = make_user("student", username="s")
    teacher_user = make_user("teacher", username="t")
    parent_user = make_user("parent", username="p")
    with pytest.raises(ValidationError) as exc:
        Parent(user=teacher_user, phone="1", address="x").full_clean()
    assert "user" in exc.value.message_dict
    with pytest.raises(ValidationError):
        Teacher(user=student_user, address="x", blood_type="A+", sex="MALE",
                birthday=date(1980, 1, 1)).full_clean()  # fmt: skip
    with pytest.raises(ValidationError):
        Student(user=parent_user).full_clean()


def test_student_grade_comes_from_class(factory):
    student = factory.student()
    assert student.grade == student.school_class.grade
