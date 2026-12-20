from abc import ABC, abstractmethod
from decimal import Decimal

from pydantic import BaseModel


class GeocodingResult(BaseModel):
    """Verified address coordinates from an authorized geocoding provider."""

    formatted_address: str
    city: str
    state: str
    country: str
    pin_code: str = ""
    latitude: Decimal
    longitude: Decimal


class BaseGeocodingProvider(ABC):
    """Interface for address search and geocoding providers."""

    provider_code: str

    @abstractmethod
    def geocode_address(self, address_query: str) -> GeocodingResult | None:
        """Resolve an address query to verified coordinates, or None if not found."""
