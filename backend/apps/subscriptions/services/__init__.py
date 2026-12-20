import json
import uuid
from datetime import datetime, timedelta
from typing import Any

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.hotels.models import HotelProfile
from apps.organizations.models import (
    Invitation,
    InvitationStatus,
    Organization,
    OrganizationMembership,
)
from apps.subscriptions.models import (
    DEFAULT_SUBSCRIPTION_PLANS,
    BillingTransaction,
    BillingTransactionStatus,
    BillingTransactionType,
    PlanCode,
    Subscription,
    SubscriptionPlan,
    SubscriptionStatus,
    UsageMetricType,
    UsageRecord,
)
from common.exceptions import ApplicationError, QuotaExceededError
from integrations.payment import BasePaymentGateway, get_payment_gateway


def ensure_default_plans() -> dict[str, SubscriptionPlan]:
    """Ensure DB-backed subscription plans exist."""
    plans: dict[str, SubscriptionPlan] = {}
    for code, meta in DEFAULT_SUBSCRIPTION_PLANS.items():
        plan, _ = SubscriptionPlan.objects.get_or_create(
            code=code,
            defaults=dict(meta),  # type: ignore[arg-type]
        )
        plans[code] = plan
    return plans


@transaction.atomic
def get_or_create_active_subscription(organization: Organization) -> Subscription:
    """Return an organization's active/trial subscription, provisioning a Starter trial if absent."""
    now = timezone.now()
    existing = (
        Subscription.objects.for_organization(organization.id)
        .select_related("plan")
        .filter(status__in=[SubscriptionStatus.ACTIVE, SubscriptionStatus.TRIAL])
        .order_by("-created_at")
        .first()
    )
    if existing is not None:
        if existing.current_period_end <= now or (
            existing.status == SubscriptionStatus.TRIAL
            and existing.trial_ends_at is not None
            and existing.trial_ends_at <= now
        ):
            existing.status = SubscriptionStatus.EXPIRED
            existing.save(update_fields=["status", "updated_at"])
            raise ApplicationError(
                "Your subscription or trial period has expired.",
                code="SUBSCRIPTION_EXPIRED",
            )
        return existing

    if Subscription.objects.for_organization(organization.id).exists():
        raise ApplicationError(
            "No active subscription found for this organization.",
            code="SUBSCRIPTION_INACTIVE",
        )

    plans = ensure_default_plans()
    starter = plans[PlanCode.STARTER]
    return Subscription.objects.create(
        organization=organization,
        plan=starter,
        status=SubscriptionStatus.TRIAL,
        trial_ends_at=now + timedelta(days=14),
        current_period_start=now,
        current_period_end=now + timedelta(days=30),
    )


def check_hotel_creation_limit(*, organization: Organization) -> None:
    """Enforce DB-stored max_hotels limit before registering a new hotel."""
    sub = get_or_create_active_subscription(organization)
    active_hotels = HotelProfile.objects.for_organization(organization.id).filter(
        is_active=True
    ).count()
    if active_hotels >= sub.plan.max_hotels:
        raise QuotaExceededError(
            detail={
                "message": "Maximum hotel limit reached for your subscription plan.",
                "plan": sub.plan.code,
                "limit": sub.plan.max_hotels,
                "used": active_hotels,
            }
        )


def check_team_member_limit(*, organization: Organization) -> None:
    """Enforce DB-stored max_team_members limit before issuing an invitation."""
    sub = get_or_create_active_subscription(organization)
    active_members = OrganizationMembership.objects.for_organization(organization.id).filter(
        is_active=True
    ).count()
    pending_invites = Invitation.objects.for_organization(organization.id).filter(
        status=InvitationStatus.PENDING
    ).count()
    used = active_members + pending_invites
    if used >= sub.plan.max_team_members:
        raise QuotaExceededError(
            detail={
                "message": "Maximum team member limit reached for your subscription plan.",
                "plan": sub.plan.code,
                "limit": sub.plan.max_team_members,
                "used": used,
            }
        )


