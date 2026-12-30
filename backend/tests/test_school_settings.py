"""The current school and its settings: who reads, who writes, and what the settings change."""

import pytest
from django.core.exceptions import ValidationError

from apps.accounts.models import RoleKind
from apps.audit.models import AuditLog
from apps.tenancy.models import SchoolSettings
from apps.tenancy.services import create_school

URL = "/api/school/"
SETTINGS_URL = "/api/school/settings/"
CLASSMATES_URL = "/api/students/classmates/"
KINDS = [kind.value for kind in RoleKind]
ACTION = "school.settings.update"


def settings_of(school):
    return SchoolSettings.objects.get(school=school)


def patch(client, body):
    return client.patch(SETTINGS_URL, body, format="json")


@pytest.mark.parametrize("kind", KINDS)
def test_every_kind_reads_the_school(kind, users, school, client_for):
    res = client_for(users[kind]).get(URL)
    assert res.status_code == 200
    data = res.json()
    assert set(data) == {"id", "slug", "name", "status", "timezone", "settings"}
    assert data["id"] == school.pk and data["name"] == {"en": "School A"}
    expected = {
        "enabledLanguages", "defaultLanguage", "currentBranding", "classmateFields",
        "workingDays", "dayStartsAt", "dayEndsAt",
    }  # fmt: skip
    if kind == "admin":
        expected.add("contractBranding")  # managers only
    assert set(data["settings"]) == expected
    assert data["settings"]["classmateFields"] == ["name", "surname", "img"]


def test_no_school_is_403(make_user, client_for, api):
    nobody = make_user("admin", school=None)
    assert client_for(nobody).get(URL).status_code == 403
    assert patch(client_for(nobody), {}).status_code == 403
    assert api.get(URL).status_code == 403  # not logged in


def test_school_without_a_settings_row_shows_defaults(users, school, client_for):
    settings_of(school).delete()
    res = client_for(users["student"]).get(URL)
    assert res.json()["settings"]["classmateFields"] == ["name", "surname", "img"]


def test_manager_changes_settings_and_it_is_audited(users, school, client_for):
    SchoolSettings.objects.filter(school=school).update(enabled_languages=["en", "ar"])
    body = {
        "classmateFields": ["email", "name", "name"],
        "currentBranding": {"color": "#000"},
        "defaultLanguage": "ar",
    }
    res = patch(client_for(users["admin"]), body)
    assert res.status_code == 200, res.json()
    assert res.json()["classmateFields"] == ["name", "email"]  # fixed order, no duplicates
    row = settings_of(school)
    assert row.current_branding == {"color": "#000"} and row.default_language == "ar"

    log = AuditLog.objects.get(action=ACTION)
    assert log.school_id == school.pk and log.actor_user == users["admin"]
    assert log.before == {
        "classmate_fields": ["name", "surname", "img"],
        "current_branding": {},
        "default_language": "en",
    }
    assert log.after == {
        "classmate_fields": ["name", "email"],
        "current_branding": {"color": "#000"},
        "default_language": "ar",
    }


def test_patch_that_changes_nothing_is_not_audited(users, client_for):
    body = {"defaultLanguage": "en", "classmateFields": ["img", "surname", "name"]}
    assert patch(client_for(users["admin"]), body).status_code == 200
    assert not AuditLog.objects.filter(action=ACTION).exists()


def test_manager_cannot_change_contract_level_settings(users, school, client_for):
    body = {"enabledLanguages": ["ar"], "contractBranding": {"logo": "x"}}
    assert patch(client_for(users["admin"]), body).status_code == 200  # unknown keys are ignored
    row = settings_of(school)
    assert row.enabled_languages == ["en"] and row.contract_branding == {}


@pytest.mark.parametrize("kind", ["teacher", "student", "parent"])
def test_only_the_manager_writes(kind, users, school, client_for):
    res = patch(client_for(users[kind]), {"classmateFields": []})
    assert res.status_code == 403
    assert settings_of(school).classmate_fields == ["name", "surname", "img"]


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"classmateFields": ["name", "phone"]}, "classmateFields"),
        ({"classmateFields": "name"}, "classmateFields"),
        ({"defaultLanguage": "ar"}, "defaultLanguage"),  # not enabled
        ({"currentBranding": ["red"]}, "currentBranding"),
        ({"currentBranding": {"size": 3}}, "currentBranding"),
    ],
)
def test_invalid_values_are_400(body, field, users, school, client_for):
    res = patch(client_for(users["admin"]), body)
    assert res.status_code == 400
    assert field in res.json()
    assert not AuditLog.objects.filter(action=ACTION).exists()


