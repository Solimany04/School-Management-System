"""Grades, subjects, classes and lookups: shape, validation and permissions per role."""

import pytest

from apps.academics.models import Grade, SchoolClass, Subject

ROLES = ["admin", "teacher", "student", "parent"]


def as_role(people, client_for, role):
    return client_for(getattr(people, role))


# ------------------------------------------------------------------ permissions matrix

READ_ACCESS = {
    # endpoint: roles allowed to read
    "/api/grades/": {"admin", "teacher", "student", "parent"},
    "/api/subjects/": {"admin", "teacher"},
    "/api/classes/": {"admin", "teacher", "student", "parent"},
    "/api/lookups/grades/": {"admin", "teacher"},
    "/api/lookups/subjects/": {"admin", "teacher"},
    "/api/lookups/classes/": {"admin", "teacher"},
    "/api/lookups/teachers/": {"admin", "teacher"},
}


@pytest.mark.parametrize("url", READ_ACCESS)
@pytest.mark.parametrize("role", ROLES)
def test_read_permissions(people, client_for, url, role):
    res = as_role(people, client_for, role).get(url)
    assert res.status_code == (200 if role in READ_ACCESS[url] else 403)


@pytest.mark.parametrize("url", READ_ACCESS)
def test_anonymous_cannot_read(api, db, url):
    assert api.get(url).status_code in (401, 403)


@pytest.mark.parametrize("role", ROLES)
def test_only_admin_creates_grades(people, client_for, role):
    res = as_role(people, client_for, role).post("/api/grades/", {"level": 99}, format="json")
    assert res.status_code == (201 if role == "admin" else 403)


@pytest.mark.parametrize("role", ["teacher", "student", "parent"])
def test_non_admin_cannot_edit_or_delete_class(people, client_for, role):
    client = as_role(people, client_for, role)
    url = f"/api/classes/{people.school_class.pk}/"
    assert client.patch(url, {"capacity": 5}, format="json").status_code in (403, 404)
    assert client.delete(url).status_code in (403, 404)
    assert SchoolClass.objects.filter(pk=people.school_class.pk).exists()


# --------------------------------------------------------------------------- grades


def test_grade_duplicate_level_is_400(people, client_for):
    client = client_for(people.admin)
    Grade.objects.create(level=50)
    res = client.post("/api/grades/", {"level": 50}, format="json")
    assert res.status_code == 400
    assert "level" in res.json()


def test_grade_with_classes_cannot_be_deleted(people, client_for):
    grade = people.school_class.grade
    res = client_for(people.admin).delete(f"/api/grades/{grade.pk}/")
    assert res.status_code == 409
    assert "classes" in res.json()["detail"]


# ------------------------------------------------------------------------- subjects


def test_subject_create_with_teachers(people, client_for, factory):
    other = factory.teacher()
    body = {"name": "Algebra", "teacherIds": [people.teacher.pk, other.pk]}
    res = client_for(people.admin).post("/api/subjects/", body, format="json")
    assert res.status_code == 201, res.json()
    subject = Subject.objects.get(name="Algebra")
    assert set(subject.teachers.values_list("pk", flat=True)) == {people.teacher.pk, other.pk}
    assert sorted(res.json()["teacherIds"]) == sorted([people.teacher.pk, other.pk])


def test_subject_update_replaces_teachers(people, client_for, factory):
    subject = factory.subject()
    subject.teachers.add(people.teacher_profile)
    other = factory.teacher()
    url = f"/api/subjects/{subject.pk}/"
    res = client_for(people.admin).patch(url, {"teacherIds": [other.pk]}, format="json")
    assert res.status_code == 200
    assert list(subject.teachers.values_list("pk", flat=True)) == [other.pk]


def test_subject_list_embeds_teacher_names(people, client_for, factory):
    people.teacher.first_name, people.teacher.last_name = "Sara", "Adel"
    people.teacher.save()
    factory.subject(name="Art").teachers.add(people.teacher_profile)
    res = client_for(people.admin).get("/api/subjects/", {"search": "art"})
    [row] = res.json()["results"]
    assert row["teachers"] == [{"id": people.teacher.pk, "name": "Sara", "surname": "Adel"}]


def test_subject_unknown_teacher_is_400(people, client_for):
    body = {"name": "Music", "teacherIds": [999999]}
    res = client_for(people.admin).post("/api/subjects/", body, format="json")
    assert res.status_code == 400
    assert "teacherIds" in res.json()


# -------------------------------------------------------------------------- classes


def test_class_list_shape(people, client_for):
    cls = people.school_class
    cls.supervisor = people.teacher_profile
    cls.save()
    res = client_for(people.admin).get("/api/classes/")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == 1
    row = body["results"][0]
    assert row["gradeId"] == cls.grade_id
    assert row["supervisorId"] == people.teacher.pk
    assert row["grade"] == {"id": cls.grade_id, "level": cls.grade.level}
    assert row["supervisor"]["id"] == people.teacher.pk


def test_class_create_and_filter_by_supervisor(people, client_for, factory):
    client = client_for(people.admin)
    body = {
        "name": "5B",
        "capacity": 20,
        "gradeId": factory.grade().pk,
        "supervisorId": people.teacher.pk,
    }
    assert client.post("/api/classes/", body, format="json").status_code == 201
    res = client.get("/api/classes/", {"supervisorId": people.teacher.pk})
    assert [c["name"] for c in res.json()["results"]] == ["5B"]


def test_class_zero_capacity_is_400_not_500(people, client_for, factory):
    body = {"name": "Tiny", "capacity": 0, "gradeId": factory.grade().pk}
    res = client_for(people.admin).post("/api/classes/", body, format="json")
    assert res.status_code == 400


def test_class_with_students_cannot_be_deleted(people, client_for):
    res = client_for(people.admin).delete(f"/api/classes/{people.school_class.pk}/")
    assert res.status_code == 409


def test_student_sees_only_own_class(people, client_for, factory):
    factory.school_class()  # someone else's class
    res = client_for(people.student).get("/api/classes/")
    assert [c["id"] for c in res.json()["results"]] == [people.school_class.pk]


def test_parent_sees_each_child_class_once(people, client_for, factory):
    factory.student(parent=people.parent_profile, school_class=people.school_class)
    other_class = factory.school_class()
    factory.student(parent=people.parent_profile, school_class=other_class)
    factory.school_class()  # not a child's class
    res = client_for(people.parent).get("/api/classes/")
    ids = sorted(c["id"] for c in res.json()["results"])
    assert ids == sorted([people.school_class.pk, other_class.pk])


def test_student_cannot_open_another_class(people, client_for, factory):
    other = factory.school_class()
    assert client_for(people.student).get(f"/api/classes/{other.pk}/").status_code == 404


def test_teacher_sees_all_classes(people, client_for, factory):
    factory.school_class()
    res = client_for(people.teacher).get("/api/classes/")
    assert res.json()["count"] == 2


# -------------------------------------------------------------------------- lookups


def test_class_lookup_counts_students(people, client_for):
    res = client_for(people.admin).get("/api/lookups/classes/")
    assert res.status_code == 200
    [row] = res.json()  # unpaginated: a plain list
    assert row["studentCount"] == 1
    assert row["id"] == people.school_class.pk


def test_teacher_lookup_shape(people, client_for):
    res = client_for(people.teacher).get("/api/lookups/teachers/")
    assert res.json() == [{"id": people.teacher.pk, "name": "", "surname": ""}]
