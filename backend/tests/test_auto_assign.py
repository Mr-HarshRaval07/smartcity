"""The assignment rules in section 4 of the specification, checked through the real API."""

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from io import StringIO

import pytest
from django.core.management import CommandError, call_command
from django.db import connection, transaction
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import Department, Role, User
from complaints import auto_assign, services
from complaints.models import Assignment, Category, Complaint, Status, StatusHistory, SubType
from tests.conftest import PASSWORD, picture, wait_until_blocked


def make_officer(name, department, **fields):
    return User.objects.create_user(
        f"{name.lower()}@example.com",
        PASSWORD,
        name=name,
        role=Role.OFFICER,
        department=department,
        **fields,
    )


@pytest.fixture
def new(citizen, pothole, admin):
    """Make a complaint that is ready to verify. With a priority, it is verified and waiting."""

    def new(priority=None, days_waiting=0, by=citizen, title="Pothole"):
        complaint = services.report(
            by,
            [],
            title=title,
            description="Test",
            sub_type=pothole,
            latitude="23",
            longitude="72",
        )
        start = timezone.now() - timedelta(days=days_waiting)
        services.perform(admin, complaint.pk, "start-review", at=start)
        if priority:
            services.perform(admin, complaint.pk, "verify", priority=priority, at=start)
        return complaint

    return new


@pytest.fixture
def act(api):
    def act(user, complaint, action, **data):
        api.force_login(user)
        response = api.post(f"/api/complaints/{complaint.pk}/{action}/", data)
        assert response.status_code == 200, response.content
        return response.json()

    return act


@pytest.fixture
def busy(new, admin):
    """Give an officer some complaints by hand."""

    def busy(officer, count):
        items = [new("MEDIUM") for _ in range(count)]
        for item in items:
            services.perform(admin, item.pk, "assign", officer=officer)
        return items

    return busy


def fill(department):
    auto_assign.fill(department.pk, is_demo=False)


def holder(complaint):
    given = Assignment.objects.filter(complaint=complaint, ended_at=None).first()
    return given and given.officer


def titles():
    waiting = auto_assign.in_queue_order(Complaint.objects.all())
    return [complaint.title for complaint in waiting]


def test_verifying_gives_it_to_the_officer_with_the_least_work(
    act, new, busy, admin, officer, roads
):
    second = make_officer("Second", roads)
    busy(officer, 2)
    busy(second, 1)
    data = act(admin, new(), "verify", priority="LOW")
    assert data["status"] == "ASSIGNED"
    assert data["admin"]["officer"]["id"] == second.pk
    assert data["deadline_at"]
    verified, assigned = data["history"][-2:]
    assert (verified["action"], assigned["action"]) == ("verify", "auto-assign")
    assert assigned["by"] == "SmartCity"
    assert assigned["note"] == "Assigned to Second automatically, with 1 active"


def test_a_tie_goes_to_whoever_has_waited_longest(act, new, admin, officer, roads):
    second = make_officer("Second", roads)
    turns = []
    for _ in range(4):
        item = new()
        act(admin, item, "verify", priority="LOW")
        turns.append(holder(item))
    assert turns == [officer, second, officer, second]


@pytest.mark.parametrize(
    "priority, assigned", [("CRITICAL", True), ("HIGH", True), ("MEDIUM", False), ("LOW", False)]
)
def test_only_urgent_work_goes_above_the_limit(act, new, busy, admin, officer, priority, assigned):
    busy(officer, auto_assign.WORK_LIMIT)
    data = act(admin, new(), "verify", priority=priority)
    assert data["status"] == ("ASSIGNED" if assigned else "VERIFIED")
    if assigned:
        assert "Above the usual limit" in data["history"][-1]["note"]
        assert data["admin"]["queue"] is None
    else:
        assert data["deadline_at"] is None
        queue = data["admin"]["queue"]
        assert (queue["place"], queue["is_late"], queue["has_officers"]) == (1, False, True)


def test_queue_order_and_no_starvation(new):
    new("LOW", 3, title="low 3 days")
    new("LOW", 11, title="low 11 days")
    new("MEDIUM", 1, title="medium 1 day")
    new("MEDIUM", 2, title="medium 2 days")
    new("MEDIUM", 6, title="medium 6 days")
    new("HIGH", 0, title="high")
    new("CRITICAL", 0, title="critical")
    assert titles() == [
        "critical",
        "high",
        "low 11 days",
        "medium 6 days",
        "medium 2 days",
        "medium 1 day",
        "low 3 days",
    ]


def test_an_old_low_complaint_is_reached_while_medium_ones_keep_arriving(new, busy, officer, roads):
    """Finish one job a day while a new Medium complaint arrives every day."""
    old = new("LOW", 11, title="old")
    active = busy(officer, auto_assign.WORK_LIMIT)
    for _ in range(3):
        new("MEDIUM")
    services.perform(officer, active[0].pk, "start-work")
    services.perform(officer, active[0].pk, "submit-proof", note="Done", uploads=[picture()])
    fill(roads)
    assert holder(old) == officer


