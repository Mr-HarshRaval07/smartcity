"""Each dashboard number is compared with a direct database query."""

import pytest
from django.core.management import CommandError, call_command
from django.db import connection

from accounts.models import Role, User
from complaints import services
from complaints.models import Complaint, ComplaintPhoto, StatusHistory
from tests.conftest import PASSWORD, picture

CLOSED = "('RESOLVED', 'REJECTED')"


def ask(sql):
    with connection.cursor() as cursor:
        cursor.execute(sql)
        return cursor.fetchall()


@pytest.fixture
def demo(db, monkeypatch):
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    call_command("seed_demo", verbosity=0)


@pytest.fixture
def demo_admin(demo):
    return User.objects.get(email="demo.admin@example.com")


def dashboard(api, user):
    api.force_login(user)
    return api.get("/api/admin/dashboard/").json()


def test_every_number_matches_a_direct_query(api, admin, demo, complaint):
    data = dashboard(api, admin)
    table = "complaints_complaint"
    assert data["open"] == ask(f"SELECT count(*) FROM {table} WHERE status NOT IN {CLOSED}")[0][0]
    assert (
        data["overdue"]
        == ask(
            f"SELECT count(*) FROM {table} WHERE status NOT IN {CLOSED} AND deadline_at < now()"
        )[0][0]
        > 0
    )
    assert data["resolved"] == ask(f"SELECT count(*) FROM {table} WHERE status = 'RESOLVED'")[0][0]
    seconds = sorted(
        float(row[0])
        for row in ask(
            f"SELECT extract(epoch FROM resolved_at - reported_at) FROM {table} "
            "WHERE status = 'RESOLVED'"
        )
    )
    assert len(seconds) == 5
    assert data["median_resolution_seconds"] == int(seconds[2])
    by_category = dict(
        ask(
            "SELECT g.name, count(c.id) FROM complaints_category g "
            "JOIN complaints_subtype s ON s.category_id = g.id "
            f"LEFT JOIN {table} c ON c.sub_type_id = s.id AND c.status NOT IN {CLOSED} "
            "GROUP BY g.name"
        )
    )
    assert {row["name"]: row["open"] for row in data["open_by_category"]} == by_category
    by_risk = dict(
        ask(
            f"SELECT p.risk_level, count(*) FROM {table} c "
            "LEFT JOIN predictions_prediction p ON p.complaint_id = c.id "
            f"WHERE c.status NOT IN {CLOSED} GROUP BY p.risk_level"
        )
    )
    assert {row["level"]: row["open"] for row in data["open_by_risk"] if row["open"]} == by_risk
    assert sum(row["open"] for row in data["open_by_category"]) == data["open"]
    assert sum(row["open"] for row in data["open_by_risk"]) == data["open"]
    assert data["demo"] == 26


def test_an_empty_dashboard(api, admin):
    data = dashboard(api, admin)
    assert (data["open"], data["overdue"], data["demo"]) == (0, 0, 0)
    assert data["median_resolution_seconds"] is None


def test_demo_complaints_are_labelled_and_look_real(api, admin, demo, complaint):
    api.force_login(admin)
    rows = api.get("/api/complaints/").json()["results"]
    assert {row["is_demo"] for row in rows if row["id"] != complaint.pk} == {True}
    assert not next(row for row in rows if row["id"] == complaint.pk)["is_demo"]
    for item in Complaint.objects.filter(is_demo=True):
        times = list(item.history.values_list("created_at", flat=True))
        assert times[0] == item.reported_at
        assert times == sorted(times)


def test_demo_admin_sees_no_real_people(api, demo_admin, officer, complaint):
    data = dashboard(api, demo_admin)
    assert data["demo"] == Complaint.objects.filter(is_demo=True).count()
    assert data["open"] == 20
    assert api.get(f"/api/complaints/{complaint.pk}/").status_code == 404
    assert api.get(f"/api/photos/{complaint.photos.get().pk}/").status_code == 404
    assert api.post(f"/api/complaints/{complaint.pk}/start-review/").status_code == 404
    assert b"officer@example.com" not in api.get("/api/admin/officers/").content


def test_demo_admin_cannot_damage_the_demo(api, demo_admin, mailoutbox):
    api.force_login(demo_admin)
    worker = User.objects.filter(is_demo=True, role=Role.OFFICER).first()
    address = f"/api/admin/officers/{worker.pk}/"
    assert api.patch(address, {"is_active": False}).status_code == 403
    assert api.post("/api/admin/officers/", {}).status_code == 403
    assert api.post("/api/admin/departments/", {"name": "Mine"}).status_code == 403
    address = f"/api/admin/departments/{worker.department_id}/"
    assert api.patch(address, {"name": "Mine"}).status_code == 403
    api.logout()
    assert api.post("/api/auth/password-reset/", {"email": worker.email}).status_code == 200
    assert mailoutbox == []


def test_demo_and_real_work_are_not_mixed(api, demo, admin, officer, complaint):
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    helper = User.objects.get(is_demo=True, department=officer.department)
    api.force_login(admin)
    address = f"/api/complaints/{complaint.pk}/assign/"
    assert api.post(address, {"officer": helper.pk}).status_code == 400


def test_demo_shows_the_queue_and_the_work_of_each_officer(api, demo_admin):
    data = dashboard(api, demo_admin)
    assert [(row["title"], row["place"], row["is_late"]) for row in data["queue"]] == [
        ("Small pothole in a side lane", 1, True),
        ("Uneven lane behind the library", 2, False),
    ]
    work = {row["name"]: row["active"] for row in data["workload"]}
    assert work["Demo Officer, Roads"] == data["work_limit"] == 3
    assert work["Demo Officer, Electrical"] == work["Second Demo Officer, Electrical"] == 1


def test_demo_visitors_uploads_are_replaced(demo, pothole):
    visitor = User.objects.get(email="demo.citizen@example.com")
    item = services.report(
        visitor,
        [picture(size=(60, 40))],
        title="Mine",
        description="Mine",
        sub_type=pothole,
        latitude="23",
        longitude="72",
    )
    assert item.is_demo
    sizes = set(ComplaintPhoto.objects.filter(complaint__is_demo=True).values_list("size"))
    assert len(sizes) == 1


def test_running_the_demo_again_replaces_only_demo_complaints(demo, complaint, photo_folder):
    before = set(Complaint.objects.filter(is_demo=True).values_list("pk", flat=True))
    call_command("seed_demo", verbosity=0)
    after = set(Complaint.objects.filter(is_demo=True).values_list("pk", flat=True))
    assert len(after) == len(before) == 26
    assert not before & after
    assert complaint.history.count() == 1
    assert StatusHistory.objects.filter(complaint=complaint).exists()
    files = {path.name for path in photo_folder.rglob("*.jpg")}
    assert len(files) == ComplaintPhoto.objects.count()


def test_demo_needs_a_password_and_never_takes_over_a_real_account(db, monkeypatch):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo")
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    User.objects.create_user("demo.admin@example.com", PASSWORD, name="Real")
    with pytest.raises(CommandError, match="real account"):
        call_command("seed_demo")
    assert User.objects.count() == 1
