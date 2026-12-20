from django.conf import settings

from .base import BasePaymentGateway, PaymentOrder
from .mock import MockPaymentGateway
from .razorpay_gateway import RazorpayPaymentGateway


def get_payment_gateway() -> BasePaymentGateway:
    """Resolve the configured payment gateway adapter."""
    provider_name = getattr(settings, "PAYMENT_PROVIDER", "mock").lower()
    if provider_name == "razorpay":
        return RazorpayPaymentGateway(
            key_id=getattr(settings, "RAZORPAY_KEY_ID", ""),
            key_secret=getattr(settings, "RAZORPAY_KEY_SECRET", ""),
            webhook_secret=getattr(settings, "RAZORPAY_WEBHOOK_SECRET", ""),
        )
    return MockPaymentGateway()


__all__ = [
    "BasePaymentGateway",
    "MockPaymentGateway",
    "PaymentOrder",
    "RazorpayPaymentGateway",
    "get_payment_gateway",
]
