from django.conf import settings

from .base import BaseSocialProvider, RawSocialPost
from .mock import MockSocialProvider
from .youtube import YouTubeSocialProvider


def get_social_provider(provider_key: str | None = None) -> BaseSocialProvider:
    """Resolve the requested or configured authorized social/video API provider."""
    key = (provider_key or "mock_social").lower()
    if key == "youtube":
        return YouTubeSocialProvider(api_key=getattr(settings, "YOUTUBE_API_KEY", ""))
    return MockSocialProvider()


__all__ = [
    "BaseSocialProvider",
    "MockSocialProvider",
    "RawSocialPost",
    "YouTubeSocialProvider",
    "get_social_provider",
]
