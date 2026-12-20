import pytest
from django.urls import reverse
from rest_framework import status


@pytest.mark.django_db
def test_health_check_returns_ok(api_client):
    response = api_client.get(reverse("core:health-check"))

    assert response.status_code == status.HTTP_200_OK
    assert response.data["status"] == "ok"
    assert response.data["database"] == "ok"
    assert response.data["cache"] == "ok"
    assert "X-Request-ID" in response.headers


@pytest.mark.django_db
def test_health_check_returns_503_when_database_unavailable(api_client, monkeypatch):
    def broken_health() -> dict[str, str]:
        return {
            "status": "degraded",
            "database": "error",
            "cache": "ok",
            "version": "1.0.0",
        }

    monkeypatch.setattr("apps.core.views.check_system_health", broken_health)
    response = api_client.get(reverse("core:health-check"))

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
    assert response.data["status"] == "degraded"


@pytest.mark.django_db
def test_openapi_schema_endpoint_available(api_client):
    response = api_client.get(reverse("api-schema"))

    assert response.status_code == status.HTTP_200_OK
    assert "openapi" in response.data
