import threading
from datetime import timedelta

import pytest
from django.db import IntegrityError, connection, transaction
from django.utils import timezone

from accounts.models import Department, Role, User
from complaints import services
from complaints.models import Assignment, Complaint, Status, StatusHistory
from tests.conftest import PASSWORD, picture, wait_until_blocked

# Written out separately from services.RULES, straight from the specification.
ALLOWED = {
    ("SUBMITTED", "start-review"): "UNDER_REVIEW",
    ("UNDER_REVIEW", "verify"): "VERIFIED",
    ("UNDER_REVIEW", "reject"): "REJECTED",
    ("VERIFIED", "assign"): "ASSIGNED",
    ("ASSIGNED", "start-work"): "IN_PROGRESS",
    ("IN_PROGRESS", "submit-proof"): "RESOLUTION_SUBMITTED",
    ("RESOLUTION_SUBMITTED", "return-proof"): "IN_PROGRESS",
    ("RESOLUTION_SUBMITTED", "approve"): "RESOLVED",
    ("ASSIGNED", "reassign"): "ASSIGNED",
    ("IN_PROGRESS", "reassign"): "ASSIGNED",
    ("VERIFIED", "change-priority"): "VERIFIED",
    ("ASSIGNED", "change-priority"): "ASSIGNED",
    ("IN_PROGRESS", "change-priority"): "IN_PROGRESS",
    ("RESOLUTION_SUBMITTED", "change-priority"): "RESOLUTION_SUBMITTED",
    ("ASSIGNED", "add-note"): "ASSIGNED",
    ("IN_PROGRESS", "add-note"): "IN_PROGRESS",
}
ACTIONS = sorted({action for _, action in ALLOWED})
OFFICER_ACTIONS = {"start-work", "add-note", "submit-proof"}


@pytest.fixture(autouse=True)
def assign_by_hand(monkeypatch):
    """These tests check each step alone. test_auto_assign.py checks the automatic one."""
    monkeypatch.setattr("complaints.auto_assign.fill", lambda *args: None)


def make_officer(email, department):
    return User.objects.create_user(
        email, PASSWORD, name=email.split("@")[0], role=Role.OFFICER, department=department
    )


@pytest.fixture
def second_officer(roads):
    return make_officer("second@example.com", roads)


@pytest.fixture
def move(complaint, admin, officer):
    """Bring the complaint to a status by doing the real steps."""
    steps = {
        "UNDER_REVIEW": lambda: do(admin, "start-review"),
        "VERIFIED": lambda: do(admin, "verify", priority="MEDIUM"),
        "ASSIGNED": lambda: do(admin, "assign", officer=officer),
        "IN_PROGRESS": lambda: do(officer, "start-work"),
        "RESOLUTION_SUBMITTED": lambda: do(
            officer, "submit-proof", note="Filled the hole", uploads=[picture()]
        ),
        "RESOLVED": lambda: do(admin, "approve"),
    }

    def do(user, action, **data):
        return services.perform(user, complaint.pk, action, **data)

    def to(status):
        if status == "REJECTED":
            steps["UNDER_REVIEW"]()
            do(admin, "reject", note="Private land")
        elif status != "SUBMITTED":
            for name, step in steps.items():
                step()
                if name == status:
                    break
        complaint.refresh_from_db()
        assert complaint.status == status
        return complaint

    return to


@pytest.fixture
def send(api, complaint):
    def send(user, action, **data):
        api.force_login(user)
        return api.post(f"/api/complaints/{complaint.pk}/{action}/", data)

    return send


def view(api, user, complaint):
    api.force_login(user)
    return api.get(f"/api/complaints/{complaint.pk}/")


@pytest.mark.parametrize("action", ACTIONS)
@pytest.mark.parametrize("status", Status.values)
def test_every_status_with_every_action(
    move, send, complaint, admin, officer, second_officer, status, action
):
    move(status)
    before = Complaint.objects.filter(pk=complaint.pk).values().get()
    events = complaint.history.count()
    data = {
        "verify": {"priority": "HIGH"},
        "change-priority": {"priority": "HIGH"},
        "reject": {"note": "No"},
        "return-proof": {"note": "Not finished"},
        "add-note": {"note": "On the way"},
        "submit-proof": {"note": "Done", "photos": [picture()]},
        "assign": {"officer": officer.pk},
        "reassign": {"officer": second_officer.pk},
    }.get(action, {})
    response = send(officer if action in OFFICER_ACTIONS else admin, action, **data)
    after = Complaint.objects.filter(pk=complaint.pk).values().get()
    if (status, action) in ALLOWED:
        assert response.status_code == 200
        assert response.json()["status"] == after["status"] == ALLOWED[status, action]
        event = complaint.history.last()
        assert complaint.history.count() == events + 1
        assert (event.action, event.old_status, event.new_status) == (
            action,
            status,
            after["status"],
        )
    else:
        # Before assignment the officer cannot see the complaint at all.
        unseen = action in OFFICER_ACTIONS and before["assigned_at"] is None
        assert response.status_code == (404 if unseen else 409)
        assert after == before
        assert complaint.history.count() == events


