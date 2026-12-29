"""Limits on public forms. They count by address, whoever is signed in and in any session."""

import pytest
from django.conf import settings as project
from django.db import connection
from rest_framework.test import APIClient

from accounts.models import User
from tests.conftest import PASSWORD, picture

LIMIT = 10


def sign_up(number, client=None, **extra):
    data = {"email": f"new{number}@example.com", "name": "New", "password": PASSWORD}
    client = client or APIClient()
    return client.post("/api/auth/register/", data, format="json", **extra).status_code


def test_signups_from_one_address_are_limited(clean_cache):
    """Each one uses a fresh browser, so only the address links them."""
    assert [sign_up(n) for n in range(LIMIT + 2)] == [201] * LIMIT + [429] * 2
    assert User.objects.count() == LIMIT
    assert sign_up(99, REMOTE_ADDR="10.0.0.9") == 201


def test_a_signed_in_person_cannot_sign_up_again(api):
    """One browser used to get a new allowance with every account that it made."""
    assert sign_up(0, api) == 201
    assert {sign_up(n, api) for n in range(1, 30)} == {403}
    assert User.objects.count() == 1


def test_logging_out_between_signups_does_not_help(api):
    results = []
    for number in range(LIMIT + 1):
        results.append(sign_up(number, api))
        api.post("/api/auth/logout/")
    assert results == [201] * LIMIT + [429]


def test_a_forged_address_does_not_help(clean_cache):
    results = [sign_up(n, HTTP_X_FORWARDED_FOR=f"9.9.9.{n}") for n in range(LIMIT + 1)]
    assert results == [201] * LIMIT + [429]


def test_behind_one_trusted_proxy(clean_cache, settings):
    """The proxy adds the real address last. Anything before it came from the visitor."""
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    results = [sign_up(n, HTTP_X_FORWARDED_FOR=f"9.9.9.{n}, 1.2.3.4") for n in range(LIMIT + 1)]
    assert results == [201] * LIMIT + [429]
    assert sign_up(99, HTTP_X_FORWARDED_FOR="1.2.3.4, 5.6.7.8") == 201


def test_one_ipv6_network_counts_as_one_address(clean_cache):
    results = [sign_up(n, REMOTE_ADDR=f"2001:db8:1:2::{n:x}") for n in range(LIMIT + 1)]
    assert results == [201] * LIMIT + [429]
    assert sign_up(99, REMOTE_ADDR="2001:db8:1:3::1") == 201


@pytest.mark.parametrize("path", ["password-reset", "password-reset/confirm"])
def test_password_reset_is_limited_by_address(clean_cache, citizen, officer, path):
    results = []
    for number in range(LIMIT + 1):
        client = APIClient()
        client.force_login([citizen, officer][number % 2])
        results.append(client.post(f"/api/auth/{path}/", {}, format="json").status_code)
    assert results == [400] * LIMIT + [429]


def test_reports_are_limited_for_each_citizen(api, citizen, pothole):
    api.force_login(citizen)

    def report():
        fields = {"title": "Hole", "description": "Deep", "sub_type": pothole.pk}
        place = {"latitude": "23.02", "longitude": "72.57"}
        data = {**fields, **place, "photos": [picture()]}
        return api.post("/api/complaints/", data).status_code

    assert [report() for _ in range(31)] == [201] * 30 + [429]
    other = User.objects.create_user("other@example.com", PASSWORD, name="Other")
    api.force_login(other)
    assert report() == 201


def test_counts_are_kept_where_every_worker_sees_them(clean_cache):
    """Counts in one process's memory would be lost on restart and differ between workers."""
    assert project.CACHES["default"]["BACKEND"] == "django.core.cache.backends.db.DatabaseCache"
    sign_up(1)
    with connection.cursor() as cursor:
        cursor.execute("SELECT count(*) FROM django_cache WHERE cache_key LIKE '%throttle_reg%'")
        assert cursor.fetchone()[0] == 1


def test_many_visitors_do_not_push_out_a_count(clean_cache):
    for number in range(LIMIT):
        sign_up(number)
    for number in range(400):
        address = f"10.1.{number // 200}.{number % 200}"
        APIClient().post("/api/auth/register/", {}, format="json", REMOTE_ADDR=address)
    assert sign_up(99) == 429
