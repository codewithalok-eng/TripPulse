from django.conf import settings

from .base import BaseGeocodingProvider, GeocodingResult
from .mock import MockGeocodingProvider
from .nominatim import NominatimGeocodingProvider


def get_geocoding_provider() -> BaseGeocodingProvider:
    """Resolve the configured geocoding provider."""
    provider_name = getattr(settings, "GEOCODING_PROVIDER", "mock").lower()
    if provider_name == "nominatim":
        user_agent = getattr(settings, "NOMINATIM_USER_AGENT", "trippulse/1.0")
        return NominatimGeocodingProvider(user_agent=user_agent)
    return MockGeocodingProvider()


__all__ = [
    "BaseGeocodingProvider",
    "GeocodingResult",
    "MockGeocodingProvider",
    "NominatimGeocodingProvider",
    "get_geocoding_provider",
]
