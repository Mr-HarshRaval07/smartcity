import pytest

from accounts.models import Department, User
from tests.conftest import reset_link


@pytest.fixture
def as_admin(api, admin):
    api.force_login(admin)
    return api


def test_admin_creates_an_officer_who_chooses_their_own_password(as_admin, roads, mailoutbox):
    response = as_admin.post(
        "/api/admin/officers/",
        {"email": "New@example.com", "name": "New", "department": roads.pk, "role": "ADMIN"},
        format="json",
    )
    assert response.status_code == 201
    assert "password" not in response.json()
    user = User.objects.get(email="new@example.com")
    assert user.role == "OFFICER"
    assert not user.has_usable_password()
    address, uid, token = reset_link(mailoutbox[0])
    assert address.endswith("/reset-password")  # All that a server sees.
    data = {"uid": uid, "token": token, "password": "a-new-long-password"}
    assert (
        as_admin.post("/api/auth/password-reset/confirm/", data, format="json").status_code == 200
    )
    user.refresh_from_db()
    assert user.check_password("a-new-long-password")


def test_failed_email_leaves_no_account(as_admin, roads, monkeypatch):
    def fail(*args, **kwargs):
        raise OSError("mail server is down")

    monkeypatch.setattr("accounts.emails.send_mail", fail)
    with pytest.raises(OSError):
        as_admin.post(
            "/api/admin/officers/",
            {"email": "new@example.com", "name": "New", "department": roads.pk},
            format="json",
        )
    assert not User.objects.filter(email="new@example.com").exists()


def test_officer_needs_an_active_department(as_admin):
    closed = Department.objects.create(name="Closed", is_active=False)
    for department in (None, closed.pk):
        response = as_admin.post(
            "/api/admin/officers/",
            {"email": "new@example.com", "name": "New", "department": department},
            format="json",
        )
        assert response.status_code == 400
        assert "department" in response.json()


def test_admin_can_move_and_deactivate_an_officer(as_admin, officer):
    water = Department.objects.get(name="Water")
    response = as_admin.patch(
        f"/api/admin/officers/{officer.pk}/",
        {"department": water.pk, "is_active": False},
        format="json",
    )
    assert response.status_code == 200
    officer.refresh_from_db()
    assert (officer.department, officer.is_active) == (water, False)


def test_officer_address_cannot_reach_other_roles(as_admin, citizen):
    response = as_admin.patch(
        f"/api/admin/officers/{citizen.pk}/", {"is_active": False}, format="json"
    )
    assert response.status_code == 404


def test_department_names_are_unique_and_cannot_close_with_active_officers(as_admin, officer):
    duplicate = as_admin.post("/api/admin/departments/", {"name": "ROADS"}, format="json")
    assert duplicate.status_code == 400
    address = f"/api/admin/departments/{officer.department_id}/"
    assert as_admin.patch(address, {"is_active": False}, format="json").status_code == 400
    officer.is_active = False
    officer.save()
    refused = as_admin.patch(address, {"is_active": False}, format="json")
    assert refused.json() == {"is_active": ["Move its complaint categories first."]}
    elsewhere = Department.objects.create(name="Elsewhere")
    officer.department.categories.update(department=elsewhere)
    assert as_admin.patch(address, {"is_active": False}, format="json").status_code == 200


def test_officer_cannot_be_reactivated_into_a_closed_department(as_admin, officer):
    address = f"/api/admin/officers/{officer.pk}/"
    as_admin.patch(address, {"is_active": False})
    Department.objects.filter(pk=officer.department_id).update(is_active=False)

    response = as_admin.patch(address, {"is_active": True})
    assert response.status_code == 400
    assert response.json() == {"is_active": ["Reopen the department or move the officer first."]}

    open_department = Department.objects.create(name="Lighting")
    both = {"is_active": True, "department": open_department.pk}
    assert as_admin.patch(address, both).status_code == 200
