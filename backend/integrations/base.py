class IntegrationError(Exception):
    """Base exception for external provider integration failures."""


class TransientProviderError(IntegrationError):
    """Retryable transient error (timeout, rate limit, 5xx)."""


class PermanentProviderError(IntegrationError):
    """Non-retryable provider error (invalid credentials, malformed request)."""
