import io

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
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
