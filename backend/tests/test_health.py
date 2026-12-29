import pytest
from django.db import OperationalError, connection


@pytest.mark.django_db
def test_health_is_public_and_reaches_postgresql(client):
    assert connection.vendor == "postgresql"
    response = client.get("/api/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}


def test_health_reports_database_failure_without_details(client, monkeypatch):
    def fail(*args, **kwargs):
        raise OperationalError("password authentication failed for user secret_name")

    monkeypatch.setattr(connection, "cursor", fail)
    response = client.get("/api/health/")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}
