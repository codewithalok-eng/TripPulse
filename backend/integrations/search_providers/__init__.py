from django.conf import settings

from .base import BaseSearchProvider, RawSearchHit
from .google_cse import GoogleCustomSearchProvider
from .mock import MockSearchProvider
from .serper import SerperSearchProvider


def get_search_provider(provider_key: str | None = None) -> BaseSearchProvider:
    """Resolve the requested or configured search provider adapter."""
    key = (provider_key or getattr(settings, "SEARCH_PROVIDER", "mock")).lower()
    if key == "serper":
        return SerperSearchProvider(api_key=getattr(settings, "SERPER_API_KEY", ""))
    if key == "google_cse":
        return GoogleCustomSearchProvider(
            api_key=getattr(settings, "GOOGLE_CSE_API_KEY", ""),
            cx=getattr(settings, "GOOGLE_CSE_CX", ""),
        )
    return MockSearchProvider()


__all__ = [
    "BaseSearchProvider",
    "GoogleCustomSearchProvider",
    "MockSearchProvider",
    "RawSearchHit",
    "SerperSearchProvider",
    "get_search_provider",
]
