from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone
from rest_framework.test import APIClient

from accounts import login_limits
from accounts.models import LoginAttempts, User
from tests.conftest import PASSWORD

ADDRESS = "/api/auth/login/"


@pytest.mark.django_db(transaction=True)
def test_simultaneous_guesses_cannot_pass_the_limit():
    User.objects.create_user("target@example.com", PASSWORD, name="Target")

    def guess(number):
        try:
            data = {"email": "target@example.com", "password": f"wrong-{number}"}
            return APIClient().post(ADDRESS, data, format="json").status_code
        finally:
            connection.close()

    with ThreadPoolExecutor(12) as pool:
        results = list(pool.map(guess, range(12)))
    assert sorted(results) == [400] * 5 + [429] * 7


def test_limit_ends_after_the_window(api, citizen):
    data = {"email": citizen.email, "password": "wrong"}
    for _ in range(5):
        api.post(ADDRESS, data, format="json")
    good = {**data, "password": PASSWORD}
    assert api.post(ADDRESS, good, format="json").status_code == 429
    for row in LoginAttempts.objects.all():
        row.window_started_at -= login_limits.WINDOW + timedelta(seconds=1)
        row.save()
    assert api.post(ADDRESS, good, format="json").status_code == 200


def test_successful_logins_do_not_use_up_the_address_limit(api, citizen):
    for _ in range(login_limits.MAX_PER_ADDRESS + 1):
        response = api.post(ADDRESS, {"email": citizen.email, "password": PASSWORD}, format="json")
        assert response.status_code == 200


def test_a_blocked_address_adds_no_more_rows(api):
    for number in range(login_limits.MAX_PER_ADDRESS + 30):
        data = {"email": f"user{number}@example.com", "password": "wrong"}
        api.post(ADDRESS, data, format="json")
    assert LoginAttempts.objects.count() == login_limits.MAX_PER_ADDRESS + 1


def test_old_rows_are_removed(api, citizen):
    old = timezone.now() - login_limits.WINDOW - timedelta(seconds=1)
    LoginAttempts.objects.bulk_create(
        LoginAttempts(key=str(number), count=1, window_started_at=old) for number in range(20)
    )
    api.post(ADDRESS, {"email": citizen.email, "password": "wrong"}, format="json")
    assert LoginAttempts.objects.count() == 2
