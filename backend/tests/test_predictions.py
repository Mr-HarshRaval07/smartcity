import hashlib
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.utils import timezone

from complaints import services
from complaints.models import Complaint, SubType
from config.append_only import HistoryIsPermanent
from predictions import estimator
from predictions.models import Prediction
from tests.conftest import picture

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def fresh_model():
    estimator.load.cache_clear()
    yield
    estimator.load.cache_clear()


@pytest.fixture
def model(tmp_path, monkeypatch):
    """A small model file. Monday is weekday 0, so 9 am on a Tuesday is position 33."""
    folder = tmp_path / "model"
    folder.mkdir()

    def write(days=2.5, risk=0.3, changed=False, **metadata):
        rows = {"category": "road", "days": [99.0] * 168, "risk": [0.99] * 168}
        rows["days"][33], rows["risk"][33] = days, risk
        content = json.dumps({"pothole": rows})
        details = {
            "version": "test",
            "sha256": hashlib.sha256(content.encode()).hexdigest(),
            "window_days": 60,
            "cutoffs": {"medium": 0.2, "high": 0.5},
            "show_probability": True,
            "importance": {"estimate": {"sub_type": 1}, "risk": {"sub_type": 1}},
            **metadata,
        }
        (folder / "model.json").write_bytes(content.encode() + (b" " if changed else b""))
        (folder / "metadata.json").write_text(json.dumps(details))
        monkeypatch.setattr(estimator, "FOLDER", folder)
        estimator.load.cache_clear()

    return write


# 03:30 UTC on Tuesday 6 January 2026 is 9 am in India.
TUESDAY_9AM = datetime(2026, 1, 6, 3, 30, tzinfo=UTC)


def report(citizen, sub_type, reported_at=None):
    extra = {"reported_at": reported_at} if reported_at else {}
    return services.report(
        citizen,
        [picture()],
        title="Problem",
        description="Details",
        sub_type=sub_type,
        latitude="23.02",
        longitude="72.57",
        **extra,
    )


def detail(api, user, complaint):
    api.force_login(user)
    return api.get(f"/api/complaints/{complaint.pk}/").json()


def test_estimate_uses_india_time_and_is_stored(citizen, pothole, model):
    model(days=2.5, risk=0.3)
    prediction = report(citizen, pothole, TUESDAY_9AM).predictions.get()
    assert (prediction.estimated_days, prediction.risk_probability) == (2.5, 0.3)
    assert prediction.risk_level == "MEDIUM"
    assert prediction.model_version == "test"
    assert prediction.inputs == {
        "category": "road",
        "sub_type": "pothole",
        "weekday": 1,
        "hour": 9,
    }


@pytest.mark.parametrize(
    "risk, cutoffs, level",
    [
        (0.19, {"medium": 0.2, "high": 0.5}, "LOW"),
        (0.2, {"medium": 0.2, "high": 0.5}, "MEDIUM"),
        (0.5, {"medium": 0.2, "high": 0.5}, "HIGH"),
        (0.9, {"medium": 0.2}, "MEDIUM"),
    ],
)
def test_risk_levels(model, risk, cutoffs, level):
    model(risk=risk, cutoffs=cutoffs)
    assert estimator.estimate("pothole", TUESDAY_9AM).risk_level == level


def test_admin_panel(api, citizen, admin, officer, pothole, model):
    model(days=60, risk=0.7)
    complaint = report(citizen, pothole, TUESDAY_9AM)
    panel = detail(api, admin, complaint)["admin"]["prediction"]
    assert panel == {
        "estimated_days": 60,
        "at_limit": True,
        "later_than_deadline": None,
        "risk_level": "HIGH",
        "risk_probability": 0.7,
        "inputs": {"category": "road", "sub_type": "pothole", "weekday": 1, "hour": 9},
        "importance": {"estimate": {"sub_type": 1}, "risk": {"sub_type": 1}},
        "model_version": "test",
    }
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    services.perform(admin, complaint.pk, "assign", officer=officer)
    now = timezone.now()
    Complaint.objects.filter(pk=complaint.pk).update(reported_at=now)
    data = detail(api, admin, complaint)
    assert data["admin"]["prediction"]["later_than_deadline"] is True
    # Four separate values.
    assert data["elapsed_seconds"] is not None
    assert data["remaining_seconds"] is not None


def test_probability_is_hidden_when_poorly_calibrated_or_from_another_version(
    api, citizen, admin, pothole, model
):
    model(show_probability=False)
    complaint = report(citizen, pothole, TUESDAY_9AM)
    assert detail(api, admin, complaint)["admin"]["prediction"]["risk_probability"] is None
    model(version="newer")
    panel = detail(api, admin, complaint)["admin"]["prediction"]
    assert (panel["risk_probability"], panel["importance"]) == (None, None)
    assert panel["model_version"] == "test"


