import pytest
from django.contrib.auth import authenticate, get_user_model
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction

User = get_user_model()
pytestmark = pytest.mark.django_db


def test_project_uses_the_custom_user_model():
    assert User._meta.label == "accounts.User"
    assert User.USERNAME_FIELD == "email"
    columns = {
        column.name
        for column in connection.introspection.get_table_description(
            connection.cursor(), "accounts_user"
        )
    }
    assert {"email", "name"} <= columns
    assert "username" not in columns


def test_password_is_hashed_and_login_ignores_email_case():
    user = User.objects.create_user("Asha@Example.com", "a-long-test-pass", name="Asha")
    assert user.email == "asha@example.com"
    assert "a-long-test-pass" not in user.password
    assert authenticate(username="ASHA@example.com", password="a-long-test-pass") == user
    assert authenticate(username="asha@example.com", password="wrong") is None


def test_new_user_has_no_admin_rights():
    user = User.objects.create_user("a@example.com", "a-long-test-pass", name="A")
    assert not user.is_staff
    assert not user.is_superuser


def test_same_email_in_different_case_is_refused():
    User.objects.create_user("a@example.com", "a-long-test-pass", name="A")
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("A@EXAMPLE.COM", "a-long-test-pass", name="B")


def test_database_refuses_uppercase_email_when_save_is_bypassed():
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.bulk_create([User(email="A@example.com", name="A")])


def test_email_is_required():
    with pytest.raises(ValueError):
        User.objects.create_user("", "a-long-test-pass", name="A")


def test_createsuperuser_command_works(monkeypatch):
    monkeypatch.setenv("DJANGO_SUPERUSER_PASSWORD", "a-long-test-pass")
    call_command("createsuperuser", email="admin@example.com", name="Admin", interactive=False)
    assert User.objects.get(email="admin@example.com").is_superuser


def test_no_migrations_are_missing():
    call_command("makemigrations", check=True, dry_run=True)
