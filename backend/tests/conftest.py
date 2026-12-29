import io
import re
import time

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import connection
from PIL import Image
from rest_framework.test import APIClient

from accounts.models import Department, Role, User
from complaints import services
from complaints.models import Category, SubType

PASSWORD = "correct-horse-battery"


def picture(name="photo.jpg", kind="JPEG", size=(60, 40), mode="RGB", **options):
    data = io.BytesIO()
    Image.new(mode, size, "red").save(data, kind, **options)
    return SimpleUploadedFile(name, data.getvalue(), content_type="image/jpeg")


def reset_link(message):
    """The uid and token from an email, and the address that a server would see."""
    address, uid, token = re.search(r"(\S+)#([^/\s]+)/(\S+)", message.body).groups()
    return address, uid, token


def wait_until_blocked(thread):
    """Wait until PostgreSQL says that another connection is waiting for a lock held by ours."""
    query = (
        "SELECT count(*) FROM pg_locks "
        "WHERE NOT granted AND pg_backend_pid() = ANY(pg_blocking_pids(pid))"
    )
    end = time.monotonic() + 20
    while time.monotonic() < end:
        assert thread.is_alive(), "It finished without waiting for the lock."
        with connection.cursor() as cursor:
            cursor.execute(query)
            if cursor.fetchone()[0]:
                return
        time.sleep(0.05)
    pytest.fail("Nothing waited for the lock.")


@pytest.fixture(autouse=True)
def send_mail_at_once(request, monkeypatch):
    """Reset emails go out in the background. Most tests need them before the next line."""

    class Now:
        def __init__(self, target, args):
            self.start = lambda: target(*args)

    if "background_mail" not in request.keywords:
        monkeypatch.setattr("accounts.emails.Thread", Now)


@pytest.fixture(autouse=True)
def fast_passwords(settings):
    settings.PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]


@pytest.fixture
def clean_cache(db):
    cache.clear()


@pytest.fixture
def api(clean_cache):
    return APIClient()


@pytest.fixture
def roads(db):
    return Department.objects.get_or_create(name="Roads")[0]


@pytest.fixture
def citizen(db):
    return User.objects.create_user("citizen@example.com", PASSWORD, name="Citizen")


@pytest.fixture
def officer(roads):
    return User.objects.create_user(
        "officer@example.com", PASSWORD, name="Officer", role=Role.OFFICER, department=roads
    )


@pytest.fixture
def admin(db):
    return User.objects.create_user("admin@example.com", PASSWORD, name="Admin", role=Role.ADMIN)


@pytest.fixture(autouse=True)
def photo_folder(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"
    return settings.MEDIA_ROOT


@pytest.fixture
def pothole(roads):
    # Tests that use several connections empty the tables, so the category may need remaking.
    category, _ = Category.objects.get_or_create(
        code="road", defaults={"name": "Pothole / road", "department": roads}
    )
    return SubType.objects.get_or_create(
        code="pothole", defaults={"name": "Pothole", "category": category}
    )[0]


@pytest.fixture
def complaint(citizen, pothole):
    return services.report(
        citizen,
        [picture()],
        title="Deep pothole",
        description="Near the school gate",
        sub_type=pothole,
        latitude="23.022500",
        longitude="72.571400",
    )