def test_citizens_and_officers_never_get_the_estimate_or_risk(
    api, citizen, admin, officer, pothole, model
):
    model(days=12.3456, risk=0.6543)
    complaint = report(citizen, pothole, TUESDAY_9AM)
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="LOW")
    services.perform(admin, complaint.pk, "assign", officer=officer)
    for user in (citizen, officer):
        assert detail(api, user, complaint)["admin"] is None
        for address in (f"/api/complaints/{complaint.pk}/", "/api/complaints/"):
            text = api.get(address).content.decode()
            assert "12.3456" not in text
            assert "0.6543" not in text
            assert "HIGH" not in text
        assert api.get("/api/complaints/?sort=risk").status_code == 400


def test_admin_sorts_by_risk(api, citizen, admin, pothole, model):
    ids = {}
    for name, risk in (("low", 0.1), ("high", 0.8), ("medium", 0.4)):
        model(risk=risk)
        ids[report(citizen, pothole, TUESDAY_9AM).pk] = name
    other = SubType.objects.exclude(pk=pothole.pk).first()
    ids[report(citizen, other, TUESDAY_9AM).pk] = "none"
    api.force_login(admin)
    rows = api.get("/api/complaints/?sort=risk").json()["results"]
    assert [ids[row["id"]] for row in rows] == ["high", "medium", "low", "none"]
    assert [row["risk_level"] for row in rows] == ["HIGH", "MEDIUM", "LOW", None]
    assert api.get("/api/complaints/?sort=nonsense").status_code == 400


def test_categories_without_data_have_no_estimate(api, citizen, admin):
    for code in ("damaged-property", "other"):
        complaint = report(citizen, SubType.objects.get(code=code))
        assert detail(api, admin, complaint)["admin"]["prediction"] is None


@pytest.mark.parametrize("problem", ["missing", "altered", "broken"])
def test_reporting_works_without_a_usable_model(
    api, citizen, admin, pothole, model, tmp_path, monkeypatch, problem
):
    model(changed=problem == "altered")
    if problem == "missing":
        monkeypatch.setattr(estimator, "FOLDER", tmp_path / "nothing")
    if problem == "broken":
        (estimator.FOLDER / "metadata.json").write_text("{")
    complaint = report(citizen, pothole, TUESDAY_9AM)
    assert complaint.pk
    assert detail(api, admin, complaint)["admin"]["prediction"] is None


def test_reporting_works_when_prediction_fails(citizen, pothole, monkeypatch):
    def fail(*args):
        raise RuntimeError("unexpected")

    monkeypatch.setattr(estimator, "estimate", fail)
    assert report(citizen, pothole).history.count() == 1
    assert not Prediction.objects.exists()


@pytest.mark.parametrize("days, risk", [(0, 0.0), (60, 1.0)])
def test_prediction_never_changes_priority_or_deadline(
    citizen, admin, officer, pothole, model, days, risk
):
    from predictions.services import store_prediction

    model(days=days, risk=risk)
    complaint = report(citizen, pothole, TUESDAY_9AM)
    fields = Complaint.objects.filter(pk=complaint.pk).values()
    assert (fields.get()["priority"], fields.get()["deadline_at"]) == ("", None)
    services.perform(admin, complaint.pk, "start-review")
    services.perform(admin, complaint.pk, "verify", priority="MEDIUM")
    complaint = services.perform(admin, complaint.pk, "assign", officer=officer)
    before = fields.get()
    store_prediction(complaint)
    assert fields.get() == before


def test_predictions_cannot_be_changed(citizen, pothole, model):
    model()
    prediction = report(citizen, pothole, TUESDAY_9AM).predictions.get()
    for attempt in (prediction.save, prediction.delete, Prediction.objects.all().delete):
        with pytest.raises(HistoryIsPermanent):
            attempt()


def test_real_model_file_matches_the_apps_categories(db):
    """The training code, the model file and the database must use the same codes."""
    spec = importlib.util.spec_from_file_location("rules", ROOT / "ml" / "rules.py")
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    matched = SubType.objects.exclude(nyc_descriptor="").select_related("category")
    in_app = {s.nyc_descriptor: (s.category.code, s.code) for s in matched}
    assert in_app == rules.SUB_TYPES

    table, metadata = estimator.load()
    assert {(row["category"], code) for code, row in table.items()} == set(in_app.values())
    for row in table.values():
        assert len(row["days"]) == len(row["risk"]) == 7 * 24
        assert all(0 <= value <= metadata["window_days"] for value in row["days"])
        assert all(0 <= value <= 1 for value in row["risk"])