def test_offered_actions_are_exactly_the_allowed_ones(api, move, admin, officer):
    complaint = move("IN_PROGRESS")
    assert set(view(api, admin, complaint).json()["actions"]) == {"reassign", "change-priority"}
    assert set(view(api, officer, complaint).json()["actions"]) == {"add-note", "submit-proof"}


@pytest.mark.parametrize(
    "status, action, data",
    [
        ("UNDER_REVIEW", "verify", {}),
        ("UNDER_REVIEW", "verify", {"priority": "URGENT"}),
        ("UNDER_REVIEW", "reject", {"note": "  "}),
        ("VERIFIED", "assign", {}),
        ("ASSIGNED", "add-note", {}),
        ("ASSIGNED", "change-priority", {"priority": "MEDIUM"}),
        ("IN_PROGRESS", "submit-proof", {"note": "Done"}),
        ("IN_PROGRESS", "submit-proof", {"note": ""}),
        ("RESOLUTION_SUBMITTED", "return-proof", {}),
    ],
)
def test_required_details(move, send, complaint, admin, officer, status, action, data):
    move(status)
    user = officer if action in OFFICER_ACTIONS else admin
    assert send(user, action, **data).status_code == 400
    complaint.refresh_from_db()
    assert complaint.status == status


def test_only_an_active_officer_of_the_right_department(move, send, complaint, admin, roads):
    move("VERIFIED")
    inactive = make_officer("inactive@example.com", roads)
    inactive.is_active = False
    inactive.save()
    elsewhere = make_officer("water@example.com", Department.objects.create(name="Elsewhere"))
    for person in (inactive, elsewhere, admin, complaint.citizen):
        assert send(admin, "assign", officer=person.pk).status_code == 400
    assert not Assignment.objects.exists()


@pytest.mark.parametrize("broken", [Assignment, StatusHistory])
def test_a_failure_during_assignment_saves_nothing(move, complaint, admin, officer, broken):
    move("VERIFIED")
    before = Complaint.objects.filter(pk=complaint.pk).values().get()
    events = complaint.history.count()

    def fail(*args, **kwargs):
        raise RuntimeError("failed midway")

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(broken, "save", fail)
        with pytest.raises(RuntimeError):
            services.perform(admin, complaint.pk, "assign", officer=officer)
    assert Complaint.objects.filter(pk=complaint.pk).values().get() == before
    assert not Assignment.objects.exists()
    assert complaint.history.count() == events


def test_database_refuses_two_open_assignments(move, complaint, admin, second_officer):
    move("ASSIGNED")
    with pytest.raises(IntegrityError), transaction.atomic():
        Assignment.objects.create(
            complaint=complaint,
            officer=second_officer,
            assigned_by=admin,
            started_at=timezone.now(),
        )


def test_reassignment_keeps_the_deadline_and_moves_access(
    api, move, send, complaint, admin, officer, second_officer
):
    move("IN_PROGRESS")
    photo = complaint.photos.first()
    first = (complaint.assigned_at, complaint.deadline_at)
    assert send(admin, "reassign", officer=officer.pk).status_code == 400
    assert send(admin, "reassign", officer=second_officer.pk).status_code == 200
    complaint.refresh_from_db()
    assert (complaint.assigned_at, complaint.deadline_at) == first
    old, new = complaint.assignments.all()
    assert old.ended_at == new.started_at
    assert new.ended_at is None

    assert view(api, officer, complaint).status_code == 404
    assert api.get(f"/api/photos/{photo.pk}/").status_code == 404
    assert api.get("/api/complaints/").json()["count"] == 0
    assert send(officer, "start-work").status_code == 404
    assert view(api, second_officer, complaint).status_code == 200
    assert api.get("/api/complaints/").json()["count"] == 1


