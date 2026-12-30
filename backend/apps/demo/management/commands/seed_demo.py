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
- Two schools (demo-a, demo-b). One teacher and one parent belong to both, so switching
  schools and keeping schools apart can be tried on real data.
- No demo account can open the Django admin site: none is staff or superuser.
"""

import os
import random
from datetime import date, datetime, time, timedelta

from django.conf import settings
from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q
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
from apps.demo.plan import (
    FULL,
    PLATFORM_ADMIN,
    SMALL,
    Plan,
    SchoolSpec,
    build_plan,
    build_school_b_plan,
)
from apps.people.models import Parent, Student, Teacher
from apps.people.services import add_membership, create_parent, create_student, create_teacher
from apps.tenancy.models import (
    Membership,
    PermissionRequest,
    School,
    SchoolSettings,
    default_classmate_fields,
    default_languages,
)
from apps.tenancy.services import create_school

DEFAULT_PASSWORD = "demo12345"  # only ever used when DEBUG is on
LOGINS = [
    ("admin1", "manager of school A"),
    ("admin2", "manager of school B"),
    ("teacher1", "teacher in both schools"),
    ("student1", "student in school A"),
    ("student-b1", "student in school B"),
    ("parent1", "parent in both schools"),
    (PLATFORM_ADMIN, "platform admin"),
]
MODELS = [
    User, Membership, Grade, Subject, SchoolClass, Teacher, Parent, Student, Lesson,
    Exam, Assignment, Result, Attendance, Event, Announcement,
]  # fmt: skip
WEEKDAY_INDEX = {d.value: i for i, d in enumerate(Weekday)}


class Command(BaseCommand):
    help = "Create (or top up) deterministic demo data: two schools with a login per role."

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
        plan_a = build_plan(scale, random.Random(42), today)
        plans = [plan_a, build_school_b_plan(plan_a, random.Random(43), today)]
        before = {m: m.objects.count() for m in MODELS}

        # atomic(): all-or-nothing. A failure halfway rolls back everything below.
        with transaction.atomic():
            # --reset/--wipe delete school CONTENT but keep the School rows themselves.
            schools = [self._school(plan.school, restore=options["wipe"]) for plan in plans]
            # Both schools are emptied before either is seeded: people are shared.
            if options["wipe"]:
                self._wipe(plans, schools)
            elif options["reset"]:
                self._reset(plans, schools)
            # School A first: it creates the two people School B then adds as members.
            for number, (plan, school) in enumerate(zip(plans, schools, strict=True)):
                self.school = school
                self._seed(plan, today, random.Random(1042 + number))
            self._platform_admin()
            self._set_passwords(plans, password)
        self._summary(before, password)

    # ---- settings -------------------------------------------------------------------------

    def _demo_password(self) -> str:
        password = os.environ.get("DEMO_PASSWORD")
        if password:
            return password
        if settings.DEBUG:
            return DEFAULT_PASSWORD
        raise CommandError("Set DEMO_PASSWORD (the default password is only allowed in DEBUG).")

    # ---- schools --------------------------------------------------------------------------

    def _school(self, spec: SchoolSpec, *, restore: bool) -> School:
        """Get or create the school. A new school, or `restore` (--wipe), gets all the seeded
        settings. Otherwise only empty branding is filled, so a plain run changes nothing
        a manager chose."""
        school = School.objects.filter(slug=spec.slug).first()
        created = school is None
        if created:
            school = create_school(slug=spec.slug, name={"en": spec.name})
        elif restore:
            school.name = {"en": spec.name}
            school.status = School.Status.ACTIVE
            school.save(update_fields=["name", "status", "updated_at"])

        row, _ = SchoolSettings.objects.get_or_create(school=school)
        if created or restore:
            row.enabled_languages = default_languages()
            row.default_language = "en"
            row.classmate_fields = default_classmate_fields()
            row.working_days = list(spec.working_days)
            row.day_starts_at = spec.day_starts_at
            row.day_ends_at = spec.day_ends_at
            row.contract_branding = {}
            row.current_branding = {}
        row.contract_branding = row.contract_branding or dict(spec.contract_branding)
        row.current_branding = row.current_branding or dict(spec.current_branding)
        row.full_clean()
        row.save()
        return school

    # ---- reset ----------------------------------------------------------------------------

    def _reset(self, plans: list[Plan], schools: list[School]) -> None:
        """Delete only rows named in the plans. Order matters: PROTECT blocks deleting a parent
        or class while students exist, and a teacher while lessons exist, so each step covers
        both schools before the next starts."""

        def named(group: str) -> set[str]:
            return {p.username for plan in plans for p in getattr(plan, group)}

        admins = {name for plan in plans for name in plan.admins}
        # A request protects the membership that filed it, so it goes first.
        PermissionRequest.objects.filter(
            school__in=schools,
            requested_by__user__username__in=[*admins, *named("teachers")],
        ).delete()
        # Deleting a User also deletes their memberships (CASCADE); School and Role rows stay.
        users = User.objects.filter
        users(username__in=named("students")).delete()  # cascades profiles
        users(username__in=named("parents")).delete()
        # Deleting classes cascades lessons, exams, assignments, results, attendance, events.
        for plan, school in zip(plans, schools, strict=True):
            SchoolClass.objects.filter(
                name__in=[c[0] for c in plan.classes], school=school
            ).delete()
        users(username__in=named("teachers")).delete()
        users(username__in=admins).delete()
        for plan, school in zip(plans, schools, strict=True):
            mine = {"school": school}  # only this school's rows (other schools may share names)
            Subject.objects.filter(name__in=plan.subjects, **mine).delete()
            levels = [c[1] for c in plan.classes]
            Grade.objects.filter(level__in=levels, classes__isnull=True, **mine).delete()
            Event.objects.filter(
                title__in=[e[0] for e in plan.events], school_class=None, **mine
            ).delete()
            Announcement.objects.filter(
                title__in=[a[0] for a in plan.announcements], school_class=None, **mine
            ).delete()

    def _wipe(self, plans: list[Plan], schools: list[School]) -> None:
        """Delete everything visitors could have added or changed in the demo schools.

        `--reset` only removes rows the plans name, so a student a visitor added to a demo class
        (PROTECT) or a renamed class would survive or even block it. In the demo schools
        everything is demo data, so delete it all. Superusers that are not demo logins (the
        owner's own account), platform admins, and people who also belong to another school
        are kept. Audit rows are never deleted. Order: requests (they protect memberships),
        students and parents before classes (PROTECT), classes before teachers (lessons).
        """
        PermissionRequest.objects.filter(school__in=schools).delete()
        students = Student.objects.filter(school__in=schools).values("pk")
        User.objects.filter(pk__in=students).delete()  # cascades profiles, results, attendance
        SchoolClass.objects.filter(school__in=schools).delete()  # cascades lessons, exams, ...
        Event.objects.filter(school__in=schools).delete()
        Announcement.objects.filter(school__in=schools).delete()

        demo_logins = [name for plan in plans for name in plan.usernames]
        owners = User.objects.filter(is_superuser=True).exclude(username__in=demo_logins)
        elsewhere = Membership.objects.exclude(school__in=schools).values("user")
        (
            User.objects.filter(memberships__school__in=schools)
            .exclude(pk__in=owners)
            .exclude(is_platform_admin=True)
            .exclude(pk__in=elsewhere)
            # A parent who still has a child in another school stays (PROTECT).
            .exclude(pk__in=Student.objects.values("parent"))
            .delete()
        )
        Subject.objects.filter(school__in=schools).delete()
        Grade.objects.filter(school__in=schools).delete()

    # ---- seed -----------------------------------------------------------------------------

    def _seed(self, plan: Plan, today: date, rng: random.Random) -> None:
        """Seed one school (`self.school`). `rng` draws results and attendance."""
        self._admins(plan)
        subjects = self._subjects_grades_classes(plan)
        self._people(plan, subjects)
        self._top_up_memberships(plan)
        self._lessons(plan, subjects)
        self._work_and_results(plan, today, rng)
        self._attendance(plan, today, rng)
        self._communication(plan, today)

    def _set_passwords(self, plans: list[Plan], password: str) -> None:
        # Hash the password ONCE. PBKDF2 takes ~0.2 s per hash, so hashing per user would add
        # ~20 s. People are created with an unusable password, then all get this one hash.
        # (Also means re-running with a new DEMO_PASSWORD updates the demo logins.)
        usernames = [PLATFORM_ADMIN, *(name for plan in plans for name in plan.usernames)]
        # Also strips the Django admin rights an earlier seed gave admin1 (and admin2).
        User.objects.filter(username__in=usernames).update(
            password=make_password(password), is_staff=False, is_superuser=False
        )

    def _admins(self, plan: Plan) -> None:
        for username in plan.admins:
            user = User.objects.filter(username=username).first()
            if user is None:
                user = User.objects.create_user(username, f"{username}@example.com", password=None)
            self._ensure_membership(user, "manager")
            # A demo manager manages one school. (Earlier seeds made admin2 a second manager
            # of school A.) End, don't delete: history can point at a membership.
            Membership.objects.filter(user=user, is_active=True).exclude(school=self.school).update(
                is_active=False, left_on=timezone.localdate(), updated_at=timezone.now()
            )

    def _platform_admin(self) -> None:
        """A flag on the user, no membership. Reasserted on every run: the login is public."""
        user = User.objects.filter(username=PLATFORM_ADMIN).first()
        if user is None:
            user = User.objects.create_user(
                PLATFORM_ADMIN, f"{PLATFORM_ADMIN}@example.com", password=None
            )
        user.is_platform_admin = user.is_demo_readonly = user.is_active = True
        user.save(
            update_fields=["is_platform_admin", "is_demo_readonly", "is_active", "updated_at"]
        )
        Membership.objects.filter(user=user, is_active=True).update(
            is_active=False, left_on=timezone.localdate(), updated_at=timezone.now()
        )

    def _ensure_membership(self, user: User, role_code: str) -> None:
        """Make sure `user` is an active member of this school with that default role.

        Newly created people already got theirs from the services; this tops up people from
        an earlier run (for example demo users that existed before memberships did).
        """
        membership = Membership.objects.filter(
            user=user, school=self.school, role__code=role_code
        ).first()
        if membership is None:
            add_membership(user, self.school, role_code)
        elif not membership.is_active:
            membership.is_active, membership.left_on = True, None
            membership.save(update_fields=["is_active", "left_on", "updated_at"])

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
        # The shared teacher already exists: add this school's subject to their profile.
        for p in plan.teachers:
            if p.username in existing:
                Teacher.objects.get(user__username=p.username).subjects.add(subjects[p.subject])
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
            # Ended memberships count too: adding a second one would break the unique rule.
            have = Membership.objects.filter(
                school=self.school, role__code=code, user__username__in=usernames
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
        # The shared teacher's lessons in the other school count too: one person, one place.
        ours = Q(school=self.school) | Q(teacher_id__in=teachers.values())
        for lesson in Lesson.objects.filter(ours):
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
            out(f"  {username:<11} {role:<24} password: {shown}")
