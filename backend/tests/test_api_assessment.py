"""Lessons, exams, assignments, results, attendance: permissions, scoping, validation."""

from datetime import time

import pytest

from apps.academics.models import Attendance, Exam, Result

ROLES = ["admin", "teacher", "student", "parent"]


def ids(res):
    assert res.status_code == 200, res.json()
    return sorted(row["id"] for row in res.json()["results"])


@pytest.fixture
def mine(people, factory):
    """`people.teacher` teaches a lesson in the student's class; plus an exam and assignment."""
    lesson = factory.lesson(teacher=people.teacher_profile, school_class=people.school_class)
    return {
        "lesson": lesson,
        "exam": factory.exam(lesson=lesson),
        "assignment": factory.assignment(lesson=lesson),
    }


@pytest.fixture
def theirs(factory):
    """Another teacher's lesson in another class, with an exam."""
    lesson = factory.lesson()
    return {"lesson": lesson, "exam": factory.exam(lesson=lesson)}


# ---------------------------------------------------------------------- permissions

URLS = ["/api/lessons/", "/api/exams/", "/api/assignments/", "/api/results/", "/api/attendance/"]


@pytest.mark.parametrize("url", URLS)
@pytest.mark.parametrize("role", ROLES)
def test_every_role_can_read(people, client_for, url, role):
    assert client_for(getattr(people, role)).get(url).status_code == 200


@pytest.mark.parametrize("url", URLS)
@pytest.mark.parametrize("role", ["student", "parent"])
def test_students_and_parents_cannot_write(people, client_for, url, role):
    assert client_for(getattr(people, role)).post(url, {}, format="json").status_code == 403


def test_teacher_cannot_write_lessons(people, client_for):
    assert client_for(people.teacher).post("/api/lessons/", {}, format="json").status_code == 403


@pytest.mark.parametrize("role", ROLES)
def test_lesson_lookup_is_staff_only(people, client_for, role):
    res = client_for(getattr(people, role)).get("/api/lookups/lessons/")
    assert res.status_code == (200 if role in ("admin", "teacher") else 403)


# -------------------------------------------------------------------------- lessons


def lesson_body(people, factory, **kw):
    return {
        "name": "Math", "day": "TUESDAY", "startTime": "09:00", "endTime": "10:00",
        "subjectId": factory.subject().pk, "classId": people.school_class.pk,
        "teacherId": people.teacher.pk, **kw,
    }  # fmt: skip


def test_admin_creates_lesson_with_summary(people, client_for, factory):
    res = client_for(people.admin).post(
        "/api/lessons/", lesson_body(people, factory), format="json"
    )
    assert res.status_code == 201, res.json()
    data = res.json()
    assert data["class"]["name"] == people.school_class.name
    assert data["teacher"]["id"] == people.teacher.pk


def test_lesson_overlap_in_class_is_400(people, client_for, factory):
    factory.lesson(school_class=people.school_class, day="TUESDAY", start_time=time(9, 30),
                   end_time=time(10, 30))  # fmt: skip
    res = client_for(people.admin).post(
        "/api/lessons/", lesson_body(people, factory), format="json"
    )
    assert res.status_code == 400 and "classId" in res.json()


def test_lesson_overlap_for_teacher_is_400(people, client_for, factory):
    factory.lesson(teacher=people.teacher_profile, day="TUESDAY", start_time=time(9),
                   end_time=time(9, 30))  # fmt: skip
    res = client_for(people.admin).post(
        "/api/lessons/", lesson_body(people, factory), format="json"
    )
    assert res.status_code == 400 and "teacherId" in res.json()


def test_lesson_end_before_start_is_400(people, client_for, factory):
    body = lesson_body(people, factory, startTime="10:00", endTime="09:00")
    assert client_for(people.admin).post("/api/lessons/", body, format="json").status_code == 400


def test_student_sees_only_own_class_lessons(people, client_for, mine, theirs):
    assert ids(client_for(people.student).get("/api/lessons/")) == [mine["lesson"].pk]


def test_lessons_filter_by_teacher(people, client_for, mine, theirs):
    res = client_for(people.admin).get("/api/lessons/", {"teacherId": people.teacher.pk})
    assert ids(res) == [mine["lesson"].pk]


def test_lesson_lookup_teacher_gets_own_only(people, client_for, mine, theirs):
    res = client_for(people.teacher).get("/api/lookups/lessons/")
    assert [r["id"] for r in res.json()] == [mine["lesson"].pk]


# ----------------------------------------------------------------- exams/assignments


def exam_body(lesson):
    return {"title": "Quiz", "startTime": "2026-06-01T09:00:00Z",
            "endTime": "2026-06-01T10:00:00Z", "lessonId": lesson.pk}  # fmt: skip


def test_teacher_creates_exam_for_own_lesson(people, client_for, mine):
    res = client_for(people.teacher).post("/api/exams/", exam_body(mine["lesson"]), format="json")
    assert res.status_code == 201, res.json()
    assert res.json()["lesson"]["subject"]["name"] == mine["lesson"].subject.name


