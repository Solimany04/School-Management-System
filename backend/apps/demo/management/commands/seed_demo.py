"""`python manage.py seed_demo`: fill the database with realistic, repeatable demo data.

Why a separate `apps.demo` app: seeding depends on *every* domain app (people, academics,
communication), while `apps.core` is the dependency-free base they all import. Putting the
command in core would create a cycle. An app with no models is fine in Django; it is only
registered so that `manage.py` discovers `management/commands/`.

How it behaves:
- Deterministic: one `random.Random(42)`; dates are relative to today.
- Idempotent: every row is looked up first (by username, name, title...), so a second run
  creates nothing new (except attendance for days that have passed since the last run).
- One transaction: if anything fails, nothing is written.
"""

import os
import random
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.academics.models import (
    Assignment,
    Attendance,
    Exam,
    Grade,
    Lesson,
    Result,
    SchoolClass,
    Subject,
)
from apps.accounts.models import User
from apps.communication.models import Announcement, Event
from apps.core.models import Weekday, school_weekday, week_start
from apps.demo.plan import FULL, SMALL, Plan, build_plan
from apps.people.models import Parent, Student, Teacher
from apps.people.services import add_membership, create_parent, create_student, create_teacher
from apps.tenancy.models import (
    DEFAULT_DAY_ENDS_AT,
    DEFAULT_DAY_STARTS_AT,
    Membership,
    School,
    SchoolSettings,
    default_working_days,
)
from apps.tenancy.services import create_school

SCHOOL_SLUG = "demo-a"
SCHOOL_NAME = {"en": "Demo School A"}
DEFAULT_PASSWORD = "demo12345"  # only ever used when DEBUG is on
LOGINS = [
    ("admin1", "admin"),
    ("teacher1", "teacher"),
    ("student1", "student"),
    ("parent1", "parent"),
]
MODELS = [
    User, Membership, Grade, Subject, SchoolClass, Teacher, Parent, Student, Lesson,
    Exam, Assignment, Result, Attendance, Event, Announcement,
]  # fmt: skip
WEEKDAY_INDEX = {d.value: i for i, d in enumerate(Weekday)}


