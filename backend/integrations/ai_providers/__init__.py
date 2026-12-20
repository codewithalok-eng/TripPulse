from django.conf import settings

from .base import AIExtractionResponse, BaseAIProvider
from .mock import MockAIProvider
from .openai_provider import OpenAIProvider


def get_ai_provider() -> BaseAIProvider:
    """Resolve the configured structured-output AI provider."""
    provider_name = getattr(settings, "AI_PROVIDER", "mock").lower()
    if provider_name == "openai":
        return OpenAIProvider(
            api_key=getattr(settings, "OPENAI_API_KEY", ""),
            default_model=getattr(settings, "OPENAI_MODEL", "gpt-4o-mini"),
        )
    return MockAIProvider()


__all__ = [
    "AIExtractionResponse",
    "BaseAIProvider",
    "MockAIProvider",
    "OpenAIProvider",
    "get_ai_provider",
]