@transaction.atomic
def check_and_consume_search_quota(
    *,
    organization: Organization,
    units: int = 1,
) -> UsageRecord:
    """Enforce DB-configured monthly_search_limit before launching a SearchJob."""
    subscription = get_or_create_active_subscription(organization)
    locked_sub = (
        Subscription.objects.select_for_update()
        .select_related("plan")
        .get(id=subscription.id)
    )
    period_start = locked_sub.current_period_start.date()
    used = (
        UsageRecord.objects.for_organization(organization.id)
        .filter(
            metric_type=UsageMetricType.SEARCH_JOB,
            billing_period_start=period_start,
        )
        .aggregate(total=Sum("quantity"))
        .get("total")
        or 0
    )
    limit = locked_sub.plan.monthly_search_limit
    if used + units > limit:
        raise QuotaExceededError(
            detail={
                "message": "Monthly search job limit exceeded for your subscription plan.",
                "plan": locked_sub.plan.code,
                "limit": limit,
                "used": used,
                "requested": units,
            }
        )

    return UsageRecord.objects.create(
        organization=organization,
        subscription=locked_sub,
        metric_type=UsageMetricType.SEARCH_JOB,
        quantity=units,
        billing_period_start=period_start,
    )


@transaction.atomic
def create_checkout_order(
    *,
    organization: Organization,
    actor: User,
    plan_code: str,
    idempotency_key: str = "",
    gateway: BasePaymentGateway | None = None,
) -> BillingTransaction:
    """Initiate a payment order to activate, upgrade, downgrade, or renew a plan."""
    clean_idem = idempotency_key.strip()
    if clean_idem:
        existing_txn = BillingTransaction.objects.for_organization(organization.id).filter(
            idempotency_key=clean_idem
        ).first()
        if existing_txn is not None:
            return existing_txn

    ensure_default_plans()
    target_plan = SubscriptionPlan.objects.filter(code=plan_code, is_active=True).first()
    if target_plan is None:
        raise ValidationError({"plan_code": ["Selected subscription plan is not available."]})

    # Allow checkout even if previous subscription expired/cancelled
    current_sub = (
        Subscription.objects.for_organization(organization.id)
        .select_related("plan")
        .order_by("-created_at")
        .first()
    )
    if current_sub is None:
        current_sub = get_or_create_active_subscription(organization)

    # Validate downgrade safety against existing active hotels and staff
    active_hotels = HotelProfile.objects.for_organization(organization.id).filter(
        is_active=True
    ).count()
    if active_hotels > target_plan.max_hotels:
        raise ValidationError(
            {
                "plan_code": [
                    f"Cannot switch to {target_plan.name}: organization has {active_hotels} active hotels "
                    f"(plan limit is {target_plan.max_hotels})."
                ]
            }
        )

    active_members = OrganizationMembership.objects.for_organization(organization.id).filter(
        is_active=True
    ).count()
    if active_members > target_plan.max_team_members:
        raise ValidationError(
            {
                "plan_code": [
                    f"Cannot switch to {target_plan.name}: organization has {active_members} active members "
                    f"(plan limit is {target_plan.max_team_members})."
                ]
            }
        )

    if current_sub.status == SubscriptionStatus.TRIAL:
        txn_type = BillingTransactionType.ACTIVATION
    elif target_plan.monthly_price_inr > current_sub.plan.monthly_price_inr:
        txn_type = BillingTransactionType.UPGRADE
    elif target_plan.monthly_price_inr < current_sub.plan.monthly_price_inr:
        txn_type = BillingTransactionType.DOWNGRADE
    else:
        txn_type = BillingTransactionType.RENEWAL

    gw = gateway or get_payment_gateway()
    receipt = uuid.uuid4().hex[:16]
    order = gw.create_order(
        amount=target_plan.monthly_price_inr,
        currency="INR",
        receipt=receipt,
    )

    return BillingTransaction.objects.create(
        organization=organization,
        subscription=current_sub,
        target_plan=target_plan,
        initiated_by=actor,
        gateway_provider=gw.provider_code,
        gateway_order_id=order.gateway_order_id,
        idempotency_key=clean_idem,
        amount=order.amount,
        currency=order.currency,
        transaction_type=txn_type,
        status=BillingTransactionStatus.CREATED,
    )


@transaction.atomic
def _apply_paid_transaction(
    *,
    txn: BillingTransaction,
    gateway_payment_id: str,
) -> BillingTransaction:
    if txn.status == BillingTransactionStatus.PAID:
        return txn

    now = timezone.now()
    txn.gateway_payment_id = gateway_payment_id
    txn.status = BillingTransactionStatus.PAID
    txn.paid_at = now
    txn.save(update_fields=["gateway_payment_id", "status", "paid_at", "updated_at"])

    sub = Subscription.objects.select_for_update().get(id=txn.subscription_id)
    sub.plan = txn.target_plan
    sub.status = SubscriptionStatus.ACTIVE
    sub.trial_ends_at = None
    sub.current_period_start = now
    sub.current_period_end = now + timedelta(days=30)
    sub.save(
        update_fields=[
            "plan",
            "status",
            "trial_ends_at",
            "current_period_start",
            "current_period_end",
            "updated_at",
        ]
    )
    return txn


