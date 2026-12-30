"""The demo data *plan*: pure Python, no database access.

Splitting "decide what to create" (here) from "write it to the database" (the command)
keeps the random part testable and lets `--reset` know exactly which rows are demo rows.
Everything random comes from one seeded `random.Random`, so the plan is the same every run.
"""

import random
from dataclasses import dataclass, replace
from datetime import date, time, timedelta

from apps.tenancy.models import (
    DEFAULT_DAY_ENDS_AT,
    DEFAULT_DAY_STARTS_AT,
    DEFAULT_WORKING_DAYS,
)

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
class SchoolSpec:
    """One demo school and the settings the seed (and `--wipe`) gives it."""

    slug: str
    name: str
    contract_branding: dict[str, str]  # set by the contract
    current_branding: dict[str, str]  # what the school shows now
    working_days: tuple[str, ...]
    day_starts_at: time
    day_ends_at: time
    first_lesson_hour: int


SCHOOL_A = SchoolSpec(
    slug="demo-a",
    name="Demo School A",
    contract_branding={"primaryColor": "#1d4ed8", "accentColor": "#f59e0b", "logoText": "DSA"},
    current_branding={"primaryColor": "#1d4ed8", "accentColor": "#38bdf8", "logoText": "School A"},
    working_days=DEFAULT_WORKING_DAYS,
    day_starts_at=DEFAULT_DAY_STARTS_AT,
    day_ends_at=DEFAULT_DAY_ENDS_AT,
    first_lesson_hour=8,
)
SCHOOL_B = SchoolSpec(
    slug="demo-b",
    name="Demo School B",
    contract_branding={"primaryColor": "#047857", "accentColor": "#db2777", "logoText": "DSB"},
    current_branding={"primaryColor": "#047857", "accentColor": "#f97316", "logoText": "School B"},
    working_days=("MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY", "FRIDAY"),
    day_starts_at=time(8, 0),
    day_ends_at=time(15, 0),
    # Afternoons: School A's last lesson ends at 13:00, so the shared teacher is never
    # in two schools at once.
    first_lesson_hour=13,
)

# Runs the whole service, belongs to no school.
PLATFORM_ADMIN = "platform1"

B_EVENTS = [
    ("School B Open Day", "Families are welcome to visit.", 5, True),
    ("School B Art Show", "Class art show.", 12, False),
]
B_ANNOUNCEMENTS = [
    ("School B welcome", "Welcome to Demo School B.", True),
    ("School B pickup time", "Pickup is at 15:00, Monday to Friday.", False),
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

# School B stays small. Teachers and parents include the two people shared with School A.
FULL_B = Scale(1, 1, 3, 3, 4, 8, 2, 4, 2, 2)
SMALL_B = Scale(1, 1, 2, 2, 2, 2, 2, 1, 2, 2)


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
    school: SchoolSpec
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
    admins = ["admin1"]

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

    lessons = _timetable(SCHOOL_A, scale, classes, teachers)

    return Plan(
        SCHOOL_A, scale, admins, subjects, classes, teachers, parents, students,
        lessons, _work(classes, lessons, rng),
        _events(EVENTS[: scale.events], classes),
        _announcements(ANNOUNCEMENTS[: scale.announcements], classes),
    )  # fmt: skip


def build_school_b_plan(a: Plan, rng: random.Random, today: date) -> Plan:
    """School B. Its first teacher and first parent are School A's first teacher and parent:
    the same usernames, so the seed adds a second membership instead of a second account."""
    scale = SMALL_B if a.scale == SMALL else FULL_B
    subjects = ["Mathematics", "English", "Art"][: scale.subjects]

    teachers = [replace(a.teachers[0], subject=subjects[0])]
    for i in range(1, scale.teachers):
        teachers.append(
            Person(
                username=f"teacher-b{i}",
                first_name=FIRST_NAMES[(i + 9) % len(FIRST_NAMES)],
                last_name=LAST_NAMES[(i + 7) % len(LAST_NAMES)],
                email=f"teacher-b{i}@example.com",
                address=f"{i} Tahrir Sq, Cairo",
                phone=f"010-5551-{1000 + i}",
                blood_type=rng.choice(BLOOD_TYPES),
                sex="MALE" if i % 2 == 0 else "FEMALE",
                birthday=today - timedelta(days=365 * rng.randint(26, 55) + rng.randint(0, 364)),
                subject=subjects[i % len(subjects)],
            )
        )

    parents = [a.parents[0]]
    for i in range(1, scale.parents):
        parents.append(
            Person(
                username=f"parent-b{i}",
                first_name=FIRST_NAMES[(i + 12) % len(FIRST_NAMES)],
                last_name=LAST_NAMES[(i + 9) % len(LAST_NAMES)],
                email=f"parent-b{i}@example.com",
                address=f"{i} Pyramids Rd, Giza",
                phone=f"011-5551-{2000 + i}",
            )
        )

    classes = [("1A", 1, 20, teachers[0].username)]
    students = []
    for k in range(scale.students):
        i = k + 1
        parent = parents[k % len(parents)]  # student-b1 is the shared parent's child
        students.append(
            Person(
                username=f"student-b{i}",
                first_name=FIRST_NAMES[(k + 11) % len(FIRST_NAMES)],
                last_name=parent.last_name,
                email=f"student-b{i}@example.com",
                address=parent.address,
                phone=f"012-5551-{3000 + i}",
                blood_type=rng.choice(BLOOD_TYPES),
                sex="MALE" if i % 2 == 0 else "FEMALE",
                birthday=today - timedelta(days=365 * 6 + rng.randint(0, 364)),
                school_class=classes[0][0],
                parent=parent.username,
            )
        )

    lessons = _timetable(SCHOOL_B, scale, classes, teachers)
    return Plan(
        SCHOOL_B, scale, ["admin2"], subjects, classes, teachers, parents, students,
        lessons, _work(classes, lessons, rng),
        _events(B_EVENTS[: scale.events], classes),
        _announcements(B_ANNOUNCEMENTS[: scale.announcements], classes),
    )  # fmt: skip


def _timetable(school: SchoolSpec, scale: Scale, classes, teachers) -> list[LessonPlan]:
    # For each (day, slot), class c gets teacher (slot_number + c) % T. Because
    # classes <= teachers, no teacher is used twice in one slot and no class twice: no overlaps.
    subject_of = {t.username: t.subject for t in teachers}
    lessons = []
    for day_i, day in enumerate(school.working_days):
        for slot in range(scale.slots_per_day):
            for c, (class_name, *_rest) in enumerate(classes):
                teacher = teachers[(day_i * scale.slots_per_day + slot + c) % len(teachers)]
                hour = school.first_lesson_hour + slot
                lessons.append(
                    LessonPlan(
                        class_name, day, hour, subject_of[teacher.username], teacher.username
                    )
                )
    return lessons


def _work(classes, lessons: list[LessonPlan], rng: random.Random) -> list[WorkPlan]:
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
    return work


def _events(items, classes) -> list[tuple[str, str, int, str | None]]:
    """School-wide events have no class; the others rotate over the classes."""
    names = [c[0] for c in classes]
    return [
        (title, desc, offset, None if school_wide else names[n % len(names)])
        for n, (title, desc, offset, school_wide) in enumerate(items)
    ]


def _announcements(items, classes) -> list[tuple[str, str, int, str | None]]:
    names = [c[0] for c in classes]
    return [
        (title, desc, -n, None if school_wide else names[n % len(names)])
        for n, (title, desc, school_wide) in enumerate(items)
    ]
