from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from threading import Barrier, Event, Thread

import pytest
from django.contrib.auth.tokens import PasswordResetTokenGenerator
from django.db import IntegrityError, connection, transaction
from rest_framework.test import APIClient

from accounts.models import User
from tests.conftest import PASSWORD, reset_link, wait_until_blocked


def log_in(client, email="citizen@example.com", password=PASSWORD):
    return client.post("/api/auth/login/", {"email": email, "password": password}, format="json")


def current_user(client):
    return client.get("/api/auth/me/").json()["user"]


def test_signup_always_creates_a_citizen(api, roads):
    response = api.post(
        "/api/auth/register/",
        {
            "email": "New@Example.com",
            "name": "New",
            "password": PASSWORD,
            "role": "ADMIN",
            "is_staff": True,
            "is_superuser": True,
            "department": roads.pk,
        },
        format="json",
    )
    assert response.status_code == 201
    user = User.objects.get(email="new@example.com")
    assert (user.role, user.is_staff, user.is_superuser, user.department) == (
        "CITIZEN",
        False,
        False,
        None,
    )
    assert current_user(api)["role"] == "CITIZEN"


@pytest.mark.parametrize(
    "change, field",
    [({"email": "CITIZEN@example.com"}, "email"), ({"password": "12345678"}, "password")],
)
def test_signup_refuses_taken_email_and_weak_password(api, citizen, change, field):
    data = {"email": "new@example.com", "name": "New", "password": PASSWORD, **change}
    response = api.post("/api/auth/register/", data, format="json")
    assert response.status_code == 400
    assert field in response.json()


def test_login_and_logout(api, citizen):
    assert current_user(api) is None
    assert log_in(api).status_code == 200
    assert current_user(api)["email"] == "citizen@example.com"
    assert api.post("/api/auth/logout/").status_code == 204
    assert current_user(api) is None