class Command(BaseCommand):
    help = "Create (or top up) deterministic demo data: one login per role plus a full school."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true", help="Delete the demo data first.")
        parser.add_argument(
            "--yes-really",
            action="store_true",
            help="Allow --reset / --wipe when DEBUG is off (e.g. against the deployed database).",
        )
        parser.add_argument(
            "--wipe",
            action="store_true",
            help="Delete ALL school data and every account except non-demo superusers first. "
            "For the public demo database only (the nightly demo reset uses it).",
        )
        parser.add_argument("--small", action="store_true", help="Tiny dataset (used by tests).")

    def handle(self, *args, **options):
        password = self._demo_password()
        destructive = options["reset"] or options["wipe"]
        if destructive and not (settings.DEBUG or options["yes_really"]):
            raise CommandError("--reset/--wipe delete data. They need DEBUG=True or --yes-really.")

        scale = SMALL if options["small"] else FULL
        today = timezone.localdate()
        plan = build_plan(scale, random.Random(42), today)
        before = {m: m.objects.count() for m in MODELS}

        # atomic(): all-or-nothing. A failure halfway rolls back everything below.
        with transaction.atomic():
            # Get-or-create: --reset/--wipe delete school CONTENT but keep the School row itself.
            self.school = School.objects.filter(slug=SCHOOL_SLUG).first() or create_school(
                slug=SCHOOL_SLUG, name=SCHOOL_NAME
            )
            if options["wipe"]:
                self._wipe(plan)
            elif options["reset"]:
                self._reset(plan)
            self._seed(plan, password, today)
        self._summary(before, password)

    # ---- settings -------------------------------------------------------------------------

    def _demo_password(self) -> str:
        password = os.environ.get("DEMO_PASSWORD")
        if password:
            return password
        if settings.DEBUG:
            return DEFAULT_PASSWORD
        raise CommandError("Set DEMO_PASSWORD (the default password is only allowed in DEBUG).")

    # ---- reset ----------------------------------------------------------------------------

    def _reset(self, plan: Plan) -> None:
        """Delete only rows named in the plan. Order matters: PROTECT blocks deleting a parent
        or class while students exist, and a teacher while lessons exist."""
        # Deleting a User also deletes their memberships (CASCADE); School and Role rows stay.
        users = User.objects.filter
        users(username__in=[p.username for p in plan.students]).delete()  # cascades profiles
        users(username__in=[p.username for p in plan.parents]).delete()
        # Deleting classes cascades lessons, exams, assignments, results, attendance, events.
        mine = {"school": self.school}  # only this school's rows (other schools may share names)
        SchoolClass.objects.filter(name__in=[c[0] for c in plan.classes], **mine).delete()
        users(username__in=[p.username for p in plan.teachers]).delete()
        users(username__in=plan.admins).delete()
        Subject.objects.filter(name__in=plan.subjects, **mine).delete()
        levels = range(1, plan.scale.grades + 1)
        Grade.objects.filter(level__in=levels, classes__isnull=True, **mine).delete()
        Event.objects.filter(
            title__in=[e[0] for e in plan.events], school_class=None, **mine
        ).delete()
        Announcement.objects.filter(
            title__in=[a[0] for a in plan.announcements], school_class=None, **mine
        ).delete()

    def _wipe(self, plan: Plan) -> None:
        """Delete everything visitors could have added or changed on the public demo.

        `--reset` only removes rows the plan names, so a student a visitor added to a demo class
        (PROTECT) or a renamed class would survive or even block it. On the demo database
        everything is demo data, so delete it all. Superusers that are not demo logins (the
        owner's own account) are kept. Order: students and parents before classes (PROTECT),
        classes before teachers (lessons), then the rest.
        """
        school = self.school
        # A visitor may have changed the week or the hours; the seeded timetable needs the
        # defaults back.
        SchoolSettings.objects.filter(school=school).update(
            working_days=default_working_days(),
            day_starts_at=DEFAULT_DAY_STARTS_AT,
            day_ends_at=DEFAULT_DAY_ENDS_AT,
        )
        students = User.objects.filter(pk__in=Student.objects.filter(school=school).values("pk"))
        students.delete()  # cascades profiles, results, attendance, memberships
        # After their children (PROTECT); a parent whose children are in another school stays.
        User.objects.filter(memberships__school=school, memberships__role__code="guardian").exclude(
            pk__in=Student.objects.values("parent")
        ).delete()
        SchoolClass.objects.filter(school=school).delete()  # cascades lessons, exams, ...
        Event.objects.filter(school=school).delete()
        Announcement.objects.filter(school=school).delete()
        # Everyone else who belongs to this school (teachers, demo admins, ...) goes, except
        # superusers that are not demo logins (the owner), platform admins, and people who
        # also belong to another school.
        keep = User.objects.filter(is_superuser=True).exclude(username__in=plan.admins)
        elsewhere = Membership.objects.exclude(school=school).values("user")
        User.objects.filter(memberships__school=school).exclude(pk__in=keep).exclude(
            is_platform_admin=True
        ).exclude(pk__in=elsewhere).delete()
        Subject.objects.filter(school=school).delete()
        Grade.objects.filter(school=school).delete()

    # ---- seed -----------------------------------------------------------------------------

    def _seed(self, plan: Plan, password: str, today: date) -> None:
        rng = random.Random(1042)  # for results/attendance, drawn after the plan's own rng
        self._admins(plan)
        subjects = self._subjects_grades_classes(plan)
        self._people(plan, subjects)
        self._top_up_memberships(plan)
        self._lessons(plan, subjects)
        self._work_and_results(plan, today, rng)
        self._attendance(plan, today, rng)
        self._communication(plan, today)
        # Hash the password ONCE. PBKDF2 takes ~0.2 s per hash, so hashing per user would add
        # ~20 s. People are created with an unusable password, then all get this one hash.
        # (Also means re-running with a new DEMO_PASSWORD updates the demo logins.)
        User.objects.filter(username__in=plan.usernames).update(password=make_password(password))

    def _admins(self, plan: Plan) -> None:
        for username in plan.admins:
            user = User.objects.filter(username=username).first()
            if user is None:
                # Superuser so the demo admin can also open the Django admin site.
                user = User.objects.create_superuser(
                    username, f"{username}@example.com", password=None
                )
            self._ensure_membership(user, "manager")

    def _ensure_membership(self, user: User, role_code: str) -> None:
        """Make sure `user` is an active member of the demo school with that default role.

        Newly created people already got theirs from the services; this tops up people from
        an earlier run (for example demo users that existed before memberships did).
        """
        has = Membership.objects.filter(
            user=user, school=self.school, role__code=role_code, is_active=True
        )
        if not has.exists():
            add_membership(user, self.school, role_code)

    def _subjects_grades_classes(self, plan: Plan) -> dict:
        # get_or_create returns (object, created). Small tables: full_clean() each new row.
        for name in plan.subjects:
            self._get_or_create(Subject, name=name)
        grades = {}
        for level in range(1, plan.scale.grades + 1):
            grades[level], _ = self._get_or_create(Grade, level=level)
        self._classes = {}  # supervisors are set after teachers exist
        for name, level, capacity, _supervisor in plan.classes:
            self._classes[name], _ = self._get_or_create(
                SchoolClass, name=name, defaults={"capacity": capacity, "grade": grades[level]}
            )
        subjects = Subject.objects.filter(name__in=plan.subjects, school=self.school)
        return {s.name: s for s in subjects}

    def _get_or_create(self, model, defaults=None, **lookup):
        lookup = {"school": self.school, **lookup}  # every row it makes belongs to the demo school
        obj = model.objects.filter(**lookup).first()
        if obj:
            return obj, False
        obj = model(**lookup, **(defaults or {}))
        obj.full_clean()
        obj.save()
        return obj, True

    def _people(self, plan: Plan, subjects: dict) -> None:
        """Use the people services so User + profile are created together and validated."""
        existing = set(
            User.objects.filter(username__in=plan.usernames).values_list("username", flat=True)
        )
        # password=None: unusable for now; the real hash is applied in one UPDATE later.
        common = {"password": None}
        for p in plan.parents:
            if p.username not in existing:
                create_parent(
                    school=self.school, username=p.username,
                    first_name=p.first_name, last_name=p.last_name,
                    email=p.email, phone=p.phone, address=p.address, **common,
                )  # fmt: skip
        for p in plan.teachers:
            if p.username not in existing:
                create_teacher(
                    school=self.school, username=p.username,
                    first_name=p.first_name, last_name=p.last_name,
                    email=p.email, phone=p.phone, address=p.address, blood_type=p.blood_type,
                    sex=p.sex, birthday=p.birthday, subject_ids=[subjects[p.subject].pk], **common,
                )  # fmt: skip
        # Supervisors need teachers to exist first.
        teacher_pk = dict(
            User.objects.filter(username__in=[t.username for t in plan.teachers]).values_list(
                "username", "pk"
            )
        )
        for name, _level, _cap, supervisor in plan.classes:
            school_class = self._classes[name]
            if school_class.supervisor_id is None:
                school_class.supervisor_id = teacher_pk[supervisor]
                school_class.save(update_fields=["supervisor", "updated_at"])
        parent_pk = dict(
            User.objects.filter(username__in=[p.username for p in plan.parents]).values_list(
                "username", "pk"
            )
        )
        for p in plan.students:
            if p.username not in existing:
                create_student(
                    school=self.school, username=p.username,
                    first_name=p.first_name, last_name=p.last_name,
                    email=p.email, phone=p.phone, address=p.address, blood_type=p.blood_type,
                    sex=p.sex, birthday=p.birthday, parent_id=parent_pk[p.parent],
                    class_id=self._classes[p.school_class].pk, **common,
                )  # fmt: skip

    def _top_up_memberships(self, plan: Plan) -> None:
        groups = [
            ("teacher", [p.username for p in plan.teachers]),
            ("guardian", [p.username for p in plan.parents]),
            ("student", [p.username for p in plan.students]),
        ]
        for code, usernames in groups:
            # One query for who already has it, so a full seed does not ask once per person.
            have = Membership.objects.filter(
                school=self.school, role__code=code, is_active=True, user__username__in=usernames
            ).values("user__username")
            for user in User.objects.filter(username__in=usernames).exclude(username__in=have):
                add_membership(user, self.school, code)

    def _lessons(self, plan: Plan, subjects: dict) -> None:
        teachers = {
            u.username: u.pk
            for u in User.objects.filter(username__in=[t.username for t in plan.teachers])
        }
        # Keep a Python view of every existing slot so we can check overlaps without a query
        # per lesson (Lesson.clean() would do 2 queries each; slow against a remote database).
        busy: dict[tuple, list[tuple[time, time]]] = {}
        existing = set()
        for lesson in Lesson.objects.filter(school=self.school):
            existing.add((lesson.school_class_id, lesson.day, lesson.start_time))
            for key in (("c", lesson.school_class_id), ("t", lesson.teacher_id)):
                busy.setdefault((*key, lesson.day), []).append((lesson.start_time, lesson.end_time))

        new = []
        for lp in plan.lessons:
            school_class = self._classes[lp.school_class]
            start, end = time(lp.hour), time(lp.hour + 1)
            if (school_class.pk, lp.day, start) in existing:
                continue
            for key in (("c", school_class.pk), ("t", teachers[lp.teacher])):
                slots = busy.setdefault((*key, lp.day), [])
                if any(s < end and e > start for s, e in slots):  # same rule as Lesson.clean()
                    raise CommandError(f"Timetable overlap for {lp} (is non-demo data in the way?)")
                slots.append((start, end))
            new.append(
                Lesson(
                    school=self.school,
                    name=lp.name,
                    day=lp.day,
                    start_time=start,
                    end_time=end,
                    subject=subjects[lp.subject],
                    school_class=school_class,
                    teacher_id=teachers[lp.teacher],
                )  # fmt: skip
            )
        # bulk_create = one INSERT for many rows; skips save()/validation, hence the checks above.
        Lesson.objects.bulk_create(new, batch_size=500)

    def _lesson_for(self, lp) -> Lesson:
        return self._lesson_cache[(lp.school_class, lp.day, time(lp.hour))]

    def _work_and_results(self, plan: Plan, today: date, rng: random.Random) -> None:
        self._lesson_cache = {
            (lesson.school_class.name, lesson.day, lesson.start_time): lesson
            for lesson in Lesson.objects.filter(school=self.school).select_related("school_class")
        }
        sunday = week_start(today)
        for w in plan.work:
            lesson = self._lesson_for(w.lesson)
            day = sunday + timedelta(weeks=w.week_offset, days=WEEKDAY_INDEX[w.lesson.day])
            at = lambda d, hour: timezone.make_aware(datetime.combine(d, time(hour)))  # noqa: E731
            if w.kind == "exam":
                start = at(day, w.lesson.hour)
                self._get_or_create(
                    Exam, lesson=lesson, title=w.title,
                    defaults={"start_time": start, "end_time": start + timedelta(hours=1)},
                )  # fmt: skip
            else:
                # Due at 17:00 on the lesson day; handed out a week earlier.
                self._get_or_create(
                    Assignment, lesson=lesson, title=w.title,
                    defaults={
                        "start_date": at(day - timedelta(days=7), 8),
                        "due_date": at(day, 17),
                    },
                )  # fmt: skip

        # Results only for work that is already over, for every student of the lesson's class.
        now = timezone.now()
        students_by_class: dict[int, list[Student]] = {}
        for s in Student.objects.filter(school=self.school).order_by("pk"):
            students_by_class.setdefault(s.school_class_id, []).append(s)
        rows = []
        exams = (
            Exam.objects.filter(school=self.school, end_time__lt=now)
            .select_related("lesson")
            .order_by("pk")
        )
        for exam in exams:
            for s in students_by_class.get(exam.lesson.school_class_id, []):
                rows.append(
                    Result(school=self.school, score=self._score(rng), exam=exam, student=s)
                )
        assignments = Assignment.objects.filter(
            school=self.school, due_date__lt=now
        ).select_related("lesson")
        for assignment in assignments.order_by("pk"):
            for s in students_by_class.get(assignment.lesson.school_class_id, []):
                rows.append(
                    Result(
                        school=self.school, score=self._score(rng), assignment=assignment, student=s
                    )
                )
        # ignore_conflicts: the unique constraints silently skip rows that already exist.
        Result.objects.bulk_create(rows, batch_size=500, ignore_conflicts=True)

    @staticmethod
    def _score(rng: random.Random) -> int:
        return round(rng.triangular(40, 100, 85))  # skewed towards the mid-80s

    def _attendance(self, plan: Plan, today: date, rng: random.Random) -> None:
        """Past school days only (today is left open for the v1.1 'take attendance' screen)."""
        lessons_by_class_day: dict[tuple, list[Lesson]] = {}
        for lesson in Lesson.objects.filter(school=self.school).order_by("start_time"):
            lessons_by_class_day.setdefault((lesson.school_class_id, lesson.day), []).append(lesson)
        days = [today - timedelta(days=n) for n in range(1, plan.scale.attendance_weeks * 7 + 1)]
        rows = []
        for student in Student.objects.filter(school=self.school).order_by("pk"):
            rate = rng.uniform(0.82, 0.99)  # each student has their own reliability
            for d in sorted(days):
                day_name = school_weekday(d).value
                for lesson in lessons_by_class_day.get((student.school_class_id, day_name), []):
                    rows.append(
                        Attendance(
                            school=self.school,
                            date=d,
                            present=rng.random() < rate,
                            student=student,
                            lesson=lesson,
                        )
                    )
        Attendance.objects.bulk_create(rows, batch_size=1000, ignore_conflicts=True)

    def _communication(self, plan: Plan, today: date) -> None:
        def when(offset: int, hour: int) -> datetime:
            return timezone.make_aware(datetime.combine(today + timedelta(days=offset), time(hour)))

        for title, description, offset, class_name in plan.events:
            school_class = self._classes[class_name] if class_name else None
            if not Event.objects.filter(
                school=self.school, title=title, school_class=school_class
            ).exists():
                self._get_or_create(
                    Event, title=title, school_class=school_class,
                    defaults={"description": description, "start_time": when(offset, 10),
                              "end_time": when(offset, 12)},
                )  # fmt: skip
        for title, description, offset, class_name in plan.announcements:
            school_class = self._classes[class_name] if class_name else None
            self._get_or_create(
                Announcement, title=title, school_class=school_class,
                defaults={"description": description, "date": when(offset, 9)},
            )  # fmt: skip

    # ---- output ---------------------------------------------------------------------------

    def _summary(self, before: dict, password: str) -> None:
        out = self.stdout.write
        out(self.style.SUCCESS("\nDemo data ready.\n"))
        out(f"{'Model':<14}{'Total':>8}{'New':>8}")
        for model in MODELS:
            total = model.objects.count()
            out(f"{model.__name__:<14}{total:>8}{total - before[model]:>8}")
        shown = password if password == DEFAULT_PASSWORD else "(value of DEMO_PASSWORD)"
        out("\nLogins")
        for username, role in LOGINS:
            out(f"  {role:<8} {username:<10} password: {shown}")
