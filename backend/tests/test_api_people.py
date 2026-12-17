"""Teachers, students, parents: create/update through services, deactivate on delete,
and who may see whom."""

import pytest

from apps.accounts.models import User
from apps.people.models import Parent, Student, Teacher

ROLES = ["admin", "teacher", "student", "parent"]
PASSWORD = "Str0ng-enough-pass"
PERSON = {"address": "1 Main St", "bloodType": "A+", "sex": "FEMALE", "birthday": "2012-03-04"}


def ids(res):
    assert res.status_code == 200, res.json()
    return sorted(row["id"] for row in res.json()["results"])


# ---------------------------------------------------------------------- permissions

READ_ACCESS = {
    "/api/teachers/": {"admin", "teacher"},
    "/api/students/": {"admin", "teacher", "student", "parent"},
    "/api/parents/": {"admin", "teacher", "parent"},
}


@pytest.mark.parametrize("url", READ_ACCESS)
@pytest.mark.parametrize("role", ROLES)
def test_read_permissions(people, client_for, url, role):
    res = client_for(getattr(people, role)).get(url)
    assert res.status_code == (200 if role in READ_ACCESS[url] else 403)


@pytest.mark.parametrize("url", READ_ACCESS)
@pytest.mark.parametrize("role", ["teacher", "student", "parent"])
def test_only_admin_creates_people(people, client_for, url, role):
    res = client_for(getattr(people, role)).post(url, {"username": "x"}, format="json")
    assert res.status_code == 403


@pytest.mark.parametrize("role", ["teacher", "student", "parent"])
def test_only_admin_deletes_people(people, client_for, role):
    url = f"/api/students/{people.student.pk}/"
    assert client_for(getattr(people, role)).delete(url).status_code in (403, 404)
    people.student.refresh_from_db()
    assert people.student.is_active


# -------------------------------------------------------------------------- scoping


def test_student_sees_only_self(people, client_for, factory):
    factory.student(school_class=people.school_class)  # classmate
    assert ids(client_for(people.student).get("/api/students/")) == [people.student.pk]


def test_parent_sees_only_own_children(people, client_for, factory):
    sibling = factory.student(parent=people.parent_profile)
    factory.student(school_class=people.school_class)  # someone else's child
    res = client_for(people.parent).get("/api/students/")
    assert ids(res) == sorted([people.student.pk, sibling.pk])


def test_parent_sees_only_self_in_parents(people, client_for, factory):
    factory.parent()
    assert ids(client_for(people.parent).get("/api/parents/")) == [people.parent.pk]


def test_teacher_sees_students_and_parents_of_own_classes(people, client_for, factory):
    teacher = people.teacher_profile
    factory.lesson(teacher=teacher, school_class=people.school_class)
    supervised = factory.school_class(supervisor=teacher)
    supervised_student = factory.student(school_class=supervised)
    stranger = factory.student()  # a class this teacher has nothing to do with
    client = client_for(people.teacher)

    assert ids(client.get("/api/students/")) == sorted([people.student.pk, supervised_student.pk])
    parent_ids = ids(client.get("/api/parents/"))
    assert people.parent.pk in parent_ids and stranger.parent_id not in parent_ids


def test_teacher_lists_student_once_with_many_lessons(people, client_for, factory):
    for hour in (8, 10, 12):
        factory.lesson(
            teacher=people.teacher_profile,
            school_class=people.school_class,
            start_time=f"{hour}:00",
            end_time=f"{hour}:45",
        )
    assert ids(client_for(people.teacher).get("/api/students/")) == [people.student.pk]


def test_student_cannot_open_classmate(people, client_for, factory):
    mate = factory.student(school_class=people.school_class)
    assert client_for(people.student).get(f"/api/students/{mate.pk}/").status_code == 404


# ---------------------------------------------------------------------------- create


def test_admin_creates_teacher_with_subjects(people, client_for, factory):
    subject = factory.subject()
    body = {
        "username": "new_t", "password": PASSWORD, "name": "Mona", "surname": "Kamel",
        "email": "mona@example.com", "phone": "", "subjectIds": [subject.pk], **PERSON,
    }  # fmt: skip
    res = client_for(people.admin).post("/api/teachers/", body, format="json")
    assert res.status_code == 201, res.json()
    data = res.json()
    assert "password" not in data
    assert data["name"] == "Mona" and data["subjectIds"] == [subject.pk]
    teacher = Teacher.objects.get(pk=data["id"])
    assert teacher.user.memberships.get().role.code == "teacher"
    assert teacher.user.check_password(PASSWORD)
    assert teacher.phone is None  # "" stored as NULL so many teachers can omit it


