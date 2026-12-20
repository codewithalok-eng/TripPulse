from .base import *  # noqa: F403
from .env import BASE_DIR, env

DEBUG = False
SECRET_KEY = "test-only-secret-key-not-for-production"

if env.TEST_USE_SQLITE:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "test_db.sqlite3",
        }
    }

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "test-cache",
    }
}

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.MD5PasswordHasher",
]

EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

AI_PROVIDER = "mock"
SEARCH_PROVIDER = "mock"
GEOCODING_PROVIDER = "mock"
PAYMENT_PROVIDER = "mock"