def test_submitting_proof_takes_the_next_one(act, new, busy, admin, officer):
    first, *_ = busy(officer, auto_assign.WORK_LIMIT)
    low, medium = new("LOW"), new("MEDIUM")
    act(officer, first, "start-work")
    assert holder(medium) is None
    act(officer, first, "submit-proof", note="Done", photos=[picture()])
    assert (holder(medium), holder(low)) == (officer, None)
    # A return goes above the limit, and nothing already given is taken away.
    act(admin, first, "return-proof", note="Not yet")
    assert holder(medium) == holder(first) == officer


def test_reassigning_frees_a_place(act, new, busy, admin, officer, roads):
    first, *_ = busy(officer, auto_assign.WORK_LIMIT)
    second = make_officer("Second", roads)
    busy(second, auto_assign.WORK_LIMIT)
    waiting = new("LOW")
    act(admin, first, "reassign", officer=second.pk)
    assert holder(waiting) == officer


def test_raising_the_priority_ends_the_wait(act, new, busy, admin, officer):
    busy(officer, auto_assign.WORK_LIMIT)
    waiting = new("LOW")
    data = act(admin, waiting, "change-priority", priority="HIGH")
    assert data["status"] == "ASSIGNED"
    assert holder(waiting) == officer


def test_everything_waits_without_officers_until_one_is_added(api, act, new, admin, roads):
    critical = new()
    data = act(admin, critical, "verify", priority="CRITICAL")
    assert data["status"] == "VERIFIED"
    assert data["admin"]["queue"]["has_officers"] is False
    lows = [new("LOW") for _ in range(4)]

    person = {"name": "New", "email": "new@example.com", "department": roads.pk}
    assert api.post("/api/admin/officers/", person, format="json").status_code == 201
    assert holder(critical).email == "new@example.com"
    # The Critical one uses one of the three places.
    assert [holder(low) is not None for low in lows] == [True, True, False, False]


def test_a_returning_officer_takes_waiting_work(api, new, admin, officer):
    officer.is_active = False
    officer.save()
    waiting = new("LOW")
    api.force_login(admin)
    address = f"/api/admin/officers/{officer.pk}/"
    assert api.patch(address, {"is_active": True}).status_code == 200
    assert holder(waiting) == officer


def test_who_is_never_chosen(new, roads):
    make_officer("Inactive", roads, is_active=False)
    make_officer("Demo", roads, is_demo=True)
    make_officer("Elsewhere", Department.objects.create(name="Elsewhere"))
    waiting = new("CRITICAL")
    fill(roads)
    assert holder(waiting) is None


def test_an_admin_can_still_assign_by_hand_above_the_limit(act, new, busy, admin, officer):
    busy(officer, auto_assign.WORK_LIMIT)
    waiting = new("LOW")
    act(admin, waiting, "assign", officer=officer.pk)
    assert holder(waiting) == officer


def test_officers_and_citizens_do_not_see_the_queue(api, new, busy, officer, citizen):
    busy(officer, auto_assign.WORK_LIMIT)
    waiting = new("LOW")
    api.force_login(citizen)
    assert api.get(f"/api/complaints/{waiting.pk}/").json()["admin"] is None
    for person in (officer, citizen):
        api.force_login(person)
        assert api.get("/api/admin/dashboard/").status_code == 403


def test_admin_sees_how_much_work_each_officer_has(api, busy, admin, officer):
    busy(officer, 2)
    api.force_login(admin)
    assert api.get("/api/admin/officers/").json()[0]["active_work"] == 2


def test_a_failure_assigns_nothing(new, officer, roads, monkeypatch):
    waiting = new("LOW")

    def fail(*args, **kwargs):
        raise RuntimeError("failed midway")

    monkeypatch.setattr(StatusHistory, "save", fail)
    with pytest.raises(RuntimeError):
        fill(roads)
    waiting.refresh_from_db()
    assert waiting.status == Status.VERIFIED
    assert waiting.deadline_at is None
    assert not Assignment.objects.exists()


def fail(*args, **kwargs):
    raise RuntimeError("the database went away")


def verify_while_broken(api, admin, complaint, monkeypatch):
    with monkeypatch.context() as broken:
        broken.setattr(auto_assign, "available_officers", fail)
        api.force_login(admin)
        address = f"/api/complaints/{complaint.pk}/verify/"
        # An officer count is also read for the reply, so only the assignment may break.
        broken.setattr(auto_assign, "place_in_queue", lambda complaint: None)
        broken.setattr("complaints.serializers.place_in_queue", lambda complaint: None)
        return api.post(address, {"priority": "LOW"})