def test_manager_changes_the_week_and_hours(users, school, client_for):
    body = {
        "workingDays": ["FRIDAY", "MONDAY"],
        "dayStartsAt": "08:00",
        "dayEndsAt": "16:30",
    }
    res = patch(client_for(users["admin"]), body)
    assert res.status_code == 200, res.json()
    assert res.json()["workingDays"] == ["MONDAY", "FRIDAY"]  # week order
    data = client_for(users["student"]).get(URL).json()["settings"]
    assert data["workingDays"] == ["MONDAY", "FRIDAY"]
    assert (data["dayStartsAt"], data["dayEndsAt"]) == ("08:00:00", "16:30:00")

    log = AuditLog.objects.get(action=ACTION)
    assert log.before == {
        "working_days": ["SUNDAY", "MONDAY", "TUESDAY", "WEDNESDAY", "THURSDAY"],
        "day_starts_at": "07:30:00",
        "day_ends_at": "15:00:00",
    }
    assert log.after == {
        "working_days": ["MONDAY", "FRIDAY"],
        "day_starts_at": "08:00:00",
        "day_ends_at": "16:30:00",
    }


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"workingDays": []}, "workingDays"),
        ({"workingDays": ["MONDAY", "MONDAY"]}, "workingDays"),
        ({"workingDays": ["FUNDAY"]}, "workingDays"),
        ({"workingDays": "MONDAY"}, "workingDays"),
        ({"dayStartsAt": "soon"}, "dayStartsAt"),
        ({"dayEndsAt": "07:30"}, "dayEndsAt"),  # not after the start
        ({"dayStartsAt": "10:00", "dayEndsAt": "09:00"}, "dayEndsAt"),
    ],
)
def test_invalid_week_and_hours_are_400(body, field, users, school, client_for):
    res = patch(client_for(users["admin"]), body)
    assert res.status_code == 400
    assert field in res.json(), res.json()
    row = settings_of(school)
    assert len(row.working_days) == 5 and str(row.day_ends_at) == "15:00:00"
    assert not AuditLog.objects.filter(action=ACTION).exists()


@pytest.mark.parametrize("value", [[], ["MONDAY", "MONDAY"], ["FUNDAY"], "MONDAY", [["MONDAY"]]])
def test_model_refuses_invalid_working_days(value, school):
    row = settings_of(school)
    row.working_days = value
    with pytest.raises(ValidationError) as e:
        row.full_clean()
    assert "working_days" in e.value.message_dict


@pytest.mark.parametrize("value", [["phone"], "name", {"name": True}])
def test_model_refuses_invalid_classmate_fields(value, school):
    row = settings_of(school)
    row.classmate_fields = value
    with pytest.raises(ValidationError):
        row.full_clean()


def test_setting_changes_what_classmates_show(people, client_for, factory):
    factory.student(school_class=people.school_class)
    student = client_for(people.student)
    [row] = student.get(CLASSMATES_URL).json()["results"]
    assert set(row) == {"id", "name", "surname", "img"}

    assert (
        patch(client_for(people.admin), {"classmateFields": ["name", "email"]}).status_code == 200
    )
    [row] = student.get(CLASSMATES_URL).json()["results"]
    assert set(row) == {"id", "name", "email"}

    assert patch(client_for(people.admin), {"classmateFields": []}).status_code == 200
    [row] = student.get(CLASSMATES_URL).json()["results"]
    assert set(row) == {"id"}


def test_one_schools_manager_never_touches_another(users, make_user, client_for):
    other = create_school(slug="school-b", name={"en": "School B"})
    other_admin = make_user("admin", school=other, username="admin_b")
    patch(client_for(users["admin"]), {"classmateFields": ["name"]})
    assert settings_of(other).classmate_fields == ["name", "surname", "img"]
    data = client_for(other_admin).get(URL).json()
    assert data["id"] == other.pk
    assert data["settings"]["classmateFields"] == ["name", "surname", "img"]
