import re
import smtplib
from datetime import timedelta

import pytest
from django.conf import settings
from django.contrib.auth.hashers import identify_hasher, is_password_usable
from django.core import mail
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from apps.accounts.models import EmailVerificationToken, PasswordResetToken, User
from apps.accounts.tests.factories import UserFactory


def _extract_token(body: str) -> str:
    match = re.search(r"Token:\s*(\S+)", body)
    assert match is not None, f"Token not found in email body: {body}"
    return match.group(1)


def _extract_otp(body: str) -> str:
    match = re.search(r"Verification OTP:\s*(\d{6})", body)
    assert match is not None, f"OTP not found in email body: {body}"
    return match.group(1)


@pytest.mark.django_db
def test_register_verify_email_and_login_flow(api_client, django_capture_on_commit_callbacks):
    register_url = reverse("accounts:register")
    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(
            register_url,
            {
                "email": "owner@nexushospitality.test",
                "password": "NexusPassword!2026",
                "full_name": "Aarav Sharma",
            },
            format="json",
        )
    assert response.status_code == status.HTTP_201_CREATED
    assert response.data["is_email_verified"] is False
    assert len(mail.outbox) == 1
    token = _extract_token(mail.outbox[0].body)

    # Unverified user cannot log in
    login_url = reverse("accounts:login")
    blocked = api_client.post(
        login_url,
        {"email": "owner@nexushospitality.test", "password": "NexusPassword!2026"},
        format="json",
    )
    assert blocked.status_code == status.HTTP_403_FORBIDDEN
    assert blocked.data["error"]["code"] == "EMAIL_NOT_VERIFIED"

    # Verify email succeeds once
    verify_url = reverse("accounts:verify-email")
    verified = api_client.post(verify_url, {"token": token}, format="json")
    assert verified.status_code == status.HTTP_200_OK
    assert verified.data["is_email_verified"] is True

    # Token cannot be reused
    reused = api_client.post(verify_url, {"token": token}, format="json")
    assert reused.status_code == status.HTTP_400_BAD_REQUEST
    assert reused.data["error"]["code"] == "INVALID_OR_EXPIRED_TOKEN"

    # Login succeeds after verification
    logged_in = api_client.post(
        login_url,
        {"email": "owner@nexushospitality.test", "password": "NexusPassword!2026"},
        format="json",
    )
    assert logged_in.status_code == status.HTTP_200_OK
    access = logged_in.data["access"]
    refresh = logged_in.data["refresh"]

    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    me = api_client.get(reverse("accounts:me"))
    assert me.status_code == status.HTTP_200_OK
    assert me.data["email"] == "owner@nexushospitality.test"

    # Logout blacklists refresh token
    logout_resp = api_client.post(reverse("accounts:logout"), {"refresh": refresh}, format="json")
    assert logout_resp.status_code == status.HTTP_200_OK

    refresh_resp = api_client.post(
        reverse("accounts:token-refresh"),
        {"refresh": refresh},
        format="json",
    )
    assert refresh_resp.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
