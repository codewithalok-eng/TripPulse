from decimal import Decimal

import httpx

from integrations.base import TransientProviderError

from .base import BaseGeocodingProvider, GeocodingResult


class NominatimGeocodingProvider(BaseGeocodingProvider):
    """OpenStreetMap Nominatim geocoding provider over httpx (no coordinate fabrication)."""

    provider_code = "nominatim"
    endpoint = "https://nominatim.openstreetmap.org/search"

    def __init__(self, user_agent: str = "trippulse/1.0", timeout: float = 5.0) -> None:
        self.user_agent = user_agent
        self.timeout = timeout

    def geocode_address(self, address_query: str) -> GeocodingResult | None:
        query = address_query.strip()
        if not query:
            return None

        try:
            response = httpx.get(
                self.endpoint,
                params={"q": query, "format": "jsonv2", "addressdetails": 1, "limit": 1},
                headers={"User-Agent": self.user_agent},
                timeout=self.timeout,
            )
            response.raise_for_status()
        except httpx.HTTPError as exc:
            raise TransientProviderError(f"Geocoding lookup failed: {exc}") from exc

        results = response.json()
        if not results:
            return None

        top = results[0]
        address = top.get("address") or {}
        city = (
            address.get("city")
            or address.get("town")
            or address.get("village")
            or address.get("state_district")
            or ""
        )
        return GeocodingResult(
            formatted_address=str(top.get("display_name") or query),
            city=str(city),
            state=str(address.get("state") or ""),
            country=str(address.get("country") or ""),
            pin_code=str(address.get("postcode") or ""),
            latitude=Decimal(str(round(float(top["lat"]), 6))),
            longitude=Decimal(str(round(float(top["lon"]), 6))),
        )
