"""Deactivating officers, moving categories, and what happens when changes meet."""

import threading

import pytest
from django.db import connection, transaction
from rest_framework.test import APIClient

from accounts.models import Department, Role, StaffChange, User
from complaints import auto_assign, services
from complaints.models import Assignment, Category, Complaint
from config.append_only import HistoryIsPermanent
from tests.conftest import PASSWORD, picture, wait_until_blocked


@pytest.fixture
def as_admin(api, admin):
    api.force_login(admin)
    return api


@pytest.fixture
def second_officer(roads):
    return User.objects.create_user(
        "second@example.com", PASSWORD, name="Second", role=Role.OFFICER, department=roads
    )


@pytest.fixture
def held(complaint, admin, officer):
    """A complaint that the officer is working on."""
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="MEDIUM")
    services.perform(admin, complaint.pk, "assign", officer=officer)
    return services.perform(officer, complaint.pk, "start-work")


def change(client, officer, **data):
    return client.patch(f"/api/admin/officers/{officer.pk}/", data, format="json")


def holder(complaint):
    given = Assignment.objects.filter(complaint=complaint, ended_at=None).first()
    return given and given.officer


def notes():
    return list(StaffChange.objects.order_by("pk").values_list("note", flat=True))


def test_deactivating_without_active_work(as_admin, officer):
    assert change(as_admin, officer, is_active=False).status_code == 200
    assert notes() == ["Deactivated the officer Officer"]


def test_active_work_stops_a_plain_deactivation(as_admin, officer, held):
    shown = as_admin.get("/api/admin/officers/").json()[0]
    assert (shown["active_work"], shown["proofs_waiting"]) == (1, 0)
    refused = change(as_admin, officer, is_active=False)
    assert refused.status_code == 400
    assert refused.json() == {"is_active": ["Hand over this officer's open complaints first."]}
    officer.refresh_from_db()
    assert officer.is_active
    assert holder(held) == officer
    assert notes() == []


def test_handing_over_gives_the_work_to_a_colleague(as_admin, officer, second_officer, held):
    old_deadline = held.deadline_at
    assert change(as_admin, officer, is_active=False, hand_over=True).status_code == 200
    held.refresh_from_db()
    assert (held.status, holder(held), held.deadline_at) == (
        "ASSIGNED",
        second_officer,
        old_deadline,
    )
    assert list(held.history.values_list("action", flat=True))[-2:] == ["hand-over", "auto-assign"]
    assert held.assignments.count() == 2  # The first officer's part is kept.
    assert notes() == [
        "Put 1 complaint of Officer back in the queue",
        "Deactivated the officer Officer",
    ]


def test_handed_over_work_waits_in_the_queue_without_colleagues(as_admin, officer, held):
    assert change(as_admin, officer, is_active=False, hand_over=True).status_code == 200
    held.refresh_from_db()
    assert (held.status, holder(held)) == ("VERIFIED", None)
    assert [row["id"] for row in as_admin.get("/api/admin/dashboard/").json()["queue"]] == [held.pk]


def test_an_inactive_officer_sees_nothing_and_gets_nothing(api, admin, officer, held):
    officer_client = APIClient()
    officer_client.force_login(officer)
    assert officer_client.get(f"/api/complaints/{held.pk}/").status_code == 200
    api.force_login(admin)
    change(api, officer, is_active=False, hand_over=True)
    assert officer_client.get(f"/api/complaints/{held.pk}/").status_code == 403
    assert officer_client.get("/api/complaints/").status_code == 403
    by_hand = api.post(f"/api/complaints/{held.pk}/assign/", {"officer": officer.pk})
    assert by_hand.status_code == 400
    auto_assign.fill(officer.department_id, is_demo=False)
    assert holder(held) is None


def test_proof_is_reviewed_before_deactivation(as_admin, admin, officer, held):
    services.perform(officer, held.pk, "submit-proof", note="Done", uploads=[picture()])
    refused = change(as_admin, officer, is_active=False, hand_over=True)
    assert refused.json() == {"is_active": ["Approve or return this officer's proof first."]}
    services.perform(admin, held.pk, "approve")
    assert change(as_admin, officer, is_active=False).status_code == 200
    assert holder(held) == officer  # Who resolved it stays on record.


def test_work_stuck_with_an_inactive_officer_can_be_recovered(
    as_admin, officer, second_officer, held
):
    """Older versions allowed this state."""
    User.objects.filter(pk=officer.pk).update(is_active=False)
    workload = as_admin.get("/api/admin/dashboard/").json()["workload"]
    assert ("Officer", 1, False) in [(w["name"], w["active"], w["is_active"]) for w in workload]
    assert change(as_admin, officer, is_active=False, hand_over=True).status_code == 200
    assert holder(held) == second_officer


def test_a_new_department_becomes_useful_by_giving_it_a_category(as_admin, admin, complaint, roads):
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    made = as_admin.post("/api/admin/departments/", {"name": "Potholes"}, format="json").json()
    person = {"name": "Pat", "email": "pat@example.com", "department": made["id"]}
    as_admin.post("/api/admin/officers/", person, format="json")
    assert holder(complaint) is None

    category = complaint.sub_type.category
    address = f"/api/admin/categories/{category.pk}/"
    assert as_admin.patch(address, {"department": made["id"]}).status_code == 200
    assert holder(complaint).name == "Pat"
    listed = as_admin.get("/api/admin/categories/").json()
    assert {"id": category.pk, "name": category.name, "department": made["id"]} in listed
    assert notes()[-1] == f"Moved the category {category.name} from Roads to Potholes"