def test_expired_email_verification_token_rejected(api_client, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        api_client.post(
            reverse("accounts:register"),
            {"email": "late@nexushospitality.test", "password": "NexusPassword!2026"},
            format="json",
        )
    token = _extract_token(mail.outbox[0].body)
    EmailVerificationToken.objects.update(expires_at=timezone.now() - timedelta(minutes=1))

    resp = api_client.post(reverse("accounts:verify-email"), {"token": token}, format="json")
    assert resp.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_forgot_and_reset_password_flow(api_client, django_capture_on_commit_callbacks):
    user = UserFactory(email="manager@nexushospitality.test", password="OldPassword!2026")

    # Unknown email still returns 200 to avoid account enumeration
    with django_capture_on_commit_callbacks(execute=True):
        unknown = api_client.post(
            reverse("accounts:forgot-password"),
            {"email": "nonexistent@example.com"},
            format="json",
        )
    assert unknown.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 0

    with django_capture_on_commit_callbacks(execute=True):
        resp = api_client.post(
            reverse("accounts:forgot-password"),
            {"email": user.email},
            format="json",
        )
    assert resp.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 1
    token = _extract_token(mail.outbox[0].body)

    reset_resp = api_client.post(
        reverse("accounts:reset-password"),
        {"token": token, "new_password": "NewStrongPassword!2026"},
        format="json",
    )
    assert reset_resp.status_code == status.HTTP_200_OK
    assert PasswordResetToken.objects.filter(user=user, used_at__isnull=False).exists()

    old_login = api_client.post(
        reverse("accounts:login"),
        {"email": user.email, "password": "OldPassword!2026"},
        format="json",
    )
    assert old_login.status_code == status.HTTP_401_UNAUTHORIZED

    new_login = api_client.post(
        reverse("accounts:login"),
        {"email": user.email, "password": "NewStrongPassword!2026"},
        format="json",
    )
    assert new_login.status_code == status.HTTP_200_OK


@pytest.mark.django_db
def test_super_admin_can_deactivate_user_and_block_login(api_client):
    super_admin = UserFactory(is_super_admin=True, is_staff=True)
    regular = UserFactory(email="staff@nexushospitality.test", password="StaffPassword!2026")

    # Non-super-admin cannot toggle user status
    api_client.force_authenticate(user=regular)
    forbidden = api_client.patch(
        reverse("accounts:user-status", kwargs={"user_id": regular.id}),
        {"is_active": False},
        format="json",
    )
    assert forbidden.status_code == status.HTTP_403_FORBIDDEN

    # Super Admin deactivates user
    api_client.force_authenticate(user=super_admin)
    deactivated = api_client.patch(
        reverse("accounts:user-status", kwargs={"user_id": regular.id}),
        {"is_active": False},
        format="json",
    )
    assert deactivated.status_code == status.HTTP_200_OK
    assert deactivated.data["is_active"] is False

    api_client.force_authenticate(user=None)
    login_blocked = api_client.post(
        reverse("accounts:login"),
        {"email": regular.email, "password": "StaffPassword!2026"},
        format="json",
    )
    assert login_blocked.status_code == status.HTTP_401_UNAUTHORIZED
    assert User.objects.get(id=regular.id).is_active is False


@pytest.mark.django_db
def test_password_stored_as_argon2_hash_and_email_otp_verification_with_lockout(
    api_client, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        reg = api_client.post(
            reverse("accounts:register"),
            {
                "email": "guptaalok653@gmail.com",
                "password": "StrongHotelPass!2026",
                "full_name": "Alok Gupta",
            },
            format="json",
        )
    assert reg.status_code == status.HTTP_201_CREATED
    user = User.objects.get(email="guptaalok653@gmail.com")
    assert user.password != "StrongHotelPass!2026"
    assert is_password_usable(user.password)
    assert identify_hasher(user.password) is not None
    assert user.check_password("StrongHotelPass!2026")
    from config.settings import base as base_settings

    assert base_settings.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")

    assert len(mail.outbox) == 1
    otp = _extract_otp(mail.outbox[0].body)
    wrong_otp = "000000" if otp != "000000" else "999999"

    # Wrong OTP increments failed_attempts and locks out after MAX_OTP_ATTEMPTS (5)
    verify_url = reverse("accounts:verify-email")
    for _ in range(EmailVerificationToken.MAX_OTP_ATTEMPTS):
        bad = api_client.post(
            verify_url,
            {"email": "guptaalok653@gmail.com", "otp": wrong_otp},
            format="json",
        )
        assert bad.status_code == status.HTTP_400_BAD_REQUEST

    # Even the previously valid OTP is now blocked due to too many attempts
    locked = api_client.post(
        verify_url,
        {"email": "guptaalok653@gmail.com", "otp": otp},
        format="json",
    )
    assert locked.status_code == status.HTTP_400_BAD_REQUEST
    assert "Too many failed OTP attempts" in locked.data["error"]["message"]

    # Resend issues a fresh OTP that verifies the email cleanly
    with django_capture_on_commit_callbacks(execute=True):
        resend = api_client.post(
            reverse("accounts:resend-verification"),
            {"email": "guptaalok653@gmail.com"},
            format="json",
        )
    assert resend.status_code == status.HTTP_200_OK
    assert len(mail.outbox) == 2
    fresh_otp = _extract_otp(mail.outbox[1].body)

    ok = api_client.post(
        verify_url,
        {"email": "guptaalok653@gmail.com", "otp": fresh_otp},
        format="json",
    )
    assert ok.status_code == status.HTTP_200_OK
    assert ok.data["is_email_verified"] is True


@pytest.mark.django_db(transaction=True)
def test_smtp_tls_settings_wired_and_smtp_failure_returns_clean_502(api_client, monkeypatch):
    assert hasattr(settings, "EMAIL_USE_TLS")
    assert hasattr(settings, "EMAIL_USE_SSL")
    assert hasattr(settings, "EMAIL_TIMEOUT")

    def _boom(*args, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

    monkeypatch.setattr("apps.accounts.services.send_mail", _boom)
    resp = api_client.post(
        reverse("accounts:register"),
        {"email": "smtpfail@hotel.test", "password": "StrongHotelPass!2026"},
        format="json",
    )
    assert resp.status_code == status.HTTP_502_BAD_GATEWAY
    assert resp.data["error"]["code"] == "EMAIL_DELIVERY_FAILED"
