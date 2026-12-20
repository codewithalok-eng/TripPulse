import hashlib
import hmac
import json
from datetime import timedelta
from decimal import Decimal

import httpx
import pytest
import respx
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from apps.accounts.tests.factories import UserFactory
from apps.hotels.tests.factories import HotelProfileFactory
from apps.organizations.models import OrganizationMembership, RoleCode
from apps.organizations.services import create_organization, ensure_default_roles
from apps.subscriptions.models import (
    BillingTransaction,
    BillingTransactionStatus,
    BillingTransactionType,
    PlanCode,
    Subscription,
    SubscriptionStatus,
)
from apps.subscriptions.services import expire_due_subscriptions, get_or_create_active_subscription
from integrations.payment import RazorpayPaymentGateway


@pytest.mark.django_db
def test_subscription_limits_checkout_upgrade_and_downgrade_guard(api_client):
    owner = UserFactory(email="owner@nexus.test")
    admin = UserFactory(email="admin@nexus.test")
    org, _ = create_organization(creator=owner, name="Nexus Hospitality")
    roles = ensure_default_roles()
    OrganizationMembership.objects.create(
        organization=org, user=admin, role=roles[RoleCode.ORG_ADMIN]
    )

    # Public plans list
    plans_resp = api_client.get(reverse("subscriptions:plan-list"))
    assert plans_resp.status_code == status.HTTP_200_OK
    assert [p["code"] for p in plans_resp.data] == [
        PlanCode.STARTER,
        PlanCode.PROFESSIONAL,
        PlanCode.ENTERPRISE,
    ]

    # Starter trial allows 1 hotel and blocks 2nd hotel
    api_client.force_authenticate(user=owner)
    h1 = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Hotel Nexus Lucknow",
            "address_line": "Charbagh",
            "city": "Lucknow",
            "state": "Uttar Pradesh",
            "total_rooms": 45,
            "max_group_capacity": 40,
        },
        format="json",
    )
    assert h1.status_code == status.HTTP_201_CREATED

    h2_blocked = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Hotel Nexus Varanasi",
            "address_line": "Dashashwamedh",
            "city": "Varanasi",
            "state": "Uttar Pradesh",
            "total_rooms": 35,
            "max_group_capacity": 30,
        },
        format="json",
    )
    assert h2_blocked.status_code == status.HTTP_429_TOO_MANY_REQUESTS
    assert h2_blocked.data["error"]["code"] == "QUOTA_EXCEEDED"

    # Team member limit (Starter max_team_members=3 -> currently 2 members, 3rd invite ok, 4th blocked)
    assert (
        api_client.post(
            reverse("organizations:organization-invitations", kwargs={"organization_id": org.id}),
            {"email": "staff3@nexus.test", "role_code": RoleCode.HOTEL_SALES_EXEC},
            format="json",
        ).status_code
        == status.HTTP_201_CREATED
    )
    assert (
        api_client.post(
            reverse("organizations:organization-invitations", kwargs={"organization_id": org.id}),
            {"email": "staff4@nexus.test", "role_code": RoleCode.HOTEL_SALES_EXEC},
            format="json",
        ).status_code
        == status.HTTP_429_TOO_MANY_REQUESTS
    )

    # Org Admin cannot initiate billing checkout (billing.manage is Owner-only)
    api_client.force_authenticate(user=admin)
    assert (
        api_client.post(
            reverse("subscriptions:checkout"),
            {"plan_code": PlanCode.PROFESSIONAL},
            format="json",
        ).status_code
        == status.HTTP_403_FORBIDDEN
    )

    # Owner initiates checkout with Idempotency-Key
    api_client.force_authenticate(user=owner)
    checkout = api_client.post(
        reverse("subscriptions:checkout"),
        {"plan_code": PlanCode.PROFESSIONAL},
        format="json",
        HTTP_IDEMPOTENCY_KEY="chk-pro-1",
    )
    assert checkout.status_code == status.HTTP_201_CREATED
    assert checkout.data["transaction_type"] == BillingTransactionType.ACTIVATION
    order_id = checkout.data["gateway_order_id"]

    # Idempotent retry returns the same order
    checkout_retry = api_client.post(
        reverse("subscriptions:checkout"),
        {"plan_code": PlanCode.PROFESSIONAL},
        format="json",
        HTTP_IDEMPOTENCY_KEY="chk-pro-1",
    )
    assert checkout_retry.data["id"] == checkout.data["id"]

    # Bad signature fails
    bad_confirm = api_client.post(
        reverse("subscriptions:confirm-payment"),
        {
            "gateway_order_id": order_id,
            "gateway_payment_id": "pay_123",
            "gateway_signature": "tampered",
        },
        format="json",
    )
    assert bad_confirm.status_code == status.HTTP_400_BAD_REQUEST

    # Valid confirmation upgrades subscription to ACTIVE PROFESSIONAL
    ok_confirm = api_client.post(
        reverse("subscriptions:confirm-payment"),
        {
            "gateway_order_id": order_id,
            "gateway_payment_id": "pay_123",
            "gateway_signature": "mock-valid-signature",
        },
        format="json",
    )
    assert ok_confirm.status_code == status.HTTP_200_OK
    assert ok_confirm.data["status"] == BillingTransactionStatus.PAID

    curr = api_client.get(reverse("subscriptions:current-subscription"))
    assert curr.data["subscription"]["status"] == SubscriptionStatus.ACTIVE
    assert curr.data["subscription"]["plan"]["code"] == PlanCode.PROFESSIONAL

    # Now 2nd hotel succeeds!
    h2_ok = api_client.post(
        reverse("hotels:hotel-list-create"),
        {
            "name": "Hotel Nexus Varanasi",
            "address_line": "Dashashwamedh",
            "city": "Varanasi",
            "state": "Uttar Pradesh",
            "total_rooms": 35,
            "max_group_capacity": 30,
        },
        format="json",
    )
    assert h2_ok.status_code == status.HTTP_201_CREATED

    # Downgrade to STARTER is blocked while 2 active hotels exist
    downgrade_blocked = api_client.post(
        reverse("subscriptions:checkout"),
        {"plan_code": PlanCode.STARTER},
        format="json",
    )
    assert downgrade_blocked.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
