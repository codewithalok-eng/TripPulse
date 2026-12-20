import hashlib
import hmac
from decimal import Decimal

import httpx

from integrations.base import PermanentProviderError, TransientProviderError

from .base import BasePaymentGateway, PaymentOrder


class RazorpayPaymentGateway(BasePaymentGateway):
    """Razorpay payment gateway integration over httpx for Indian B2B SaaS customers."""

    provider_code = "razorpay"
    orders_endpoint = "https://api.razorpay.com/v1/orders"

    def __init__(
        self,
        *,
        key_id: str,
        key_secret: str,
        webhook_secret: str = "",
        timeout: float = 10.0,
    ) -> None:
        if not key_id or not key_secret:
            raise PermanentProviderError(
                "RAZORPAY_KEY_ID and RAZORPAY_KEY_SECRET are required for RazorpayPaymentGateway."
            )
        self.key_id = key_id
        self.key_secret = key_secret
        self.webhook_secret = webhook_secret
        self.timeout = timeout

    def create_order(
        self,
        *,
        amount: Decimal,
        currency: str = "INR",
        receipt: str,
    ) -> PaymentOrder:
        amount_paise = int((amount * Decimal("100")).quantize(Decimal("1")))
        try:
            response = httpx.post(
                self.orders_endpoint,
                auth=(self.key_id, self.key_secret),
                json={
                    "amount": amount_paise,
                    "currency": currency,
                    "receipt": receipt[:40],
                    "payment_capture": 1,
                },
                timeout=self.timeout,
            )
            if response.status_code in {400, 401, 403}:
                raise PermanentProviderError(
                    f"Razorpay rejected order ({response.status_code}): {response.text}"
                )
            if response.status_code == 429 or response.status_code >= 500:
                raise TransientProviderError(f"Razorpay transient error: {response.status_code}")
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"Razorpay order creation failed: {exc}") from exc

        order = response.json()
        return PaymentOrder(
            gateway_order_id=str(order["id"]),
            amount=amount,
            currency=str(order.get("currency", currency)),
            status=str(order.get("status", "created")),
        )

    def verify_payment_signature(
        self,
        *,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> bool:
        message = f"{order_id}|{payment_id}".encode()
        expected = hmac.new(
            self.key_secret.encode("utf-8"),
            message,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)

    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        if not self.webhook_secret or not signature:
            return False
        expected = hmac.new(
            self.webhook_secret.encode("utf-8"),
            payload,
            hashlib.sha256,
        ).hexdigest()
        return hmac.compare_digest(expected, signature)