def test_teacher_cannot_create_exam_for_other_lesson(people, client_for, theirs):
    res = client_for(people.teacher).post("/api/exams/", exam_body(theirs["lesson"]), format="json")
    assert res.status_code == 400 and "lessonId" in res.json()


def test_teacher_cannot_see_or_edit_other_teachers_exam(people, client_for, theirs):
    client = client_for(people.teacher)
    url = f"/api/exams/{theirs['exam'].pk}/"
    assert client.get(url).status_code == 404
    assert client.patch(url, {"title": "x"}, format="json").status_code == 404
    assert client.delete(url).status_code == 404
    assert Exam.objects.filter(pk=theirs["exam"].pk).exists()


def test_teacher_cannot_move_own_exam_to_other_lesson(people, client_for, mine, theirs):
    url = f"/api/exams/{mine['exam'].pk}/"
    body = {"lessonId": theirs["lesson"].pk}
    res = client_for(people.teacher).patch(url, body, format="json")
    assert res.status_code == 400


def test_exam_end_before_start_is_400(people, client_for, mine):
    body = exam_body(mine["lesson"]) | {"endTime": "2026-06-01T08:00:00Z"}
    assert client_for(people.admin).post("/api/exams/", body, format="json").status_code == 400


def test_student_and_parent_see_own_class_exams(people, client_for, mine, theirs):
    assert ids(client_for(people.student).get("/api/exams/")) == [mine["exam"].pk]
    assert ids(client_for(people.parent).get("/api/exams/")) == [mine["exam"].pk]


def test_parent_with_two_children_in_class_sees_exam_once(people, client_for, factory, mine):
    factory.student(parent=people.parent_profile, school_class=people.school_class)
    assert ids(client_for(people.parent).get("/api/assignments/")) == [mine["assignment"].pk]


def test_exam_filters(people, client_for, mine, theirs):
    client = client_for(people.admin)
    assert ids(client.get("/api/exams/", {"classId": people.school_class.pk})) == [mine["exam"].pk]
    assert ids(client.get("/api/exams/", {"teacherId": people.teacher.pk})) == [mine["exam"].pk]


# -------------------------------------------------------------------------- results


def test_teacher_records_result_and_list_is_flat(people, client_for, mine):
    body = {"score": 88, "examId": mine["exam"].pk, "studentId": people.student.pk}
    client = client_for(people.teacher)
    assert client.post("/api/results/", body, format="json").status_code == 201
    [row] = client.get("/api/results/").json()["results"]
    assert row["title"] == mine["exam"].title
    assert row["className"] == people.school_class.name
    assert row["studentId"] == people.student.pk and row["assignmentId"] is None
    assert row["startTime"].startswith("2026-05-01T09:00")


@pytest.mark.parametrize(
    "extra",
    [
        {},  # neither exam nor assignment
        {"both": True},
    ],
)
def test_result_needs_exactly_one_source(people, client_for, mine, extra):
    body = {"score": 50, "studentId": people.student.pk}
    if extra:
        body |= {"examId": mine["exam"].pk, "assignmentId": mine["assignment"].pk}
    res = client_for(people.admin).post("/api/results/", body, format="json")
    assert res.status_code == 400


def test_result_score_over_100_is_400(people, client_for, mine):
    body = {"score": 101, "examId": mine["exam"].pk, "studentId": people.student.pk}
    assert client_for(people.admin).post("/api/results/", body, format="json").status_code == 400


def test_result_student_outside_class_is_400(people, client_for, mine, factory):
    outsider = factory.student()
    body = {"score": 70, "examId": mine["exam"].pk, "studentId": outsider.pk}
    res = client_for(people.admin).post("/api/results/", body, format="json")
    assert res.status_code == 400 and "studentId" in res.json()


def test_duplicate_result_is_400(people, client_for, mine):
    Result.objects.create(score=1, exam=mine["exam"], student=people.student_profile)
    body = {"score": 70, "examId": mine["exam"].pk, "studentId": people.student.pk}
    assert client_for(people.admin).post("/api/results/", body, format="json").status_code == 400


def test_teacher_cannot_grade_other_teachers_exam(people, client_for, theirs, factory):
    student = factory.student(school_class=theirs["lesson"].school_class)
    body = {"score": 70, "examId": theirs["exam"].pk, "studentId": student.pk}
    res = client_for(people.teacher).post("/api/results/", body, format="json")
    assert res.status_code == 400 and "examId" in res.json()


def test_result_scoping(people, client_for, mine, factory):
    mine_result = Result.objects.create(score=90, exam=mine["exam"], student=people.student_profile)
    mate = factory.student(school_class=people.school_class)
    mate_result = Result.objects.create(score=60, exam=mine["exam"], student=mate)
    assert ids(client_for(people.student).get("/api/results/")) == [mine_result.pk]
    assert ids(client_for(people.parent).get("/api/results/")) == [mine_result.pk]
    assert ids(client_for(people.teacher).get("/api/results/")) == sorted(
        [mine_result.pk, mate_result.pk]
    )
    other_teacher = factory.teacher()
    assert ids(client_for(other_teacher.user).get("/api/results/")) == []


