def validate_production_security(
    *,
    secret_key: str,
    allowed_hosts: list[str],
) -> None:
    """Fail fast if insecure default secrets or wildcard hosts are used in production."""
    if not secret_key or secret_key == "dev-insecure-change-me-in-production" or len(secret_key) < 32:
        raise RuntimeError(
            "SECRET_KEY must be set to a cryptographically strong value (>= 32 chars) in production."
        )
    if not allowed_hosts or "*" in allowed_hosts:
        raise RuntimeError(
            "ALLOWED_HOSTS must explicitly list trusted hostnames (not '*') in production."
        )