def test_a_failed_assignment_does_not_undo_or_hide_the_verification(
    api, new, admin, officer, monkeypatch, caplog
):
    complaint = new()
    response = verify_while_broken(api, admin, complaint, monkeypatch)
    assert (response.status_code, response.json()["status"]) == (200, "VERIFIED")
    assert "Automatic assignment failed for department" in caplog.text
    assert "the database went away" in caplog.text
    queue = api.get("/api/admin/dashboard/").json()["queue"]
    assert [row["id"] for row in queue] == [complaint.pk]
    actions = list(complaint.history.values_list("action", flat=True))
    assert actions == ["report", "start-review", "verify"]


def test_a_failed_assignment_can_be_retried_without_repeats(api, new, admin, officer, monkeypatch):
    complaint = new()
    verify_while_broken(api, admin, complaint, monkeypatch)
    for _ in range(3):
        assert api.post("/api/admin/queue/retry/").json() == {"failed": 0, "queue": []}
        call_command("fill_queues", stdout=StringIO())
    assert holder(complaint) == officer
    assert complaint.assignments.count() == 1
    assert complaint.history.filter(action="auto-assign").count() == 1


def test_a_failed_assignment_can_be_done_by_hand(api, act, new, admin, officer, monkeypatch):
    complaint = new()
    verify_while_broken(api, admin, complaint, monkeypatch)
    act(admin, complaint, "assign", officer=officer.pk)
    api.post("/api/admin/queue/retry/")
    assert complaint.assignments.count() == 1


def test_a_retry_that_fails_again_says_so(api, new, admin, officer, monkeypatch):
    new("LOW")
    api.force_login(admin)
    monkeypatch.setattr(auto_assign, "fill", fail)
    data = api.post("/api/admin/queue/retry/").json()
    assert (data["failed"], len(data["queue"])) == (1, 1)
    with pytest.raises(CommandError):
        call_command("fill_queues", stdout=StringIO())


def test_one_broken_queue_does_not_stop_the_others(new, officer, roads, monkeypatch):
    waiting = new("LOW")
    other = Department.objects.create(name="Broken")
    category = Category.objects.create(code="broken", name="Broken", department=other)
    waiting_elsewhere = new("LOW")
    kind = SubType.objects.create(code="broken", name="Broken", category=category)
    Complaint.objects.filter(pk=waiting_elsewhere.pk).update(sub_type=kind)
    real = auto_assign.fill
    monkeypatch.setattr(
        auto_assign, "fill", lambda pk, is_demo: fail() if pk == other.pk else real(pk, is_demo)
    )
    assert auto_assign.retry(Complaint.objects.all()) == 1
    assert holder(waiting) == officer


def test_the_demo_admin_retries_demo_complaints_only(api, new, officer, roads):
    waiting = new("LOW")
    demo = User.objects.create_user("d@example.com", name="Demo", role=Role.ADMIN, is_demo=True)
    api.force_login(demo)
    assert api.post("/api/admin/queue/retry/").json() == {"failed": 0, "queue": []}
    assert holder(waiting) is None


@pytest.mark.django_db(transaction=True)
def test_many_retries_at_once_assign_once(new, admin, officer, roads):
    second = make_officer("Second", roads)
    items = [new("LOW") for _ in range(8)]

    def retry(_):
        try:
            client = APIClient()
            client.force_login(admin)
            return client.post("/api/admin/queue/retry/").json()["failed"]
        finally:
            connection.close()

    with ThreadPoolExecutor(6) as pool:
        assert list(pool.map(retry, range(12))) == [0] * 12
    limit = auto_assign.WORK_LIMIT
    assert [person.assignments.count() for person in (officer, second)] == [limit, limit]
    given = [item for item in items if holder(item)]
    assert len(given) == 2 * limit
    for item in given:
        assert item.history.filter(action="auto-assign").count() == 1


@pytest.mark.django_db(transaction=True)
def test_two_at_once_cannot_both_take_the_last_place(new, busy, admin, officer, roads):
    """The second verification arrives while the first assignment is not saved yet.

    The first is verified in the same unsaved transaction, so the second request cannot see
    it at all. Only the department and officer locks can make that request wait.
    """
    busy(officer, auto_assign.WORK_LIMIT - 1)
    second = new()
    client = APIClient()
    client.force_login(admin)
    results = []

    def verify():
        try:
            address = f"/api/complaints/{second.pk}/verify/"
            results.append(client.post(address, {"priority": "LOW"}).json()["status"])
        finally:
            connection.close()

    first = new()
    thread = threading.Thread(target=verify)
    with transaction.atomic():
        services.perform(admin, first.pk, "verify", priority="LOW")
        fill(roads)
        assert holder(first) == officer
        thread.start()
        wait_until_blocked(thread)
    thread.join()
    assert results == ["VERIFIED"]
    assert holder(second) is None