def test_a_category_needs_an_active_department(as_admin, pothole):
    closed = Department.objects.create(name="Closed", is_active=False)
    for department in (closed.pk, None, 999999):
        address = f"/api/admin/categories/{pothole.category_id}/"
        response = as_admin.patch(address, {"department": department}, format="json")
        assert response.status_code == 400
    assert Category.objects.get(pk=pothole.category_id).department.name == "Roads"


def test_changes_are_recorded_and_permanent(as_admin, admin, officer):
    made = as_admin.post("/api/admin/departments/", {"name": "Lifts"}, format="json").json()
    address = f"/api/admin/departments/{made['id']}/"
    as_admin.patch(address, {"name": "Lifts and stairs"}, format="json")
    change(as_admin, officer, department=made["id"], name="Sam")
    change(as_admin, officer, name="Sam")  # Nothing changed, so nothing is recorded.
    rows = as_admin.get("/api/admin/changes/").json()
    assert [(row["admin"], row["note"]) for row in reversed(rows)] == [
        ("Admin", "Added the department Lifts"),
        ("Admin", "Renamed the department Lifts to Lifts and stairs"),
        ("Admin", "Renamed the officer Officer to Sam"),
        ("Admin", "Moved the officer Sam from Roads to Lifts and stairs"),
    ]
    with pytest.raises(HistoryIsPermanent):
        StaffChange.objects.all().delete()


def test_the_demo_admin_sees_no_record_and_changes_nothing(api, admin, pothole):
    StaffChange.objects.create(admin=admin, note="Added the officer Real Person")
    demo = User.objects.create_user("d@example.com", name="Demo", role=Role.ADMIN, is_demo=True)
    api.force_login(demo)
    assert api.get("/api/admin/changes/").json() == []
    address = f"/api/admin/categories/{pothole.category_id}/"
    assert api.patch(address, {"department": 1}).status_code == 403


def in_background(work):
    results = []

    def run():
        try:
            results.append(work())
        finally:
            connection.close()

    return threading.Thread(target=run), results


@pytest.mark.django_db(transaction=True)
def test_manual_assignment_during_deactivation(admin, officer, complaint):
    """The assignment must wait, then see that the officer has left."""
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    client = APIClient()
    client.force_login(admin)
    address = f"/api/complaints/{complaint.pk}/assign/"
    thread, results = in_background(lambda: client.post(address, {"officer": officer.pk}))
    with transaction.atomic():
        locked = User.objects.select_for_update().get(pk=officer.pk)
        locked.is_active = False
        locked.save()
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert results[0].status_code == 400
    assert holder(complaint) is None


@pytest.mark.django_db(transaction=True)
def test_deactivation_during_manual_assignment(admin, officer, complaint):
    """The other way round: the deactivation must notice the work that has just arrived."""
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    client = APIClient()
    client.force_login(admin)
    thread, results = in_background(lambda: change(client, officer, is_active=False))
    with transaction.atomic():
        services.perform(admin, complaint.pk, "assign", officer=officer)
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert results[0].status_code == 400
    officer.refresh_from_db()
    assert officer.is_active


@pytest.mark.django_db(transaction=True)
def test_hand_over_during_a_manual_reassignment(admin, officer, second_officer, held):
    """The complaint has moved by the time it is locked, so it must not be taken away."""
    client = APIClient()
    client.force_login(admin)
    thread, results = in_background(
        lambda: change(client, officer, is_active=False, hand_over=True)
    )
    with transaction.atomic():
        services.perform(admin, held.pk, "reassign", officer=second_officer)
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert results[0].status_code == 200
    assert holder(held) == second_officer
    assert not held.history.filter(action="hand-over").exists()


@pytest.mark.django_db(transaction=True)
@pytest.mark.parametrize("closing_first", [True, False])
def test_a_department_closing_while_an_officer_is_added(admin, closing_first):
    department = Department.objects.create(name="Short-lived")
    client = APIClient()
    client.force_login(admin)
    person = {"name": "New", "email": "new@example.com", "department": department.pk}
    address = f"/api/admin/departments/{department.pk}/"
    if closing_first:
        thread, results = in_background(
            lambda: client.post("/api/admin/officers/", person, format="json")
        )
    else:
        thread, results = in_background(lambda: client.patch(address, {"is_active": False}))
    with transaction.atomic():
        if closing_first:
            Department.objects.filter(pk=department.pk).select_for_update().get()
            Department.objects.filter(pk=department.pk).update(is_active=False)
        else:
            User.objects.create_user(
                "a@example.com", name="A", role=Role.OFFICER, department=department
            )
            connection.check_constraints()
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert results[0].status_code == 400
    department.refresh_from_db()
    assert department.is_active == department.officers.filter(is_active=True).exists()


def test_two_complaints_are_both_handed_over(as_admin, admin, citizen, officer, held, pothole):
    other = services.report(
        citizen, [], title="B", description="B", sub_type=pothole, latitude="23", longitude="72"
    )
    services.perform(admin, other.pk, "start-review")
    services.perform(admin, other.pk, "verify", priority="LOW")
    services.perform(admin, other.pk, "assign", officer=officer)
    change(as_admin, officer, is_active=False, hand_over=True)
    assert set(Complaint.objects.values_list("status", flat=True)) == {"VERIFIED"}
    assert notes()[0] == "Put 2 complaints of Officer back in the queue"