def test_webhook_activation_and_trial_expiration(api_client):
    owner = UserFactory(email="webhook@nexus.test")
    org, _ = create_organization(creator=owner, name="Webhook Org")

    api_client.force_authenticate(user=owner)
    order_resp = api_client.post(
        reverse("subscriptions:checkout"),
        {"plan_code": PlanCode.ENTERPRISE},
        format="json",
    )
    order_id = order_resp.data["gateway_order_id"]

    webhook_payload = {
        "event": "payment.captured",
        "payload": {
            "payment": {
                "entity": {
                    "id": "pay_rzp_999",
                    "order_id": order_id,
                }
            }
        },
    }

    # Invalid webhook signature rejected
    api_client.force_authenticate(user=None)
    bad_wh = api_client.post(
        reverse("subscriptions:razorpay-webhook"),
        data=json.dumps(webhook_payload),
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE="bad-sig",
    )
    assert bad_wh.status_code == status.HTTP_400_BAD_REQUEST

    # Valid webhook signature activates ENTERPRISE plan idempotently
    ok_wh = api_client.post(
        reverse("subscriptions:razorpay-webhook"),
        data=json.dumps(webhook_payload),
        content_type="application/json",
        HTTP_X_RAZORPAY_SIGNATURE="mock-valid-signature",
    )
    assert ok_wh.status_code == status.HTTP_200_OK
    assert ok_wh.data["processed"] is True
    assert BillingTransaction.objects.get(gateway_order_id=order_id).status == BillingTransactionStatus.PAID
    assert Subscription.objects.get(organization=org).plan.code == PlanCode.ENTERPRISE

    # Trial/subscription expiration blocks searches until renewed
    sub = Subscription.objects.get(organization=org)
    sub.current_period_end = timezone.now() - timedelta(minutes=5)
    sub.save(update_fields=["current_period_end"])
    assert expire_due_subscriptions() == 1
    sub.refresh_from_db()
    assert sub.status == SubscriptionStatus.EXPIRED

    hotel = HotelProfileFactory.build(organization=org, name="Expired Hotel")
    hotel.save()
    api_client.force_authenticate(user=owner)
    search_blocked = api_client.post(
        reverse("search:search-job-list-create"),
        {"hotel_id": str(hotel.id)},
        format="json",
    )
    assert search_blocked.status_code == status.HTTP_400_BAD_REQUEST
    assert search_blocked.data["error"]["code"] == "SUBSCRIPTION_INACTIVE"

    # Cancellation works on active subscription
    owner2 = UserFactory(email="cancel@nexus.test")
    org2, _ = create_organization(creator=owner2, name="Cancel Org")
    get_or_create_active_subscription(org2)
    api_client.force_authenticate(user=owner2)
    cancel_resp = api_client.post(reverse("subscriptions:cancel-subscription"))
    assert cancel_resp.status_code == status.HTTP_200_OK
    assert cancel_resp.data["status"] == SubscriptionStatus.CANCELLED


@respx.mock
def test_razorpay_gateway_order_paise_and_hmac_signatures():
    gw = RazorpayPaymentGateway(
        key_id="rzp_test_123",
        key_secret="secret_key",
        webhook_secret="wh_secret",
    )
    route = respx.post("https://api.razorpay.com/v1/orders").mock(
        return_value=httpx.Response(
            200,
            json={"id": "order_rzp_001", "amount": 799900, "currency": "INR", "status": "created"},
        )
    )
    order = gw.create_order(amount=Decimal("7999.00"), receipt="rcpt_pro_1")
    assert order.gateway_order_id == "order_rzp_001"
    assert json.loads(route.calls[0].request.content)["amount"] == 799900

    valid_pay_sig = hmac.new(
        b"secret_key",
        b"order_rzp_001|pay_rzp_001",
        hashlib.sha256,
    ).hexdigest()
    assert gw.verify_payment_signature(
        order_id="order_rzp_001",
        payment_id="pay_rzp_001",
        signature=valid_pay_sig,
    )
    assert not gw.verify_payment_signature(
        order_id="order_rzp_001",
        payment_id="pay_rzp_001",
        signature="wrong",
    )

    body = b'{"event":"payment.captured"}'
    valid_wh_sig = hmac.new(b"wh_secret", body, hashlib.sha256).hexdigest()
    assert gw.verify_webhook_signature(body, valid_wh_sig)
    assert not gw.verify_webhook_signature(body, "wrong")
