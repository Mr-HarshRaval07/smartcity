import io

import pytest
from django.contrib.auth import get_user_model
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from PIL import Image, ImageOps

from complaints import photos
from complaints.models import (
    Category,
    Complaint,
    ComplaintPhoto,
    StatusHistory,
)
from config.append_only import HistoryIsPermanent
from tests.conftest import picture


@pytest.fixture
def as_citizen(api, citizen):
    api.force_login(citizen)
    return api


@pytest.fixture
def stranger(db):
    return get_user_model().objects.create_user("stranger@example.com", "x", name="Stranger")


@pytest.fixture
def form(pothole):
    return {
        "title": "Deep pothole",
        "description": "Near the school gate",
        "sub_type": pothole.pk,
        "latitude": "23.0225",
        "longitude": "72.5714",
    }


def files_in(folder):
    return [path for path in folder.rglob("*") if path.is_file()] if folder.exists() else []


def test_citizen_reports_and_views_a_complaint(as_citizen, citizen, form):
    response = as_citizen.post("/api/complaints/", {**form, "photos": [picture(), picture()]})
    assert response.status_code == 201
    complaint = Complaint.objects.get()
    assert complaint.citizen == citizen
    assert response.json() == {"id": complaint.pk, "number": complaint.number}
    assert complaint.number.endswith(f"-{complaint.pk:06d}")

    listed = as_citizen.get("/api/complaints/").json()
    assert [row["number"] for row in listed["results"]] == [complaint.number]
    shown = as_citizen.get(f"/api/complaints/{complaint.pk}/").json()
    assert shown["category"] == "Pothole / road"
    assert shown["latitude"] == 23.0225
    assert [event["new_status"] for event in shown["history"]] == ["SUBMITTED"]
    assert len(shown["photos"]) == 2
    photo = as_citizen.get(f"/api/photos/{shown['photos'][0]['id']}/")
    assert photo.status_code == 200
    assert photo["Content-Type"] == "image/jpeg"
    assert "no-store" in photo["Cache-Control"]
    assert ComplaintPhoto.objects.first().file_key.split("/")[1] not in str(photo.headers)
    assert Image.open(io.BytesIO(b"".join(photo.streaming_content))).size == (60, 40)


def test_other_citizens_get_404(api, complaint, stranger):
    api.force_login(stranger)
    assert api.get("/api/complaints/").json()["results"] == []
    assert api.get(f"/api/complaints/{complaint.pk}/").status_code == 404
    assert api.get(f"/api/photos/{complaint.photos.get().pk}/").status_code == 404


def test_unassigned_officer_sees_nothing_and_admin_sees_everything(api, complaint, officer, admin):
    api.force_login(officer)
    assert api.get("/api/complaints/").json()["count"] == 0
    assert api.get(f"/api/complaints/{complaint.pk}/").status_code == 404
    assert api.get(f"/api/photos/{complaint.photos.get().pk}/").status_code == 404
    api.force_login(admin)
    assert api.get("/api/complaints/").json()["count"] == 1
    assert api.get(f"/api/complaints/{complaint.pk}/").status_code == 200


def test_citizen_cannot_set_protected_fields(as_citizen, form, stranger):
    extra = {
        "status": "RESOLVED",
        "priority": "CRITICAL",
        "citizen": stranger.pk,
        "number": "MINE",
        "reported_at": "2020-01-01T00:00:00Z",
    }
    assert as_citizen.post("/api/complaints/", {**form, **extra}).status_code == 201
    complaint = Complaint.objects.get()
    assert (complaint.status, complaint.priority) == ("SUBMITTED", "")
    assert complaint.citizen != stranger
    assert complaint.number != "MINE"
    assert complaint.reported_at.year > 2020


@pytest.mark.parametrize(
    "change",
    [
        {"title": ""},
        {"description": ""},
        {"sub_type": 999999},
        {"latitude": "90.1"},
        {"longitude": "-180.1"},
        {"latitude": "NaN"},
        {"latitude": ""},
    ],
)
def test_invalid_reports_are_refused(as_citizen, form, change):
    assert as_citizen.post("/api/complaints/", {**form, **change}).status_code == 400
    assert not Complaint.objects.exists()


def test_phone_coordinates_are_accepted(as_citizen, form):
    """Browsers give more decimals than are stored; the web form rounds them first."""
    response = as_citizen.post("/api/complaints/", {**form, "latitude": "23.02250012345"})
    assert response.status_code == 400
    assert as_citizen.post("/api/complaints/", {**form, "latitude": "23.022500"}).status_code == 201


def renamed_text():
    return SimpleUploadedFile("photo.jpg", b"not a picture", content_type="image/jpeg")