def test_admin_creates_student_and_grade_is_derived(people, client_for):
    body = {
        "username": "new_s", "password": PASSWORD, "name": "Ali", "surname": "Saleh",
        "parentId": people.parent.pk, "classId": people.school_class.pk, **PERSON,
    }  # fmt: skip
    res = client_for(people.admin).post("/api/students/", body, format="json")
    assert res.status_code == 201, res.json()
    data = res.json()
    assert data["gradeId"] == people.school_class.grade_id
    assert data["class"]["id"] == people.school_class.pk


def test_create_requires_password(people, client_for):
    body = {"username": "p2", "name": "A", "surname": "B", "phone": "+2011", "address": "x"}
    res = client_for(people.admin).post("/api/parents/", body, format="json")
    assert res.status_code == 400 and "password" in res.json()


def test_weak_password_rejected(people, client_for):
    body = {"username": "p2", "password": "123", "name": "A", "surname": "B",
            "phone": "+2011", "address": "x"}  # fmt: skip
    res = client_for(people.admin).post("/api/parents/", body, format="json")
    assert res.status_code == 400 and "password" in res.json()


def test_duplicate_username_is_400_and_creates_nothing(people, client_for):
    body = {"username": people.parent.username, "password": PASSWORD, "name": "A",
            "surname": "B", "phone": "+2099", "address": "x"}  # fmt: skip
    res = client_for(people.admin).post("/api/parents/", body, format="json")
    assert res.status_code == 400 and "username" in res.json()
    assert Parent.objects.count() == 1


def test_full_class_is_400_on_classId(people, client_for):
    people.school_class.capacity = 1
    people.school_class.save()
    body = {
        "username": "late", "password": PASSWORD, "name": "A", "surname": "B",
        "parentId": people.parent.pk, "classId": people.school_class.pk, **PERSON,
    }  # fmt: skip
    res = client_for(people.admin).post("/api/students/", body, format="json")
    assert res.status_code == 400
    assert res.json() == {"classId": ["This class is full."]}
    assert not User.objects.filter(username="late").exists()  # user row rolled back too


# ---------------------------------------------------------------------------- update


def test_update_changes_user_and_profile_together(people, client_for):
    url = f"/api/parents/{people.parent.pk}/"
    body = {"surname": "Nasser", "address": "2 New St"}
    res = client_for(people.admin).patch(url, body, format="json")
    assert res.status_code == 200, res.json()
    people.parent_profile.refresh_from_db()
    assert people.parent_profile.user.last_name == "Nasser"
    assert people.parent_profile.address == "2 New St"


def test_update_without_password_keeps_it(people, client_for):
    people.parent.set_password(PASSWORD)
    people.parent.save()
    url = f"/api/parents/{people.parent.pk}/"
    client_for(people.admin).patch(url, {"name": "Z"}, format="json")
    people.parent.refresh_from_db()
    assert people.parent.check_password(PASSWORD)


def test_update_password(people, client_for):
    url = f"/api/parents/{people.parent.pk}/"
    res = client_for(people.admin).patch(url, {"password": PASSWORD}, format="json")
    assert res.status_code == 200
    people.parent.refresh_from_db()
    assert people.parent.check_password(PASSWORD)


def test_move_student_into_full_class_is_400(people, client_for, factory):
    full = factory.school_class(capacity=1)
    factory.student(school_class=full)
    url = f"/api/students/{people.student.pk}/"
    res = client_for(people.admin).patch(url, {"classId": full.pk}, format="json")
    assert res.status_code == 400 and "classId" in res.json()


def test_update_teacher_subjects(people, client_for, factory):
    a, b = factory.subject(), factory.subject()
    people.teacher_profile.subjects.add(a)
    url = f"/api/teachers/{people.teacher.pk}/"
    res = client_for(people.admin).patch(url, {"subjectIds": [b.pk]}, format="json")
    assert res.status_code == 200
    assert list(people.teacher_profile.subjects.values_list("pk", flat=True)) == [b.pk]


# ------------------------------------------------------------------ delete = deactivate