@transaction.atomic
def confirm_checkout_payment(
    *,
    organization: Organization,
    gateway_order_id: str,
    gateway_payment_id: str,
    gateway_signature: str,
    gateway: BasePaymentGateway | None = None,
) -> BillingTransaction:
    """Verify gateway payment signature and activate/upgrade subscription."""
    txn = (
        BillingTransaction.objects.for_organization(organization.id)
        .select_for_update()
        .select_related("target_plan", "subscription")
        .filter(gateway_order_id=gateway_order_id)
        .first()
    )
    if txn is None:
        raise ApplicationError("Billing order not found.", code="ORDER_NOT_FOUND")

    if txn.status == BillingTransactionStatus.PAID:
        return txn

    gw = gateway or get_payment_gateway()
    if not gw.verify_payment_signature(
        order_id=gateway_order_id,
        payment_id=gateway_payment_id,
        signature=gateway_signature,
    ):
        raise ApplicationError(
            "Invalid payment signature.",
            code="INVALID_PAYMENT_SIGNATURE",
        )

    return _apply_paid_transaction(txn=txn, gateway_payment_id=gateway_payment_id)


@transaction.atomic
def handle_payment_webhook(
    *,
    raw_body: bytes,
    signature: str,
    gateway: BasePaymentGateway | None = None,
) -> dict[str, Any]:
    """Process verified payment gateway webhooks idempotently."""
    gw = gateway or get_payment_gateway()
    if not gw.verify_webhook_signature(raw_body, signature):
        raise ApplicationError(
            "Invalid webhook signature.",
            code="INVALID_WEBHOOK_SIGNATURE",
            )

    try:
        payload = json.loads(raw_body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValidationError({"payload": ["Invalid JSON webhook payload."]}) from exc

    event = str(payload.get("event") or "")
    payment_entity = (
        payload.get("payload", {}).get("payment", {}).get("entity", {})
        if isinstance(payload.get("payload"), dict)
        else {}
    )
    order_id = str(payment_entity.get("order_id") or "")
    payment_id = str(payment_entity.get("id") or "")

    if not order_id:
        return {"processed": False, "reason": "No order_id in webhook payload."}

    txn = (
        BillingTransaction.objects.select_for_update()
        .select_related("target_plan", "subscription")
        .filter(gateway_order_id=order_id)
        .first()
    )
    if txn is None:
        return {"processed": False, "reason": "Order not found."}

    if event in {"payment.captured", "order.paid"}:
        _apply_paid_transaction(txn=txn, gateway_payment_id=payment_id)
        return {"processed": True, "status": txn.status, "order_id": order_id}

    if event == "payment.failed" and txn.status != BillingTransactionStatus.PAID:
        txn.status = BillingTransactionStatus.FAILED
        txn.gateway_payment_id = payment_id
        txn.save(update_fields=["status", "gateway_payment_id", "updated_at"])
        return {"processed": True, "status": txn.status, "order_id": order_id}

    return {"processed": False, "reason": f"Unhandled event {event}"}


@transaction.atomic
def cancel_subscription(*, organization: Organization) -> Subscription:
    sub = get_or_create_active_subscription(organization)
    sub.status = SubscriptionStatus.CANCELLED
    sub.save(update_fields=["status", "updated_at"])
    return sub


def expire_due_subscriptions(*, now: datetime | None = None) -> int:
    """Batch job helper to mark expired trial/active subscriptions."""
    cutoff = now or timezone.now()
    expired_active = Subscription.objects.filter(
        status=SubscriptionStatus.ACTIVE,
        current_period_end__lte=cutoff,
    ).update(status=SubscriptionStatus.EXPIRED, updated_at=cutoff)
    expired_trial = Subscription.objects.filter(
        status=SubscriptionStatus.TRIAL,
        trial_ends_at__lte=cutoff,
    ).update(status=SubscriptionStatus.EXPIRED, updated_at=cutoff)
    return expired_active + expired_trial


# Re-export status code helper cleanly
assert status.HTTP_402_PAYMENT_REQUIRED == 402
