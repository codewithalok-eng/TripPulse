from decimal import Decimal

from .base import BaseGeocodingProvider, GeocodingResult


class MockGeocodingProvider(BaseGeocodingProvider):
    """Deterministic geocoding adapter for offline development and tests."""

    provider_code = "mock"

    def geocode_address(self, address_query: str) -> GeocodingResult | None:
        if "lucknow" in address_query.lower():
            return GeocodingResult(
                formatted_address="Near Charbagh Railway Station, Lucknow, Uttar Pradesh 226004, India",
                city="Lucknow",
                state="Uttar Pradesh",
                country="India",
                pin_code="226004",
                latitude=Decimal("26.831700"),
                longitude=Decimal("80.921900"),
            )
        return None