def test_login_failure_does_not_reveal_whether_the_account_exists(api, citizen):
    wrong = log_in(api, password="wrong")
    unknown = log_in(api, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()


def test_repeated_failed_logins_are_limited(api, citizen):
    for _ in range(5):
        assert log_in(api, password="wrong").status_code == 400
    # Even the right password is refused while blocked, and a forged address does not help.
    assert log_in(api).status_code == 429
    forged = api.post(
        "/api/auth/login/",
        {"email": citizen.email, "password": PASSWORD},
        format="json",
        HTTP_X_FORWARDED_FOR="9.9.9.9",
    )
    assert forged.status_code == 429


def test_one_address_cannot_try_many_accounts(api, citizen):
    for number in range(30):
        log_in(api, email=f"user{number}@example.com")
    assert log_in(api).status_code == 429


def test_deactivated_user_loses_access_at_once(api, citizen):
    log_in(api)
    User.objects.filter(pk=citizen.pk).update(is_active=False)
    assert current_user(api) is None
    assert log_in(api).status_code == 400


@pytest.mark.parametrize("path", ["login", "register", "password-reset", "password-reset/confirm"])
def test_public_forms_need_a_csrf_token(clean_cache, path):
    client = APIClient(enforce_csrf_checks=True)
    assert client.post(f"/api/auth/{path}/", {}, format="json").status_code == 403
    client.get("/api/auth/me/")
    token = client.cookies["csrftoken"].value
    response = client.post(f"/api/auth/{path}/", {}, format="json", HTTP_X_CSRFTOKEN=token)
    assert response.status_code == 400


def test_password_reset_works_once_and_ends_old_sessions(api, citizen, mailoutbox):
    other_browser = APIClient()
    log_in(other_browser)
    api.post("/api/auth/password-reset/", {"email": "Citizen@example.com"}, format="json")
    _, uid, token = reset_link(mailoutbox[0])
    data = {"uid": uid, "token": token, "password": "another-long-password"}
    assert api.post("/api/auth/password-reset/confirm/", data, format="json").status_code == 200
    assert current_user(other_browser) is None
    assert log_in(api, password="another-long-password").status_code == 200
    assert api.post("/api/auth/password-reset/confirm/", data, format="json").status_code == 400


def test_password_reset_answers_the_same_for_unknown_email(api, citizen, mailoutbox):
    known = api.post("/api/auth/password-reset/", {"email": citizen.email}, format="json")
    unknown = api.post("/api/auth/password-reset/", {"email": "no@example.com"}, format="json")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert len(mailoutbox) == 1


def ask_for_reset(client, email="citizen@example.com", **extra):
    return client.post("/api/auth/password-reset/", {"email": email}, format="json", **extra)


def test_reset_link_expires_after_a_day(api, citizen, mailoutbox, monkeypatch):
    ask_for_reset(api)
    _, uid, token = reset_link(mailoutbox[0])
    data = {"uid": uid, "token": token, "password": "another-long-password"}
    later = datetime.now() + timedelta(hours=25)
    monkeypatch.setattr(PasswordResetTokenGenerator, "_now", lambda self: later)
    assert api.post("/api/auth/password-reset/confirm/", data, format="json").status_code == 400
    citizen.refresh_from_db()
    assert citizen.check_password(PASSWORD)


def test_reset_token_is_not_in_the_server_address_or_the_log(api, citizen, mailoutbox, caplog):
    caplog.set_level("DEBUG")
    ask_for_reset(api)
    address, uid, token = reset_link(mailoutbox[0])
    assert address == "http://localhost:5173/reset-password"
    for password in ("short", "another-long-password", "another-long-password"):
        data = {"uid": uid, "token": token, "password": password}
        response = api.post("/api/auth/password-reset/confirm/", data, format="json")
        assert token not in response.content.decode()
    assert token not in caplog.text


def test_mail_failure_looks_the_same_and_logs_no_link(api, citizen, monkeypatch, caplog):
    def fail(subject, message, *args):
        raise OSError(message)

    monkeypatch.setattr("accounts.emails.send_mail", fail)
    known, unknown = ask_for_reset(api), ask_for_reset(api, "no@example.com")
    assert (known.status_code, known.json()) == (unknown.status_code, unknown.json())
    assert known.status_code == 200
    assert "An email could not be sent" in caplog.text
    assert "reset-password" not in caplog.text


@pytest.mark.background_mail
def test_a_slow_mail_server_does_not_reveal_an_account(api, citizen, monkeypatch):
    """The reply must arrive while the email is still being sent."""
    answered, sent = Event(), Event()

    def slow(*args):
        if answered.wait(timeout=20):
            sent.set()

    monkeypatch.setattr("accounts.emails.send_mail", slow)
    assert ask_for_reset(api).status_code == 200
    answered.set()
    assert sent.wait(timeout=20)


@pytest.mark.django_db(transaction=True)
def test_one_link_cannot_be_used_twice_at_once(citizen, mailoutbox):
    """The second request arrives before the first one is saved."""
    ask_for_reset(APIClient())
    _, uid, token = reset_link(mailoutbox[0])
    results = []

    def use(password, visitor):
        # Different visitors, or the second would only be waiting for the shared request count.
        data = {"uid": uid, "token": token, "password": password}
        client = APIClient(REMOTE_ADDR=visitor)
        address = "/api/auth/password-reset/confirm/"
        return client.post(address, data, format="json").status_code

    def use_second():
        try:
            results.append(use("second-long-password", "10.0.0.2"))
        finally:
            connection.close()

    second = Thread(target=use_second)
    with transaction.atomic():
        assert use("first-long-password", "10.0.0.1") == 200
        second.start()
        wait_until_blocked(second)
    second.join()
    assert results == [400]
    citizen.refresh_from_db()
    assert citizen.check_password("first-long-password")


@pytest.mark.django_db(transaction=True)
def test_simultaneous_signups_with_one_email(clean_cache):
    ready = Barrier(4)

    def sign_up(_):
        try:
            data = {"email": "same@example.com", "name": "Same", "password": PASSWORD}
            ready.wait()
            return APIClient().post("/api/auth/register/", data, format="json").status_code
        finally:
            connection.close()

    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(sign_up, range(4))) == [201, 400, 400, 400]


def test_bad_reset_link_is_refused(api):
    data = {"uid": "%%%", "token": "x", "password": PASSWORD}
    assert api.post("/api/auth/password-reset/confirm/", data, format="json").status_code == 400


def test_database_requires_departments_for_officers_only(citizen, officer, roads):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=officer.pk).update(department=None)
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.filter(pk=citizen.pk).update(department=roads)
