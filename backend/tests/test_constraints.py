"""Every DB constraint must reject bad rows even when validation (clean) is bypassed."""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from django.db import IntegrityError, transaction

from apps.academics.models import Assignment, Attendance, Exam, Lesson, Result, SchoolClass
from apps.accounts.models import User
from apps.communication.models import Event
from apps.core.models import TimeStampedModel

T0 = datetime(2026, 5, 1, 9, tzinfo=UTC)


def expect_integrity_error(fn):
    with pytest.raises(IntegrityError), transaction.atomic():
        fn()


def test_class_capacity_must_be_positive(factory):
    expect_integrity_error(lambda: factory.school_class(capacity=0))


def test_lesson_end_must_be_after_start(factory):
    expect_integrity_error(lambda: factory.lesson(start_time=time(10), end_time=time(10)))
    expect_integrity_error(lambda: factory.lesson(start_time=time(11), end_time=time(10)))


def test_exam_end_must_be_after_start(factory):
    expect_integrity_error(lambda: factory.exam(start_time=T0, end_time=T0))


def test_assignment_due_not_before_start(factory):
    expect_integrity_error(lambda: factory.assignment(start_date=T0, due_date=T0 - timedelta(1)))
    factory.assignment(start_date=T0, due_date=T0)  # equal is allowed


def test_event_end_must_be_after_start(db):
    expect_integrity_error(
        lambda: Event.objects.create(title="x", description="x", start_time=T0, end_time=T0)
    )


def test_result_score_range(factory):
    student = factory.student()
    exam = factory.exam(lesson=factory.lesson(school_class=student.school_class))
    expect_integrity_error(lambda: Result.objects.create(score=101, exam=exam, student=student))


def test_result_needs_exactly_one_source(factory):
    student = factory.student()
    lesson = factory.lesson(school_class=student.school_class)
    exam, assignment = factory.exam(lesson=lesson), factory.assignment(lesson=lesson)
    expect_integrity_error(lambda: Result.objects.create(score=50, student=student))  # neither
    expect_integrity_error(  # both
        lambda: Result.objects.create(score=50, student=student, exam=exam, assignment=assignment)
    )
    Result.objects.create(score=50, student=student, exam=exam)  # one is fine
    Result.objects.create(score=50, student=student, assignment=assignment)


def test_result_unique_per_student_and_source(factory):
    student = factory.student()
    lesson = factory.lesson(school_class=student.school_class)
    exam, assignment = factory.exam(lesson=lesson), factory.assignment(lesson=lesson)
    Result.objects.create(score=50, student=student, exam=exam)
    Result.objects.create(score=50, student=student, assignment=assignment)
    expect_integrity_error(lambda: Result.objects.create(score=60, student=student, exam=exam))
    expect_integrity_error(
        lambda: Result.objects.create(score=60, student=student, assignment=assignment)
    )


def test_attendance_unique_per_student_lesson_date(factory):
    student = factory.student()
    lesson = factory.lesson(school_class=student.school_class)
    Attendance.objects.create(student=student, lesson=lesson, date=date(2026, 5, 4))
    Attendance.objects.create(student=student, lesson=lesson, date=date(2026, 5, 5))  # other day
    expect_integrity_error(
        lambda: Attendance.objects.create(student=student, lesson=lesson, date=date(2026, 5, 4))
    )


def test_simple_unique_fields(factory):
    grade = factory.grade(level=7)
    expect_integrity_error(lambda: factory.grade(level=7))
    factory.subject(name="Math")
    expect_integrity_error(lambda: factory.subject(name="Math"))
    factory.school_class(name="1A", grade=grade)
    expect_integrity_error(lambda: factory.school_class(name="1A", grade=grade))


def test_phone_unique_but_many_nulls_allowed(factory):
    factory.teacher(phone=None)
    factory.teacher(phone=None)  # NULLs never collide
    factory.teacher(phone="+201")
    expect_integrity_error(lambda: factory.teacher(phone="+201"))


def test_user_email_unique_only_when_set(make_user):
    make_user("student", username="a", email="")
    make_user("student", username="b", email="")  # blanks allowed repeatedly
    make_user("student", username="c", email="x@example.com")
    expect_integrity_error(lambda: make_user("student", username="d", email="x@example.com"))
    assert User.objects.count() == 3


def test_protect_on_delete(factory):
    student = factory.student()
    with pytest.raises(Exception, match="protected"):
        student.school_class.delete()
    with pytest.raises(Exception, match="protected"):
        student.parent.delete()


def test_deleting_supervisor_keeps_class(factory):
    teacher = factory.teacher()
    school_class = factory.school_class(supervisor=teacher)
    teacher.delete()
    school_class.refresh_from_db()
    assert school_class.supervisor is None


def test_models_have_timestamps(factory):
    assert issubclass(SchoolClass, TimeStampedModel)
    assert factory.lesson().created_at <= datetime.now(UTC)
    assert issubclass(Lesson, TimeStampedModel) and issubclass(Exam, TimeStampedModel)
    assert issubclass(Assignment, TimeStampedModel)
