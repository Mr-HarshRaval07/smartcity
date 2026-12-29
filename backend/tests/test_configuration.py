import os
import subprocess
import sys
from pathlib import Path

import pytest
from django.conf import settings

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent


def run_check(*options, **changes):
    return subprocess.run(
        [sys.executable, "manage.py", "check", *options],
        cwd=BACKEND,
        env={**os.environ, **changes},
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("name", ["SECRET_KEY", "DB_NAME", "DB_USER", "DB_PASSWORD"])
def test_app_refuses_to_start_without_required_setting(name):
    # A blank variable also stops .env from filling the value in.
    result = run_check(**{name: ""})
    assert result.returncode != 0
    assert f"Set the {name} environment variable" in result.stderr


PRODUCTION = {
    "DEBUG": "",
    "FRONTEND_URL": "https://smartcity.example",
    "EMAIL_HOST": "smtp.example",
    "EMAIL_HOST_USER": "user",
    "EMAIL_HOST_PASSWORD": "unused",
    "DEFAULT_FROM_EMAIL": "noreply@smartcity.example",
    "ALLOWED_HOSTS": "smartcity.example",
    "PHOTO_BUCKET": "photos",
    "PHOTO_ACCESS_KEY": "unused",
    "PHOTO_SECRET_KEY": "unused",
    "SECRET_KEY": "only-for-this-test-" + "abcdefghijklmnopqrstuvwxyz0123456789",
    "TRUSTED_PROXIES": "1",
}


def test_production_settings_pass_the_deployment_check():
    result = run_check("--deploy", "--fail-level", "WARNING", **PRODUCTION)
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("name", ["EMAIL_HOST", "PHOTO_BUCKET", "ALLOWED_HOSTS"])
def test_production_refuses_to_start_when_incomplete(name):
    result = run_check(**{**PRODUCTION, name: ""})
    assert result.returncode != 0
    assert f"Set the {name} environment variable" in result.stderr


def test_debug_rejects_typos():
    result = run_check(DEBUG="ture")
    assert result.returncode != 0
    assert "DEBUG must be true or false" in result.stderr


def test_api_is_private_by_default():
    assert settings.REST_FRAMEWORK["DEFAULT_PERMISSION_CLASSES"] == [
        "rest_framework.permissions.IsAuthenticated"
    ]


def test_env_example_contains_names_only():
    lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    settings_lines = [line for line in lines if line and not line.startswith("#")]
    assert settings_lines
    assert all(line.endswith("=") for line in settings_lines)


@pytest.mark.parametrize("path", [".env", ".env.production", "backend/.env", "server.key"])
def test_secret_files_are_ignored_by_git(path):
    result = subprocess.run(["git", "check-ignore", "-q", path], cwd=ROOT, timeout=30)
    assert result.returncode == 0
