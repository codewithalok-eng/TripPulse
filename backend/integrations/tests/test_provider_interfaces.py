from decimal import Decimal

from pydantic import BaseModel

from integrations.ai_providers import MockAIProvider
from integrations.geocoding import MockGeocodingProvider
from integrations.payment import MockPaymentGateway
from integrations.search_providers import MockSearchProvider


class _SampleRouteExtraction(BaseModel):
    origin: str | None = None
    destination: str | None = None
    group_size: int | None = None
    overnight_in_target_city: str = "UNKNOWN"


def test_mock_search_provider_returns_hotel_nexus_sample():
    provider = MockSearchProvider()
    hits = provider.search("Delhi to Varanasi tour via Lucknow December 2026")

    assert len(hits) == 2
    assert "Lucknow" in hits[0].snippet
    assert hits[0].rank_position == 1


def test_mock_ai_provider_validates_pydantic_schema():
    provider = MockAIProvider(
        canned_payload={
            "origin": "Delhi",
            "destination": "Ayodhya",
            "group_size": 20,
            "overnight_in_target_city": "UNKNOWN",
        }
    )
    result = provider.extract_structured(
        system_prompt="Extract travel info",
        user_content="Group tour from Delhi to Varanasi and Ayodhya...",
        response_schema=_SampleRouteExtraction,
    )

    assert result.parsed.origin == "Delhi"
    assert result.parsed.group_size == 20
    assert result.parsed.overnight_in_target_city == "UNKNOWN"


def test_mock_geocoding_provider_lucknow():
    geocoder = MockGeocodingProvider()
    result = geocoder.geocode_address("Near Charbagh Railway Station, Lucknow")

    assert result is not None
    assert result.city == "Lucknow"
    assert result.state == "Uttar Pradesh"
    assert geocoder.geocode_address("Unknown City") is None


def test_mock_payment_gateway_order_and_webhook():
    gateway = MockPaymentGateway()
    order = gateway.create_order(amount=Decimal("4999.00"), receipt="rcpt_001")

    assert order.gateway_order_id == "order_mock_rcpt_001"
    assert gateway.verify_webhook_signature(b"{}", "mock-valid-signature") is True
    assert gateway.verify_webhook_signature(b"{}", "tampered") is False
