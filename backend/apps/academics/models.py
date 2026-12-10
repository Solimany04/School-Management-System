from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.accounts.models import Role
from apps.core.models import TimeStampedModel, Weekday
from apps.core.querysets import ScopedQuerySet


class SharedQuerySet(ScopedQuerySet):
    """Reference data every signed-in user may read (grade levels, subject names)."""

    def for_user(self, user):
        return self


class SchoolClassQuerySet(ScopedQuerySet):
    def for_user(self, user):
        if user.role in (Role.ADMIN, Role.TEACHER):
            return self
        if user.role == Role.STUDENT:
            return self.filter(students=user.pk)  # profile pk == user pk
        if user.role == Role.PARENT:
            # A parent with two children in one class must not see it twice.
            return self.filter(students__parent=user.pk).distinct()
        return self.none()


class Grade(TimeStampedModel):
    level = models.PositiveSmallIntegerField(unique=True)

    objects = SharedQuerySet.as_manager()

    class Meta:
        ordering = ["level"]

    def __str__(self):
        return f"Grade {self.level}"


class Subject(TimeStampedModel):
    name = models.CharField(max_length=100, unique=True)

    objects = SharedQuerySet.as_manager()

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SchoolClass(TimeStampedModel):
    # Named SchoolClass because `class` is a Python keyword.
    name = models.CharField(max_length=50, unique=True)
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
        ]

    def __str__(self):
        return self.name


class Lesson(TimeStampedModel):
    """A weekly timetable slot (day + time of day), not a single dated event."""

    name = models.CharField(max_length=100)
    day = models.CharField(max_length=9, choices=Weekday)
    start_time = models.TimeField()
    end_time = models.TimeField()
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="lessons")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="lessons")
    teacher = models.ForeignKey("people.Teacher", on_delete=models.PROTECT, related_name="lessons")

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

    def __str__(self):
        return f"{self.name} ({self.school_class})"


class Exam(TimeStampedModel):
    title = models.CharField(max_length=200)
    start_time = models.DateTimeField()
    end_time = models.DateTimeField()
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="exams")

    class Meta:
        ordering = ["start_time"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="exam_end_after_start"
            ),
        ]

    def __str__(self):
        return self.title


class Assignment(TimeStampedModel):
    title = models.CharField(max_length=200)
    start_date = models.DateTimeField()
    due_date = models.DateTimeField()
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="assignments")

    class Meta:
        ordering = ["due_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(due_date__gte=F("start_date")), name="assignment_due_not_before_start"
            ),
        ]

    def __str__(self):
        return self.title


class Result(TimeStampedModel):
    score = models.PositiveSmallIntegerField()
    exam = models.ForeignKey(
        Exam, null=True, blank=True, on_delete=models.CASCADE, related_name="results"
    )
    assignment = models.ForeignKey(
        Assignment, null=True, blank=True, on_delete=models.CASCADE, related_name="results"
    )
    student = models.ForeignKey("people.Student", on_delete=models.CASCADE, related_name="results")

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


class Attendance(TimeStampedModel):
    date = models.DateField()
    present = models.BooleanField(default=False)
    student = models.ForeignKey(
        "people.Student", on_delete=models.CASCADE, related_name="attendances"
    )
    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attendances")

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
