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
    expected = {"enabledLanguages", "defaultLanguage", "currentBranding", "classmateFields"}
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
