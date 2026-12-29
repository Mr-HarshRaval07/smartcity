import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from accounts.models import Department, Role, User

PASSWORD = "correct-horse-battery"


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
    return Department.objects.create(name="Roads")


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
