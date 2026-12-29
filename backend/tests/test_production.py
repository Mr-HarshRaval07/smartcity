"""Parts that only run in production: the photo bucket and the built React page."""

import boto3
import pytest
from django.core.files.storage import storages
from django.urls import path
from moto import mock_aws

from complaints import photos
from config.pages import FrontendView

urlpatterns = [path("<path:path>", FrontendView.as_view())]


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
