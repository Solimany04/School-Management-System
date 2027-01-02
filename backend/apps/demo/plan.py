"""The demo data *plan*: pure Python, no database access.

Splitting "decide what to create" (here) from "write it to the database" (the command)
keeps the random part testable and lets `--reset` know exactly which rows are demo rows.
Everything random comes from one seeded `random.Random`, so the plan is the same every run.
"""

import random
from dataclasses import dataclass
from datetime import date, timedelta

from apps.tenancy.models import DEFAULT_WORKING_DAYS

FIRST_NAMES = [
    "Omar", "Layla", "Youssef", "Mariam", "Karim", "Nour", "Hassan", "Salma", "Tamer", "Dina",
    "Ahmed", "Hana", "Mostafa", "Rana", "Khaled", "Yara", "Ali", "Farah", "Ibrahim", "Mona",
]  # fmt: skip
LAST_NAMES = [
    "Hassan", "Mansour", "Farouk", "Saleh", "Nasser", "Adel", "Fouad", "Ghanem",
    "Habib", "Ismail", "Kamel", "Lotfy", "Magdy", "Naguib", "Othman",
]  # fmt: skip
SUBJECTS = [
    "Mathematics", "Science", "English", "History", "Geography",
    "Physics", "Chemistry", "Biology", "Computer Science", "Art",
]  # fmt: skip
BLOOD_TYPES = ["A+", "B+", "O+", "O-", "AB+"]
EXAM_KINDS = ["Quiz", "Midterm", "Final"]
ASSIGNMENT_KINDS = ["Homework", "Project", "Worksheet"]

# (title, description, days from today, school-wide?) -- class-scoped ones rotate over classes.
EVENTS = [
    ("Sports Day", "Annual sports day on the main field.", 3, True),
    ("Science Fair", "Students present their science projects.", 9, False),
    ("Parents Meeting", "Term progress meeting with parents.", 14, True),
    ("Art Exhibition", "Class art exhibition in the hall.", -4, False),
    ("Book Fair", "Book fair in the library.", 20, True),
    ("Field Trip", "Trip to the national museum.", 6, False),
    ("Charity Bake Sale", "Bake sale to support the school fund.", -9, True),
    ("Spelling Bee", "Class spelling competition.", 11, False),
]
ANNOUNCEMENTS = [
    ("Welcome back", "Welcome to the new term. Timetables are in the portal.", True),
    ("Uniform reminder", "Please wear the full school uniform every day.", True),
    ("Exam schedule", "The exam timetable for this month is now published.", False),
    ("Library hours", "The library now opens at 7:30 every morning.", True),
    ("Homework policy", "Homework is due at 17:00 on the due date.", False),
    ("Bus route change", "Route 3 will pick up ten minutes earlier.", True),
    ("Class photo day", "Class photos will be taken on Thursday.", False),
    ("Lost and found", "Items left behind are kept at the front office.", True),
]


@dataclass(frozen=True)
class Scale:
    """How much data to make. FULL mirrors the frontend mock data; SMALL keeps tests fast."""

    grades: int
    classes_per_grade: int
    subjects: int
    teachers: int
    parents: int
    students: int
    slots_per_day: int  # lessons per class per weekday
    attendance_weeks: int
    events: int
    announcements: int

    @property
    def classes(self) -> int:
        return self.grades * self.classes_per_grade


FULL = Scale(6, 2, 10, 15, 25, 50, 5, 4, 8, 8)
SMALL = Scale(2, 1, 4, 4, 3, 6, 2, 1, 3, 3)


@dataclass(frozen=True)
class Person:
    username: str
    first_name: str
    last_name: str
    email: str
    address: str
    phone: str
    blood_type: str = ""
    sex: str = ""
    birthday: date | None = None
    # teacher: subject name; student: class name; student: parent username
    subject: str = ""
    school_class: str = ""
    parent: str = ""


@dataclass(frozen=True)
class LessonPlan:
    school_class: str
    day: str
    hour: int
    subject: str
    teacher: str

    @property
    def name(self) -> str:
        return f"{self.subject} {self.school_class}"


@dataclass(frozen=True)
class WorkPlan:
    """An exam or an assignment, pinned to a lesson and a week relative to this week."""

    kind: str  # "exam" | "assignment"
    title: str
    lesson: LessonPlan
    week_offset: int


@dataclass
class Plan:
    scale: Scale
    admins: list[str]
    subjects: list[str]
    classes: list[tuple[str, int, int, str]]  # (name, grade level, capacity, supervisor username)
    teachers: list[Person]
    parents: list[Person]
    students: list[Person]
    lessons: list[LessonPlan]
    work: list[WorkPlan]
    events: list[tuple[str, str, int, str | None]]  # (title, description, days offset, class)
    announcements: list[tuple[str, str, int, str | None]]

    @property
    def usernames(self) -> list[str]:
        people = [*self.teachers, *self.parents, *self.students]
        return [*self.admins, *(p.username for p in people)]


