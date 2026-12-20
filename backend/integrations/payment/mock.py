from decimal import Decimal

from .base import BasePaymentGateway, PaymentOrder


class MockPaymentGateway(BasePaymentGateway):
    """Mock payment gateway for local development and tests."""

    provider_code = "mock"

    def create_order(
        self,
        *,
        amount: Decimal,
        currency: str = "INR",
        receipt: str,
    ) -> PaymentOrder:
        return PaymentOrder(
            gateway_order_id=f"order_mock_{receipt}",
            amount=amount,
            currency=currency,
            status="created",
        )

    def verify_payment_signature(
        self,
        *,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> bool:
        return bool(order_id and payment_id and signature == "mock-valid-signature")

    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        return signature == "mock-valid-signature"