def damaged():
    data = picture(size=(300, 300)).read()
    return SimpleUploadedFile("photo.jpg", data[: len(data) // 2], content_type="image/jpeg")


def too_heavy():
    data = picture().read()
    return SimpleUploadedFile("photo.jpg", data + b"0" * photos.MAX_BYTES)


@pytest.mark.parametrize(
    "bad",
    [
        renamed_text,
        damaged,
        too_heavy,
        lambda: picture("photo.png", "PNG", size=(5001, 5000), mode="1"),
        lambda: picture("photo.jpg", "GIF"),
        lambda: picture("photo.jpg", "BMP"),
    ],
    ids=["renamed text", "damaged", "too heavy", "too many pixels", "gif", "bmp"],
)
def test_bad_photos_are_refused(as_citizen, form, photo_folder, bad):
    response = as_citizen.post("/api/complaints/", {**form, "photos": [picture(), bad()]})
    assert response.status_code == 400
    assert "photos" in response.json()
    assert not Complaint.objects.exists()
    assert files_in(photo_folder) == []


def test_at_most_three_photos(as_citizen, form):
    response = as_citizen.post("/api/complaints/", {**form, "photos": [picture()] * 4})
    assert response.status_code == 400


def test_huge_requests_are_refused_before_reading(as_citizen):
    response = as_citizen.post("/api/complaints/", CONTENT_LENGTH=str(17 * 1024 * 1024))
    assert response.status_code == 413


def test_saved_photos_have_no_location_or_hidden_content():
    exif = Image.Exif()
    exif[0x010F] = "SecretCamera"
    exif.get_ifd(0x8825).update({1: "N", 2: (23.0, 1.0, 21.0), 3: "E", 4: (72.0, 34.0, 17.0)})
    original = picture(exif=exif, comment=b"SecretComment")
    assert Image.open(original).getexif().get_ifd(0x8825)
    original.seek(0)

    cleaned = photos.clean(original)
    result = Image.open(io.BytesIO(cleaned))
    assert not result.getexif()
    assert not {"exif", "comment", "icc_profile", "xmp"} & set(result.info)
    assert b"Secret" not in cleaned


def test_photo_is_turned_the_right_way_up_and_png_is_accepted():
    exif = Image.Exif()
    exif[0x0112] = 6
    assert Image.open(io.BytesIO(photos.clean(picture(exif=exif)))).size == (40, 60)
    see_through = photos.clean(picture("a.png", "PNG", mode="RGBA"))
    assert Image.open(io.BytesIO(see_through)).format == "JPEG"


@pytest.mark.parametrize(
    ("kind", "mode"), [("JPEG", "RGB"), ("JPEG", "CMYK"), ("PNG", "RGBA"), ("PNG", "P")]
)
def test_large_photos_are_shrunk_before_they_are_copied(monkeypatch, kind, mode):
    """Turning a full-size photo made extra copies, which could use up a small host's memory."""
    turned = []
    turn = ImageOps.exif_transpose

    def watch(image):
        turned.append(image.size)
        return turn(image)

    monkeypatch.setattr(photos.ImageOps, "exif_transpose", watch)
    exif = Image.Exif()
    exif[0x0112] = 6
    large = picture("large", kind, size=(4800, 3200), mode=mode, exif=exif)
    result = Image.open(io.BytesIO(photos.clean(large)))
    assert max(turned[0]) == photos.MAX_SIDE
    assert max(result.size) == photos.MAX_SIDE
    assert result.height > result.width


def test_failed_database_save_leaves_no_files(as_citizen, form, photo_folder, monkeypatch):
    def fail(*args, **kwargs):
        assert files_in(photo_folder)
        raise RuntimeError("database failed")

    monkeypatch.setattr(StatusHistory.objects, "create", fail)
    with pytest.raises(RuntimeError):
        as_citizen.post("/api/complaints/", {**form, "photos": [picture(), picture()]})
    assert files_in(photo_folder) == []
    assert not Complaint.objects.exists()
    assert not ComplaintPhoto.objects.exists()


def test_failed_file_save_removes_earlier_files(as_citizen, form, photo_folder, monkeypatch):
    save, calls = default_storage.save, []

    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise OSError("disk full")
        return save(*args, **kwargs)

    monkeypatch.setattr(default_storage, "save", fail_second)
    with pytest.raises(OSError):
        as_citizen.post("/api/complaints/", {**form, "photos": [picture(), picture()]})
    assert files_in(photo_folder) == []
    assert not Complaint.objects.exists()


def test_history_can_only_be_added_to(complaint):
    event = complaint.history.get()
    event.note = "changed"
    rows = StatusHistory.objects.all()
    for attempt in (
        event.save,
        event.delete,
        rows.delete,
        complaint.history.all().delete,
        lambda: rows.update(note="changed"),
        lambda: rows.bulk_update([event], ["note"]),
        lambda: rows.bulk_create([event], update_conflicts=True),
        lambda: rows.update_or_create(pk=event.pk, defaults={"note": "changed"}),
    ):
        with pytest.raises(HistoryIsPermanent):
            attempt()
    assert StatusHistory.objects.get().note == ""


@pytest.mark.parametrize(
    "change", [{"status": "VERIFIED"}, {"status": "RESOLVED"}, {"priority": "LOW"}]
)
def test_database_refuses_impossible_complaints(complaint, change):
    with pytest.raises(IntegrityError), transaction.atomic():
        Complaint.objects.filter(pk=complaint.pk).update(**change)


def test_categories_match_the_specification(as_citizen):
    rows = as_citizen.get("/api/categories/").json()
    assert len(rows) == 9
    assert all(row["sub_types"] for row in rows)
    without_estimate = Category.objects.filter(sub_types__nyc_descriptor="")
    assert {c.code for c in without_estimate} == {"public-property", "other"}