def test_priority_change_moves_the_deadline_from_the_first_assignment(
    move, send, complaint, admin, second_officer
):
    move("ASSIGNED")
    start = timezone.now() - timedelta(days=3)
    Complaint.objects.filter(pk=complaint.pk).update(
        assigned_at=start, deadline_at=start + timedelta(days=5)
    )
    send(admin, "reassign", officer=second_officer.pk)
    assert send(admin, "change-priority", priority="CRITICAL").status_code == 200
    complaint.refresh_from_db()
    assert complaint.deadline_at == start + timedelta(days=1)
    assert complaint.is_overdue
    assert complaint.history.last().note == "Priority changed from Medium to Critical"


@pytest.mark.parametrize(
    "priority, days", [("CRITICAL", 1), ("HIGH", 2), ("MEDIUM", 5), ("LOW", 10)]
)
def test_deadline_for_each_priority(move, complaint, admin, officer, priority, days):
    move("UNDER_REVIEW")
    services.perform(admin, complaint.pk, "verify", priority=priority)
    done = services.perform(admin, complaint.pk, "assign", officer=officer)
    assert done.deadline_at - done.assigned_at == timedelta(days=days)


def test_returning_proof_keeps_the_deadline(move, complaint, admin):
    deadline = move("RESOLUTION_SUBMITTED").deadline_at
    done = services.perform(admin, complaint.pk, "return-proof", note="Still rough")
    assert done.deadline_at == deadline


def test_times_before_assignment_after_it_and_when_overdue(
    api, move, complaint, admin, officer, monkeypatch
):
    now = timezone.now()
    monkeypatch.setattr("django.utils.timezone.now", lambda: now)
    move("VERIFIED")
    Complaint.objects.filter(pk=complaint.pk).update(reported_at=now - timedelta(days=2))
    day = 24 * 60 * 60

    def times():
        data = view(api, admin, complaint).json()
        return data["elapsed_seconds"], data["remaining_seconds"], data["is_overdue"]

    assert times() == (2 * day, None, False)
    services.perform(admin, complaint.pk, "assign", officer=officer)
    assert times() == (2 * day, 5 * day, False)
    assert api.get("/api/complaints/?show=OVERDUE").json()["count"] == 0

    later = now + timedelta(days=6)
    api.logout()
    monkeypatch.setattr("django.utils.timezone.now", lambda: later)
    assert times() == (8 * day, -day, True)
    assert api.get("/api/complaints/?show=OVERDUE").json()["count"] == 1

    services.perform(officer, complaint.pk, "start-work")
    services.perform(officer, complaint.pk, "submit-proof", note="Done", uploads=[picture()])
    services.perform(admin, complaint.pk, "approve")
    # The clock stops at approval.
    much_later = later + timedelta(days=3)
    monkeypatch.setattr("django.utils.timezone.now", lambda: much_later)
    assert times() == (8 * day, None, False)


def test_filters(api, move, admin):
    move("REJECTED")
    api.force_login(admin)
    counts = {
        show: api.get(f"/api/complaints/?show={show}").json().get("count")
        for show in ("OPEN", "REJECTED", "VERIFIED", "nonsense")
    }
    assert counts == {"OPEN": 0, "REJECTED": 1, "VERIFIED": 0, "nonsense": None}


def test_who_sees_which_photo_and_note(api, move, send, complaint, admin, officer):
    move("IN_PROGRESS")
    send(officer, "add-note", note="Need more tar", photos=[picture()])
    send(officer, "submit-proof", note="First try", photos=[picture()])
    send(admin, "return-proof", note="Still rough")
    send(officer, "submit-proof", note="Second try", photos=[picture(), picture()])
    citizen = complaint.citizen

    def seen(user):
        data = view(api, user, complaint).json()
        photos = [(p["kind"], p["submission_round"]) for p in data["photos"]]
        reachable = [
            (p.kind, p.submission_round)
            for p in complaint.photos.all()
            if api.get(f"/api/photos/{p.pk}/").status_code == 200
        ]
        assert photos == reachable
        return photos, [event["note"] for event in data["history"] if event["note"]]

    everything = [("REPORT", 0), ("PROGRESS", 0), ("PROOF", 1), ("PROOF", 2), ("PROOF", 2)]
    assert seen(officer)[0] == seen(admin)[0] == everything
    assert "Need more tar" in seen(admin)[1]
    assert seen(citizen) == ([("REPORT", 0)], [])
    send(admin, "approve")
    assert seen(citizen) == ([("REPORT", 0), ("PROOF", 2), ("PROOF", 2)], ["Second try"])


