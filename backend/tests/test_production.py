"""Parts that only run in production: the photo bucket and the built React page."""

import os
import subprocess
import sys

import boto3
import pytest
from django.core.files.storage import storages
from django.urls import include, path, re_path
from moto import mock_aws

from complaints import photos
from config.pages import FrontendView
from tests.test_configuration import BACKEND

PAGES = r"^(?!api/|assets/)(?P<path>.*)$"
urlpatterns = [path("api/", include("accounts.urls")), re_path(PAGES, FrontendView.as_view())]


def test_photos_are_stored_read_and_removed_in_a_bucket(settings, monkeypatch):
    with mock_aws():
        client = boto3.client(
            "s3", region_name="us-east-1", aws_access_key_id="x", aws_secret_access_key="x"
        )
        client.create_bucket(Bucket="photos")
        options = {"access_key": "x", "secret_key": "x", "region_name": "us-east-1"}
        bucket = storages.create_storage(
            {
                "BACKEND": "storages.backends.s3.S3Storage",
                "OPTIONS": {"bucket_name": "photos", **options},
            }
        )
        monkeypatch.setattr(photos, "default_storage", bucket)
        with photos.stored([b"first"]) as files:
            key = files[0][0]
        assert bucket.open(key).read() == b"first"
        with pytest.raises(FileNotFoundError):
            bucket.open("photos/missing.jpg")
        with pytest.raises(RuntimeError), photos.stored([b"second"]):
            raise RuntimeError
        assert [item["Key"] for item in client.list_objects_v2(Bucket="photos")["Contents"]] == [
            key
        ]


@pytest.mark.urls("tests.test_production")
def test_react_page_is_sent_for_app_addresses(client, settings, tmp_path):
    (tmp_path / "index.html").write_text("<title>SmartCity</title>")
    settings.FRONTEND_BUILD = tmp_path
    response = client.get("/complaints/7")
    assert response.status_code == 200
    assert response["Cache-Control"] == "no-cache"
    assert b"SmartCity" in response.content
    policy = response["Content-Security-Policy"]
    assert "default-src 'self'" in policy
    assert "script-src" not in policy  # So scripts follow default-src: this site only.
    assert response["Referrer-Policy"] == "strict-origin"
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"


def test_a_missing_script_is_not_found(tmp_path):
    """Checked with the real address list, which needs the built page to be set at start."""
    (tmp_path / "index.html").write_text("<title>SmartCity</title>")
    code = """
import django
django.setup()
from django.test import Client
client = Client()
print([client.get(a, HTTP_HOST="localhost").status_code
       for a in ("/assets/old.js", "/reset-password", "/api/missing/")])
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND,
        env={
            **os.environ,
            "DJANGO_SETTINGS_MODULE": "config.settings",
            "FRONTEND_BUILD": str(tmp_path),
        },
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.stdout.strip() == "[404, 200, 404]", result.stderr
