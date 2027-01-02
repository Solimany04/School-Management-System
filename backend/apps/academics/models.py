from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.accounts.models import RoleKind
from apps.core.models import Weekday
from apps.core.querysets import ScopedQuerySet
from apps.tenancy.models import SchoolSettings, TenantModel


class SharedQuerySet(ScopedQuerySet):
    """Reference data every member of the school may read (grade levels, subject names)."""

    def for_user(self, ctx):
        return self.in_school(ctx)


def _class_filter(ctx, prefix):
    """Q for rows whose class (reached via `prefix`) the student/parent belongs to."""
    if ctx.kind == RoleKind.STUDENT:
        return Q(**{f"{prefix}students": ctx.user.pk})
    return Q(**{f"{prefix}students__parent": ctx.user.pk})


class LessonQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind in (RoleKind.ADMIN, RoleKind.TEACHER):
            return qs  # the timetable is not sensitive; teachers see every class's
        if ctx.kind in (RoleKind.STUDENT, RoleKind.PARENT):
            return qs.filter(_class_filter(ctx, "school_class__")).distinct()
        return qs.none()

    def taught_by(self, user):
        return self.filter(teacher=user.pk)


class LessonOwnedQuerySet(ScopedQuerySet):
    """Rows that hang off a lesson (exams, assignments, attendance).

    Teachers see only their own lessons' rows; students/parents only their class's.
    `lesson_path` is how to reach the lesson from this model.
    """

    lesson_path = "lesson__"

    def for_user(self, ctx):
        qs = self.in_school(ctx)
        p = self.lesson_path
        if ctx.kind == RoleKind.ADMIN:
            return qs
        if ctx.kind == RoleKind.TEACHER:
            return qs.filter(**{f"{p}teacher": ctx.user.pk})
        if ctx.kind in (RoleKind.STUDENT, RoleKind.PARENT):
            return qs.filter(_class_filter(ctx, f"{p}school_class__")).distinct()
        return qs.none()


class ResultQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind == RoleKind.ADMIN:
            return qs
        if ctx.kind == RoleKind.TEACHER:
            return qs.filter(
                Q(exam__lesson__teacher=ctx.user.pk) | Q(assignment__lesson__teacher=ctx.user.pk)
            )
        if ctx.kind == RoleKind.STUDENT:
            return qs.filter(student=ctx.user.pk)
        if ctx.kind == RoleKind.PARENT:
            return qs.filter(student__parent=ctx.user.pk)
        return qs.none()


class AttendanceQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind == RoleKind.ADMIN:
            return qs
        if ctx.kind == RoleKind.TEACHER:
            return qs.filter(lesson__teacher=ctx.user.pk)
        if ctx.kind == RoleKind.STUDENT:
            return qs.filter(student=ctx.user.pk)
        if ctx.kind == RoleKind.PARENT:
            return qs.filter(student__parent=ctx.user.pk)
        return qs.none()


class SchoolClassQuerySet(ScopedQuerySet):
    def for_user(self, ctx):
        qs = self.in_school(ctx)
        if ctx.kind in (RoleKind.ADMIN, RoleKind.TEACHER):
            return qs
        if ctx.kind == RoleKind.STUDENT:
            return qs.filter(students=ctx.user.pk)  # profile pk == user pk
        if ctx.kind == RoleKind.PARENT:
            # A parent with two children in one class must not see it twice.
            return qs.filter(students__parent=ctx.user.pk).distinct()
        return qs.none()


class Grade(TenantModel):
    level = models.PositiveSmallIntegerField()

    objects = SharedQuerySet.as_manager()

    class Meta:
        ordering = ["level"]
        # Unique PER SCHOOL: two schools may both have a grade 1.
        constraints = [
            models.UniqueConstraint(
                fields=["school", "level"], name="grade_unique_level_per_school"
            )
        ]

    def __str__(self):
        return f"Grade {self.level}"


class Subject(TenantModel):
    name = models.CharField(max_length=100)

    objects = SharedQuerySet.as_manager()

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "name"], name="subject_unique_name_per_school"
            )
        ]

    def __str__(self):
        return self.name


class SchoolClass(TenantModel):
    # Named SchoolClass because `class` is a Python keyword.
    name = models.CharField(max_length=50)
    capacity = models.PositiveSmallIntegerField()
    supervisor = models.ForeignKey(
        "people.Teacher", null=True, blank=True, on_delete=models.SET_NULL, related_name="classes"
    )
    grade = models.ForeignKey(Grade, on_delete=models.PROTECT, related_name="classes")

    objects = SchoolClassQuerySet.as_manager()

    class Meta:
        verbose_name = "class"
        verbose_name_plural = "classes"
        ordering = ["name"]
        # Meta.constraints are enforced by the database itself (the last line of defence).
        constraints = [
            models.CheckConstraint(condition=Q(capacity__gt=0), name="class_capacity_positive"),
            models.UniqueConstraint(fields=["school", "name"], name="class_unique_name_per_school"),
        ]

    def __str__(self):
        return self.name