def build_plan(scale: Scale, rng: random.Random, today: date) -> Plan:
    if scale.classes > scale.teachers:
        raise ValueError("Need at least as many teachers as classes (one teacher per slot each).")

    subjects = SUBJECTS[: scale.subjects]
    admins = ["admin1", "admin2"] if scale.teachers >= 15 else ["admin1"]

    teachers = []
    for k in range(scale.teachers):
        i = k + 1
        teachers.append(
            Person(
                username=f"teacher{i}",
                first_name=FIRST_NAMES[k % len(FIRST_NAMES)],
                last_name=LAST_NAMES[k % len(LAST_NAMES)],
                email=f"teacher{i}@example.com",
                address=f"{i} Corniche St, Cairo",
                phone=f"010-5550-{1000 + i}",
                blood_type=rng.choice(BLOOD_TYPES),
                sex="MALE" if i % 2 == 0 else "FEMALE",
                birthday=today - timedelta(days=365 * rng.randint(26, 55) + rng.randint(0, 364)),
                subject=subjects[k % len(subjects)],
            )
        )

    parents = []
    for k in range(scale.parents):
        i = k + 1
        parents.append(
            Person(
                username=f"parent{i}",
                first_name=FIRST_NAMES[(k + 3) % len(FIRST_NAMES)],
                last_name=LAST_NAMES[(k + 5) % len(LAST_NAMES)],
                email=f"parent{i}@example.com",
                address=f"{i} Nile Ave, Giza",
                phone=f"011-5550-{2000 + i}",
            )
        )

    # Classes: 1A 2A ... 6A 1B ... 6B. Order matters: siblings end up in different grades.
    letters = "ABCDEFGH"[: scale.classes_per_grade]
    class_keys = [(level, letter) for letter in letters for level in range(1, scale.grades + 1)]
    classes = [
        (f"{level}{letter}", level, 15 + (n % 4) * 2, teachers[n].username)
        for n, (level, letter) in enumerate(class_keys)
    ]
    grade_of = {name: level for name, level, _, _ in classes}

    students = []
    for k in range(scale.students):
        i = k + 1
        parent = parents[(k // 2) % len(parents)]  # two children per parent
        class_name = classes[k % len(classes)][0]
        age = 5 + grade_of[class_name]
        students.append(
            Person(
                username=f"student{i}",
                first_name=FIRST_NAMES[(k + 1) % len(FIRST_NAMES)],
                last_name=parent.last_name,  # siblings share the family name
                email=f"student{i}@example.com",
                address=parent.address,
                phone=f"012-5550-{3000 + i}",
                blood_type=rng.choice(BLOOD_TYPES),
                sex="MALE" if i % 2 == 0 else "FEMALE",
                birthday=today - timedelta(days=365 * age + rng.randint(0, 364)),
                school_class=class_name,
                parent=parent.username,
            )
        )

    # Timetable: for each (day, slot), class c gets teacher (slot_number + c) % T. Because
    # classes <= teachers, no teacher is used twice in one slot and no class twice: no overlaps.
    subject_of = {t.username: t.subject for t in teachers}
    lessons = []
    days = DEFAULT_WORKING_DAYS  # the demo school uses the default week
    for day_i, day in enumerate(days):
        for slot in range(scale.slots_per_day):
            for c, (class_name, *_rest) in enumerate(classes):
                teacher = teachers[(day_i * scale.slots_per_day + slot + c) % len(teachers)]
                lessons.append(
                    LessonPlan(
                        class_name, day, 8 + slot, subject_of[teacher.username], teacher.username
                    )
                )

    # Per class: 3 exams and 3 assignments on 6 different lessons; two of each already past.
    work = []
    for class_name, *_rest in classes:
        mine = [lesson for lesson in lessons if lesson.school_class == class_name]
        picked = rng.sample(mine, min(6, len(mine)))
        for kind, offsets, titles, group in (
            ("exam", (-3, -1, 1), EXAM_KINDS, picked[:3]),
            ("assignment", (-2, -1, 1), ASSIGNMENT_KINDS, picked[3:]),
        ):
            for lesson, offset, label in zip(group, offsets, titles, strict=False):
                work.append(WorkPlan(kind, f"{lesson.subject} {label}", lesson, offset))

    class_names = [c[0] for c in classes]
    events = []
    for n, (title, desc, offset, school_wide) in enumerate(EVENTS[: scale.events]):
        events.append(
            (title, desc, offset, None if school_wide else class_names[n % len(class_names)])
        )
    announcements = []
    for n, (title, desc, school_wide) in enumerate(ANNOUNCEMENTS[: scale.announcements]):
        announcements.append(
            (title, desc, -n, None if school_wide else class_names[n % len(class_names)])
        )

    return Plan(
        scale, admins, subjects, classes, teachers, parents, students,
        lessons, work, events, announcements,
    )  # fmt: skip