# ----------------------------------------------------------------------- attendance


def test_teacher_marks_attendance(people, client_for, mine):
    body = {"date": "2026-06-01", "present": True, "studentId": people.student.pk,
            "lessonId": mine["lesson"].pk}  # fmt: skip
    client = client_for(people.teacher)
    res = client.post("/api/attendance/", body, format="json")
    assert res.status_code == 201, res.json()
    assert res.json()["lessonName"] == mine["lesson"].name
    # Same student, lesson and date again: unique constraint -> 400, not 500.
    assert client.post("/api/attendance/", body, format="json").status_code == 400


def test_attendance_student_outside_class_is_400(people, client_for, mine, factory):
    body = {"date": "2026-06-01", "present": True, "studentId": factory.student().pk,
            "lessonId": mine["lesson"].pk}  # fmt: skip
    res = client_for(people.admin).post("/api/attendance/", body, format="json")
    assert res.status_code == 400 and "studentId" in res.json()


def test_attendance_scoping_and_filters(people, client_for, mine, factory):
    mine_row = Attendance.objects.create(
        date="2026-06-01", present=True, student=people.student_profile, lesson=mine["lesson"]
    )
    mate = factory.student(school_class=people.school_class)
    Attendance.objects.create(date="2026-06-01", present=False, student=mate, lesson=mine["lesson"])
    assert ids(client_for(people.student).get("/api/attendance/")) == [mine_row.pk]
    assert ids(client_for(people.parent).get("/api/attendance/")) == [mine_row.pk]
    res = client_for(people.admin).get("/api/attendance/", {"present": "false"})
    assert res.json()["count"] == 1


def test_lesson_lookup_is_alphabetical_then_timetable_order(people, client_for, factory):
    for name, day, hour in [
        ("Math", "MONDAY", 9),
        ("Art", "THURSDAY", 8),
        ("Math", "SUNDAY", 10),
        ("Math", "SUNDAY", 8),
    ]:
        factory.lesson(
            name=name,
            day=day,
            start_time=time(hour),
            end_time=time(hour, 45),
            school_class=people.school_class,
        )
    rows = client_for(people.admin).get("/api/lookups/lessons/").json()
    assert [(r["name"], r["day"], r["startTime"]) for r in rows] == [
        ("Art", "THURSDAY", "08:00"),
        ("Math", "SUNDAY", "08:00"),
        ("Math", "SUNDAY", "10:00"),
        ("Math", "MONDAY", "09:00"),
    ]
    assert rows[0]["classId"] == people.school_class.pk


# ------------------------------------------------------------------ bulk attendance

BULK = "/api/attendance/bulk/"


def bulk_body(lesson, *marks, day="2026-12-06"):
    return {
        "lessonId": lesson.pk,
        "date": day,
        "records": [{"studentId": s.pk, "present": p} for s, p in marks],
    }


def test_teacher_marks_whole_class_and_can_correct(people, client_for, mine, factory):
    other = factory.student(school_class=people.school_class)
    client = client_for(people.teacher)
    body = bulk_body(mine["lesson"], (people.student_profile, True), (other, False))
    res = client.post(BULK, body, format="json")
    assert res.status_code == 201, res.json()
    assert {(r["studentId"], r["present"]) for r in res.json()} == {
        (people.student_profile.pk, True),
        (other.pk, False),
    }
    # Re-submitting updates the same rows instead of failing on the unique constraint.
    body["records"][1]["present"] = True
    assert client.post(BULK, body, format="json").status_code == 201
    rows = Attendance.objects.filter(lesson=mine["lesson"])
    assert rows.count() == 2 and all(r.present for r in rows)


@pytest.mark.parametrize("role", ["student", "parent"])
def test_bulk_attendance_is_staff_only(people, client_for, mine, role):
    body = bulk_body(mine["lesson"], (people.student_profile, True))
    assert client_for(getattr(people, role)).post(BULK, body, format="json").status_code == 403


def test_bulk_attendance_teacher_cannot_use_other_lesson(people, client_for, theirs, factory):
    student = factory.student(school_class=theirs["lesson"].school_class)
    body = bulk_body(theirs["lesson"], (student, True))
    res = client_for(people.teacher).post(BULK, body, format="json")
    assert res.status_code == 400 and "lessonId" in res.json()
    assert not Attendance.objects.exists()


def test_bulk_attendance_rejects_whole_batch_on_bad_student(people, client_for, mine, factory):
    outsider = factory.student()  # another class
    body = bulk_body(mine["lesson"], (people.student_profile, True), (outsider, True))
    res = client_for(people.admin).post(BULK, body, format="json")
    assert res.status_code == 400 and str(outsider.pk) in str(res.json()["records"])
    assert not Attendance.objects.exists()  # nothing half-saved


def test_bulk_attendance_rejects_duplicates_and_empty(people, client_for, mine):
    client = client_for(people.admin)
    s = people.student_profile
    dup = bulk_body(mine["lesson"], (s, True), (s, False))
    assert client.post(BULK, dup, format="json").status_code == 400
    assert client.post(BULK, bulk_body(mine["lesson"]), format="json").status_code == 400
