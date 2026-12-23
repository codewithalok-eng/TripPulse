import logging
import secrets
import smtplib
from uuid import UUID

from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import (
    EmailVerificationToken,
    PasswordResetToken,
    User,
    generate_otp_code,
    generate_raw_token,
    hash_token,
)
from common.exceptions import ApplicationError
from config.settings.env import env

logger = logging.getLogger(__name__)


class AuthenticationError(ApplicationError):
    status_code = status.HTTP_401_UNAUTHORIZED
    default_detail = "Invalid authentication credentials."
    default_code = "AUTHENTICATION_FAILED"


class EmailNotVerifiedError(ApplicationError):
    status_code = status.HTTP_403_FORBIDDEN
    default_detail = "Please verify your email address before signing in."
    default_code = "EMAIL_NOT_VERIFIED"


class InvalidTokenError(ApplicationError):
    status_code = status.HTTP_400_BAD_REQUEST
    default_detail = "The provided token is invalid or has expired."
    default_code = "INVALID_OR_EXPIRED_TOKEN"


class EmailDeliveryError(ApplicationError):
    status_code = status.HTTP_502_BAD_GATEWAY
    default_detail = (
        "Unable to send verification email. Verify SMTP settings "
        "(EMAIL_HOST, EMAIL_PORT, EMAIL_USE_TLS, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD)."
    )
    default_code = "EMAIL_DELIVERY_FAILED"


def _send_email_or_raise(*, subject: str, message: str, recipient_email: str) -> None:
    """Dispatch an email via Django's configured backend and wrap SMTP/network errors cleanly."""
    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=env.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient_email],
            fail_silently=False,
        )
    except (smtplib.SMTPException, OSError) as exc:
        logger.exception("Email delivery failed for recipient %s", recipient_email)
        raise EmailDeliveryError() from exc


def _validate_user_password(password: str, user: User | None = None) -> None:
    try:
        validate_password(password, user=user)
    except DjangoValidationError as exc:
        raise ValidationError({"password": list(exc.messages)}) from exc


def _issue_verification_token(user: User) -> tuple[str, str]:
    now = timezone.now()
    EmailVerificationToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)
    raw_token = generate_raw_token()
    raw_otp = generate_otp_code()
    EmailVerificationToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        otp_hash=hash_token(f"{user.email}:{raw_otp}"),
        expires_at=EmailVerificationToken.default_expiry(),
    )
    return raw_token, raw_otp


def _send_verification_email(user: User, raw_token: str, raw_otp: str) -> None:
    verify_url = f"{env.FRONTEND_BASE_URL.rstrip('/')}/?token={raw_token}"
    _send_email_or_raise(
        subject="Verify your TripPulse account",
        message=(
            f"Hello {user.full_name or user.email},\n\n"
            f"Verify your TripPulse account using the 6-digit OTP or verification token below:\n"
            f"Verification OTP: {raw_otp}\n"
            f"Token: {raw_token}\n"
            f"Link: {verify_url}\n"
        ),
        recipient_email=user.email,
    )


@transaction.atomic
def register_user(*, email: str, password: str, full_name: str = "") -> User:
    """Register a new user account and dispatch a single-use verification email."""
    normalized_email = User.objects.normalize_email(email).lower()
    if User.objects.filter(email=normalized_email).exists():
        raise ValidationError({"email": ["A user with this email already exists."]})

    temp_user = User(email=normalized_email, full_name=full_name.strip())
    _validate_user_password(password, user=temp_user)

    user = User.objects.create_user(
        email=normalized_email,
        password=password,
        full_name=full_name.strip(),
        is_active=True,
        is_email_verified=False,
    )
    raw_token, raw_otp = _issue_verification_token(user)
    transaction.on_commit(lambda: _send_verification_email(user, raw_token, raw_otp))
    return user


def verify_email(*, token: str = "", email: str = "", otp: str = "") -> User:
    """Validate an email verification token or 6-digit OTP and mark the user verified."""
    cleaned_token = token.strip()
    if cleaned_token:
        with transaction.atomic():
            token_obj = (
                EmailVerificationToken.objects.select_for_update()
                .select_related("user")
                .filter(token_hash=hash_token(cleaned_token), used_at__isnull=True)
                .first()
            )
            if token_obj is None or token_obj.is_expired:
                raise InvalidTokenError("Email verification token is invalid or has expired.")
            return _mark_verification_consumed(token_obj)

    normalized_email = User.objects.normalize_email(email).lower()
    cleaned_otp = otp.strip()
    token_obj = (
        EmailVerificationToken.objects.select_related("user")
        .filter(user__email=normalized_email, used_at__isnull=True)
        .order_by("-created_at")
        .first()
    )
    if token_obj is None or token_obj.is_expired or not token_obj.otp_hash:
        raise InvalidTokenError("Email verification OTP is invalid or has expired.")
    if token_obj.failed_attempts >= EmailVerificationToken.MAX_OTP_ATTEMPTS:
        raise InvalidTokenError(
            "Too many failed OTP attempts. Please request a new verification email."
        )

    expected_otp_hash = hash_token(f"{normalized_email}:{cleaned_otp}")
    if not secrets.compare_digest(token_obj.otp_hash, expected_otp_hash):
        EmailVerificationToken.objects.filter(pk=token_obj.pk).update(
            failed_attempts=F("failed_attempts") + 1
        )
        raise InvalidTokenError("Email verification OTP is invalid or has expired.")

    with transaction.atomic():
        locked = (
            EmailVerificationToken.objects.select_for_update()
            .select_related("user")
            .filter(pk=token_obj.pk, used_at__isnull=True)
            .first()
        )
        if locked is None or locked.is_expired:
            raise InvalidTokenError("Email verification OTP is invalid or has expired.")
        return _mark_verification_consumed(locked)