def test_citizen_sees_the_reason_but_no_staff_names(api, move, complaint, officer, admin):
    move("REJECTED")
    data = view(api, complaint.citizen, complaint).json()
    assert data["history"][-1]["note"] == "Private land"
    assert [event["by"] for event in data["history"]] == ["Citizen", "Admin", "Admin"]
    assert data["admin"] is None
    assert data["actions"] == []


def test_citizen_details_are_for_admins_only(api, move, officer, admin):
    complaint = move("ASSIGNED")
    assert b"citizen@example.com" not in view(api, officer, complaint).content
    shown = view(api, admin, complaint).json()["admin"]
    assert shown["citizen_email"] == "citizen@example.com"
    assert shown["officer"]["id"] == officer.pk


def test_failed_proof_leaves_no_files(move, send, complaint, officer, photo_folder):
    move("ASSIGNED")
    before = set(photo_folder.rglob("*.jpg"))
    assert send(officer, "submit-proof", note="Early", photos=[picture()]).status_code == 409
    assert set(photo_folder.rglob("*.jpg")) == before


def test_an_officer_sees_no_names_and_no_workload_of_colleagues(api, move, officer, admin):
    complaint = move("IN_PROGRESS")
    StatusHistory.objects.create(
        complaint=complaint,
        action="auto-assign",
        new_status=complaint.status,
        note="Assigned to Somebody automatically, with 2 active",
    )
    services.perform(officer, complaint.pk, "add-note", note="Road closed")
    history = view(api, officer, complaint).json()["history"]
    assert {event["by"] for event in history} == {"Citizen", "Admin", "Officer", "SmartCity"}
    assert [event["note"] for event in history if event["note"]] == [
        "Priority: Medium",
        "Road closed",
    ]
    names = {event["by"] for event in view(api, admin, complaint).json()["history"]}
    assert "officer" in {name.lower() for name in names}


def test_an_officer_with_open_work_cannot_change_department(api, move, admin, officer):
    complaint = move("RESOLUTION_SUBMITTED")
    other = Department.objects.create(name="Elsewhere")
    api.force_login(admin)
    address = f"/api/admin/officers/{officer.pk}/"
    assert api.patch(address, {"department": other.pk}).status_code == 400
    assert api.patch(address, {"is_active": False}).status_code == 400
    services.perform(admin, complaint.pk, "approve")
    assert api.patch(address, {"department": other.pk}).status_code == 200


@pytest.mark.django_db(transaction=True)
def test_two_admins_assign_at_once(move, complaint, admin, officer, second_officer):
    """Two real PostgreSQL connections: one wins, the other gets a 409."""
    from rest_framework.test import APIClient

    move("VERIFIED")
    other_admin = User.objects.create_user("b@example.com", PASSWORD, name="B", role=Role.ADMIN)
    clients = []
    for user in (admin, other_admin):
        client = APIClient()
        client.force_login(user)
        clients.append(client)
    ready = threading.Barrier(2)
    results = []

    def assign(client, person):
        try:
            ready.wait()
            address = f"/api/complaints/{complaint.pk}/assign/"
            results.append(client.post(address, {"officer": person.pk}).status_code)
        finally:
            connection.close()

    threads = [
        threading.Thread(target=assign, args=pair)
        for pair in zip(clients, (officer, second_officer), strict=True)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(results) == [200, 409]
    assert Assignment.objects.count() == 1
    assert complaint.history.filter(action="assign").count() == 1


@pytest.mark.django_db(transaction=True)
def test_an_officer_waiting_during_reassignment_loses_access(
    move, complaint, admin, officer, second_officer
):
    """The old officer's request waits for the lock, then sees the new assignment."""
    from rest_framework.exceptions import NotFound

    move("ASSIGNED")
    outcome = []

    def start_work():
        try:
            services.perform(officer, complaint.pk, "start-work")
            outcome.append("done")
        except NotFound:
            outcome.append("not found")
        finally:
            connection.close()

    thread = threading.Thread(target=start_work)
    with transaction.atomic():
        services.perform(admin, complaint.pk, "reassign", officer=second_officer)
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert outcome == ["not found"]
