import pytest
from django.test import override_settings
from django.urls import reverse
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from config.settings import base as base_settings
from config.settings.security import validate_production_security


@pytest.mark.django_db
def test_unauthenticated_requests_are_rejected_and_request_id_returned(api_client):
    protected_urls = [
        reverse("organizations:organization-list-create"),
        reverse("hotels:hotel-list-create"),
        reverse("search:search-job-list-create"),
        reverse("leads:lead-list"),
        reverse("crm:sales-performance"),
        reverse("reports:reports-summary"),
        reverse("subscriptions:current-subscription"),
        reverse("audit:audit-list"),
        reverse("notifications:notification-list"),
        reverse("super_admin:overview"),
    ]
    for url in protected_urls:
        resp = api_client.get(url)
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED
        assert "X-Request-ID" in resp.headers


@pytest.mark.django_db
def test_argon2_password_hashing_and_production_security_validators():
    assert base_settings.PASSWORD_HASHERS[0] == "django.contrib.auth.hashers.Argon2PasswordHasher"
    with override_settings(PASSWORD_HASHERS=base_settings.PASSWORD_HASHERS):
        user = UserFactory(password="StrongPass!98765")
        assert user.password.startswith("argon2")

    with pytest.raises(RuntimeError):
        validate_production_security(
            secret_key="dev-insecure-change-me-in-production",
            allowed_hosts=["app.nexus.in"],
        )

    with pytest.raises(RuntimeError):
        validate_production_security(
            secret_key="a" * 48,
            allowed_hosts=["*"],
        )

    validate_production_security(
        secret_key="a" * 48,
        allowed_hosts=["api.trippulse.in"],
    )
