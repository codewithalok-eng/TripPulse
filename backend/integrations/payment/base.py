from abc import ABC, abstractmethod
from decimal import Decimal

from pydantic import BaseModel


class PaymentOrder(BaseModel):
    """Provider-agnostic payment order representation."""

    gateway_order_id: str
    amount: Decimal
    currency: str = "INR"
    status: str = "created"


class BasePaymentGateway(ABC):
    """Interface for subscription payment gateways (e.g. Razorpay)."""

    provider_code: str

    @abstractmethod
    def create_order(
        self,
        *,
        amount: Decimal,
        currency: str = "INR",
        receipt: str,
    ) -> PaymentOrder:
        """Create a checkout order for a subscription."""

    @abstractmethod
    def verify_payment_signature(
        self,
        *,
        order_id: str,
        payment_id: str,
        signature: str,
    ) -> bool:
        """Verify checkout payment callback signature."""

    @abstractmethod
    def verify_webhook_signature(self, payload: bytes, signature: str) -> bool:
        """Verify cryptographic webhook authenticity."""