class Lesson(TenantModel):
    """A weekly timetable slot (day + time of day), not a single dated event."""

    name = models.CharField(max_length=100)
    day = models.CharField(max_length=9, choices=Weekday)
    start_time = models.TimeField()
    end_time = models.TimeField()
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="lessons")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="lessons")
    teacher = models.ForeignKey("people.Teacher", on_delete=models.PROTECT, related_name="lessons")

    objects = LessonQuerySet.as_manager()

    class Meta:
        ordering = ["day", "start_time"]
        constraints = [
            # Q objects describe SQL conditions; F("x") refers to another column.
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="lesson_end_after_start"
            ),
        ]

    def clean(self):
        super().clean()
        if not (self.day and self.start_time and self.end_time):
            return  # field errors are reported elsewhere
        if self.school_id:
            self._check_school_week()
        # Two slots overlap when each starts before the other ends.
        overlapping = Lesson.objects.filter(
            day=self.day, start_time__lt=self.end_time, end_time__gt=self.start_time
        ).exclude(pk=self.pk)
        if (
            self.school_class_id
            and overlapping.filter(school_class_id=self.school_class_id).exists()
        ):
            raise ValidationError({"school_class": "This class already has a lesson at that time."})
        if self.teacher_id and overlapping.filter(teacher_id=self.teacher_id).exists():
            raise ValidationError({"teacher": "This teacher already has a lesson at that time."})

    def _check_school_week(self):
        """The lesson must fall on a working day and inside the school's hours.

        This runs only when a lesson is validated. A school that drops a working day or
        shortens its day keeps the existing lessons, which show as before; editing one
        forces a valid day and time.
        """
        school = SchoolSettings.for_school(self.school_id)
        errors = {}
        if self.day not in school.working_days:
            errors["day"] = "This school does not work on that day."
        opens, closes = school.day_starts_at, school.day_ends_at
        message = f"Lessons must be within school hours ({opens:%H:%M}-{closes:%H:%M})."
        if self.start_time < opens:
            errors["start_time"] = message
        if self.end_time > closes:
            errors["end_time"] = message
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.name} ({self.school_class})"


class Exam(TenantModel):
    title = models.CharField(max_length=200)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="exams")

    objects = LessonOwnedQuerySet.as_manager()

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="exam_end_after_start"
            ),
        ]

    def __str__(self):
        return self.title


class Assignment(TenantModel):
    title = models.CharField(max_length=200)
    start_date = models.DateTimeField()
    due_date = models.DateTimeField()
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="assignments")

    objects = LessonOwnedQuerySet.as_manager()

    class Meta:
        ordering = ["due_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(due_date__gte=F("start_date")), name="assignment_due_not_before_start"
            ),
        ]

    def __str__(self):
        return self.title


class Result(TenantModel):
    score = models.PositiveSmallIntegerField()
    exam = models.ForeignKey(
        Exam, null=True, blank=True, on_delete=models.CASCADE, related_name="results"
    )
    assignment = models.ForeignKey(
        Assignment, null=True, blank=True, on_delete=models.CASCADE, related_name="results"
    )
    student = models.ForeignKey("people.Student", on_delete=models.CASCADE, related_name="results")

    objects = ResultQuerySet.as_manager()

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=Q(score__gte=0, score__lte=100), name="result_score_0_100"
            ),
            # Exactly one of exam/assignment: (exam set AND assignment empty) OR the reverse.
            # The tutorial allowed both or neither.
            models.CheckConstraint(
                condition=(
                    Q(exam__isnull=False, assignment__isnull=True)
                    | Q(exam__isnull=True, assignment__isnull=False)
                ),
                name="result_exactly_one_source",
            ),
            # Conditional unique: one result per student per exam / per assignment.
            models.UniqueConstraint(
                fields=["student", "exam"],
                condition=Q(exam__isnull=False),
                name="result_unique_student_exam",
            ),
            models.UniqueConstraint(
                fields=["student", "assignment"],
                condition=Q(assignment__isnull=False),
                name="result_unique_student_assignment",
            ),
        ]

    def clean(self):
        super().clean()
        if bool(self.exam_id) == bool(self.assignment_id):
            raise ValidationError("Set exactly one of exam or assignment.")
        source = self.exam or self.assignment
        if self.student_id and source.lesson.school_class_id != self.student.school_class_id:
            raise ValidationError({"student": "The student is not in this lesson's class."})

    def __str__(self):
        return f"{self.student}: {self.score}"


class Attendance(TenantModel):
    date = models.DateField()
    present = models.BooleanField(default=False)
    student = models.ForeignKey(
        "people.Student", on_delete=models.CASCADE, related_name="attendances"
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attendances")

    objects = AttendanceQuerySet.as_manager()

    class Meta:
        ordering = ["-date"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "lesson", "date"], name="attendance_unique_student_lesson_date"
            ),
        ]
        verbose_name_plural = "attendance"

    def clean(self):
        super().clean()
        if (
            self.student_id
            and self.lesson_id
            and self.student.school_class_id != self.lesson.school_class_id
        ):
            raise ValidationError({"student": "The student is not in this lesson's class."})

    def __str__(self):
        return f"{self.student} {self.date}"