def _mark_verification_consumed(token_obj: EmailVerificationToken) -> User:
    now = timezone.now()
    token_obj.used_at = now
    token_obj.save(update_fields=["used_at", "updated_at"])

    user = token_obj.user
    user.is_email_verified = True
    user.email_verified_at = now
    user.save(update_fields=["is_email_verified", "email_verified_at", "updated_at"])
    return user


@transaction.atomic
def resend_verification_email(*, email: str) -> None:
    """Re-send verification email without disclosing account existence."""
    normalized_email = User.objects.normalize_email(email).lower()
    user = User.objects.filter(email=normalized_email, is_active=True).first()
    if user is None or user.is_email_verified:
        return
    raw_token, raw_otp = _issue_verification_token(user)
    transaction.on_commit(lambda: _send_verification_email(user, raw_token, raw_otp))


def login_user(*, email: str, password: str) -> dict[str, object]:
    """Authenticate a verified active user and issue JWT access and refresh tokens."""
    normalized_email = User.objects.normalize_email(email).lower()
    existing_user = User.objects.filter(email=normalized_email).first()
    if existing_user is not None and not existing_user.is_active:
        raise AuthenticationError("This account has been deactivated.")

    user = authenticate(username=normalized_email, password=password)
    if user is None:
        raise AuthenticationError("Invalid email or password.")

    if not user.is_email_verified:
        raise EmailNotVerifiedError()

    user.last_login = timezone.now()
    user.save(update_fields=["last_login", "updated_at"])

    refresh = RefreshToken.for_user(user)
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "user": user,
    }


def logout_user(*, refresh_token: str) -> None:
    """Revoke a JWT refresh token by adding it to the token blacklist."""
    try:
        token = RefreshToken(refresh_token)
        token.blacklist()
    except TokenError as exc:
        raise InvalidTokenError("Invalid or already revoked refresh token.") from exc


@transaction.atomic
def request_password_reset(*, email: str) -> None:
    """Issue a password reset token silently (anti-enumeration)."""
    normalized_email = User.objects.normalize_email(email).lower()
    user = User.objects.filter(email=normalized_email, is_active=True).first()
    if user is None:
        return

    now = timezone.now()
    PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(used_at=now)

    raw_token = generate_raw_token()
    PasswordResetToken.objects.create(
        user=user,
        token_hash=hash_token(raw_token),
        expires_at=PasswordResetToken.default_expiry(),
    )

    reset_url = f"{env.FRONTEND_BASE_URL.rstrip('/')}/reset-password?token={raw_token}"
    transaction.on_commit(
        lambda: _send_email_or_raise(
            subject="Reset your TripPulse password",
            message=(
                f"Hello {user.full_name or user.email},\n\n"
                f"Use the following token or link to reset your password:\n"
                f"Token: {raw_token}\n"
                f"Link: {reset_url}\n"
            ),
            recipient_email=user.email,
        )
    )


@transaction.atomic
def reset_password(*, token: str, new_password: str) -> User:
    """Consume a single-use password reset token and update the user's password."""
    token_obj = (
        PasswordResetToken.objects.select_for_update()
        .select_related("user")
        .filter(token_hash=hash_token(token), used_at__isnull=True)
        .first()
    )
    if token_obj is None or token_obj.is_expired or not token_obj.user.is_active:
        raise InvalidTokenError("Password reset token is invalid or has expired.")

    user = token_obj.user
    _validate_user_password(new_password, user=user)

    user.set_password(new_password)
    user.save(update_fields=["password", "updated_at"])

    token_obj.used_at = timezone.now()
    token_obj.save(update_fields=["used_at", "updated_at"])
    return user


@transaction.atomic
def set_user_active_status(*, actor: User, target_user_id: UUID, is_active: bool) -> User:
    """Activate or deactivate a platform user account (Super Admin only)."""
    if not actor.is_super_admin:
        raise ApplicationError("Only a SaaS Super Admin can change user activation status.")
    if actor.id == target_user_id and not is_active:
        raise ValidationError({"is_active": ["You cannot deactivate your own Super Admin account."]})

    target = User.objects.filter(id=target_user_id).first()
    if target is None:
        raise ApplicationError("User not found.", code="NOT_FOUND")
    target.is_active = is_active
    target.save(update_fields=["is_active", "updated_at"])
    return target
