# TripPulse — Production Deployment & Operations Guide

## 1. Required Environment Secrets (`.env`)

Set the following before starting `docker-compose.prod.yml`:

- `DJANGO_SETTINGS_MODULE=config.settings.production`
- `SECRET_KEY`: cryptographically random string (`>= 32` chars). Startup fails fast if unset or insecure.
- `ALLOWED_HOSTS`: comma-separated trusted hostnames (never `*`).
- `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST=postgres`
- `REDIS_URL`, `CELERY_BROKER_URL`, `CELERY_RESULT_BACKEND`
- **AI Extraction**: `AI_PROVIDER=openai`, `OPENAI_API_KEY`, `OPENAI_MODEL=gpt-4o-mini`
- **Web & Social Discovery**:
  - `SEARCH_PROVIDER=serper` (`SERPER_API_KEY`) or `SEARCH_PROVIDER=google_cse` (`GOOGLE_CSE_API_KEY`, `GOOGLE_CSE_CX`)
  - `YOUTUBE_API_KEY` (and enable `youtube_social` via Super Admin `/api/v1/super-admin/sources/`)
- **Geocoding**: `GEOCODING_PROVIDER=nominatim`
- **Payments (India)**: `PAYMENT_PROVIDER=razorpay`, `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`
- **Monitoring**: `SENTRY_DSN`, `LOG_LEVEL=INFO`
- **TLS / Proxy**: `SECURE_SSL_REDIRECT=True` (set `False` only if terminating HTTP on an internal test network before adding HTTPS).

## 2. Production Stack Launch

```bash
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml exec backend python backend/manage.py createsuperuser
```

Services started:
- `nginx`: port `80` reverse proxy (`/api/`, `/admin/`, `/static/` -> Gunicorn backend; `/` -> Streamlit)
- `backend`: non-root Gunicorn (`4 workers`, `2 threads`, `/api/v1/health/` check)
- `celery_worker`: dedicated queues (`default,search,collection,extraction,intelligence,reporting`)
- `celery_beat`: `DatabaseScheduler` driving recurring hotel discovery
- `postgres`: PostgreSQL 16 + `/backups` volume
- `redis`: Redis 7 cache & broker
- `streamlit`: dashboard UI

## 3. Automated PostgreSQL Backups & Restore

Create a backup manually or schedule via host cron/systemd timer:

```bash
docker compose -f docker-compose.prod.yml exec -T postgres bash /backups/../infrastructure/scripts/backup_postgres.sh
```

Or mount `infrastructure/scripts/backup_postgres.sh` and run:

```bash
BACKUP_DIR=/backups RETENTION_DAYS=14 bash infrastructure/scripts/backup_postgres.sh
```

Restore from dump:

```bash
bash infrastructure/scripts/restore_postgres.sh /backups/trippulse_YYYYMMDD_HHMMSS.dump
```
