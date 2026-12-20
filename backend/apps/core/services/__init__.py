from django.core.cache import cache
from django.db import connection


def check_system_health() -> dict[str, str]:
    """Verify database and cache connectivity for readiness checks."""
    db_status = "ok"
    cache_status = "ok"

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        db_status = "error"

    try:
        cache.set("healthcheck:ping", "pong", timeout=5)
        if cache.get("healthcheck:ping") != "pong":
            cache_status = "error"
    except Exception:
        cache_status = "error"

    overall = "ok" if db_status == "ok" and cache_status == "ok" else "degraded"
    return {
        "status": overall,
        "database": db_status,
        "cache": cache_status,
        "version": "1.0.0",
    }
