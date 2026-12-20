from .base import *  # noqa: F403
from .env import BASE_DIR, env

DEBUG = True

if env.DEV_USE_SQLITE:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "dev_demo.sqlite3",
        }
    }

if env.DEV_USE_SQLITE or env.DEV_NO_REDIS:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "dev-demo-cache",
        }
    }
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_EAGER_PROPAGATES = True

LOGGING["handlers"]["console"]["formatter"] = "simple"  # noqa: F405