def test_delete_deactivates_and_hides(people, client_for):
    client = client_for(people.admin)
    assert client.delete(f"/api/students/{people.student.pk}/").status_code == 204
    people.student.refresh_from_db()
    assert people.student.is_active is False
    assert Student.objects.filter(pk=people.student.pk).exists()  # history kept
    assert client.get(f"/api/students/{people.student.pk}/").status_code == 404
    assert ids(client.get("/api/students/")) == []


def test_deactivated_student_frees_seat(people, client_for):
    people.school_class.capacity = 1
    people.school_class.save()
    client = client_for(people.admin)
    client.delete(f"/api/students/{people.student.pk}/")
    body = {
        "username": "next", "password": PASSWORD, "name": "A", "surname": "B",
        "parentId": people.parent.pk, "classId": people.school_class.pk, **PERSON,
    }  # fmt: skip
    assert client.post("/api/students/", body, format="json").status_code == 201


def test_deactivated_teacher_not_in_lookup(people, client_for):
    client = client_for(people.admin)
    client.delete(f"/api/teachers/{people.teacher.pk}/")
    assert client.get("/api/lookups/teachers/").json() == []


# ------------------------------------------------------------------- detail and lists


def test_teacher_detail_counts(people, client_for, factory):
    teacher = people.teacher_profile
    teacher.subjects.add(factory.subject(), factory.subject())
    factory.lesson(teacher=teacher)
    factory.school_class(supervisor=teacher)
    res = client_for(people.admin).get(f"/api/teachers/{teacher.pk}/")
    data = res.json()
    assert (data["subjectCount"], data["lessonCount"], data["classCount"]) == (2, 1, 1)


def test_student_detail_has_class_lesson_count(people, client_for, factory):
    factory.lesson(school_class=people.school_class)
    res = client_for(people.student).get(f"/api/students/{people.student.pk}/")
    assert res.json()["class"]["lessonCount"] == 1


def test_parent_list_embeds_active_children_only(people, client_for, factory):
    gone = factory.student(parent=people.parent_profile)
    gone.user.is_active = False
    gone.user.save()
    res = client_for(people.admin).get("/api/parents/")
    [row] = res.json()["results"]
    assert [s["id"] for s in row["students"]] == [people.student.pk]


def test_student_filters(people, client_for, factory):
    other = factory.student()
    factory.lesson(teacher=people.teacher_profile, school_class=people.school_class)
    client = client_for(people.admin)
    assert ids(client.get("/api/students/", {"classId": other.school_class_id})) == [other.pk]
    assert ids(client.get("/api/students/", {"parentId": people.parent.pk})) == [people.student.pk]
    assert ids(client.get("/api/students/", {"teacherId": people.teacher.pk})) == [
        people.student.pk
    ]


def test_search_by_name(people, client_for):
    people.student.first_name = "Yasmin"
    people.student.save()
    res = client_for(people.admin).get("/api/students/", {"search": "yasm"})
    assert ids(res) == [people.student.pk]


# ------------------------------------------------------------------------ classmates


def test_classmates_shows_public_card_only(people, client_for, factory):
    mate = factory.student(school_class=people.school_class)
    mate.user.first_name, mate.user.last_name, mate.user.email = "Nour", "Adel", "n@x.com"
    mate.user.save()
    mate.img = "https://example.com/n.png"
    mate.save()
    factory.student()  # another class
    res = client_for(people.student).get("/api/students/classmates/")
    assert res.status_code == 200
    assert res.json()["results"] == [
        {"id": mate.pk, "name": "Nour", "surname": "Adel", "img": "https://example.com/n.png"}
    ]  # no email, address, birthday, blood type, phone or parent


def test_classmates_hides_deactivated(people, client_for, factory):
    mate = factory.student(school_class=people.school_class)
    mate.user.is_active = False
    mate.user.save()
    assert client_for(people.student).get("/api/students/classmates/").json()["count"] == 0


@pytest.mark.parametrize("role", ["admin", "teacher", "parent"])
def test_classmates_is_student_only(people, client_for, role):
    res = client_for(getattr(people, role)).get("/api/students/classmates/")
    assert res.status_code == 403


def test_classmate_fields_follow_visibility_setting(people, client_for, factory, monkeypatch):
    # The hook a per-school setting will plug into: allowing email exposes it, nothing else.
    from apps.people import visibility

    monkeypatch.setattr(visibility, "classmate_fields", lambda user: ("name", "email"))
    factory.student(school_class=people.school_class)
    [row] = client_for(people.student).get("/api/students/classmates/").json()["results"]
    assert set(row) == {"id", "name", "email"}
