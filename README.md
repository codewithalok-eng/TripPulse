# TripPulse — AI-Powered Hotel Lead Intelligence & Business Development SaaS Platform

Multi-tenant B2B SaaS platform built with **Django 5.2 LTS**, **Django REST Framework**, **PostgreSQL**, **Celery/Redis**, **OpenAI Structured Outputs (Pydantic)**, and an interactive **Streamlit** frontend with a guided Website Tour.

## Architecture & Discovery Sources

- **Modular Monolith** under `backend/apps/` (`core`, `accounts`, `organizations`, `hotels`, `subscriptions`, `sources`, `search`, `advertisements`, `contacts`, `travel_intelligence`, `route_intelligence`, `lead_scoring`, `leads`, `crm`, `reports`, `notifications`, `audit`, `analytics`).
- **Authorized Web & Social Providers** under `backend/integrations/`:
  - **Web Search**: `SerperSearchProvider` (`serper`), `GoogleCustomSearchProvider` (`google_cse`), `MockSearchProvider` (`mock`)
  - **Social & Video**: `YouTubeSocialProvider` (`youtube` via YouTube Data API v3), `MockSocialProvider` (`mock_social`)
  - **AI Extraction**: `OpenAIProvider` (`openai`), `MockAIProvider` (`mock`)
  - **Geocoding & Payments**: `NominatimGeocodingProvider`, `RazorpayPaymentGateway`
- **API Version**: `/api/v1/` with OpenAPI Swagger docs at `/api/v1/docs/`.

## Interactive Website Tour (Frontend)

The Streamlit dashboard (`http://localhost:8501`) includes a built-in **Website Tour**:
- **Before Sign-In**: Open the **"Website Tour (How It Works)"** tab on the landing screen to step through all 6 workflow stages (Web & Social discovery -> Grounded AI extraction -> Route/Overnight classification -> Scoring -> CRM -> Excel export & Billing) with the Hotel Nexus (Lucknow) example.
- **After Sign-In**: A floating **Guided Website Tour** banner walks you step-by-step across the live workspace screens (`Previous` / `Open Screen` / `Next Step` / `Close Tour`), and you can relaunch it anytime from **"Start Website Tour"** or the **"Website Tour"** sidebar page.

## Run Locally Without Docker (`uv` + SQLite Demo Mode)

```powershell
uv sync --all-groups

$env:DJANGO_SETTINGS_MODULE = "config.settings.development"
$env:DEV_USE_SQLITE = "true"

uv run python backend/manage.py migrate
uv run python backend/manage.py seed_demo_data

# Terminal 1: Django REST API
uv run python backend/manage.py runserver 0.0.0.0:8000

# Terminal 2: Streamlit Frontend
uv run streamlit run frontend/streamlit_app/app.py --server.port 8501
```

**Local Demo Accounts** (seeded only when `DEBUG=True` via `seed_demo_data`):
- **Nexus Hospitality Owner (Hotel Nexus Lucknow & Varanasi)**: `owner@nexushospitality.demo` / `DemoPass!2026`
- **Hotel Nexus Sales Executive**: `sales@nexushospitality.demo` / `DemoPass!2026`
- **Awadh Heritage Stays Owner (Awadh Palace Inn)**: `owner@awadhstays.demo` / `DemoPass!2026`
- **TripPulse SaaS Super Admin**: `admin@trippulse.demo` / `DemoPass!2026`

## Quick Start (Docker Compose — Development)

```powershell
Copy-Item .env.example .env
docker compose up --build -d
docker compose exec backend python backend/manage.py createsuperuser
```

- **Streamlit Dashboard**: `http://localhost:8501`
- **API Docs (Swagger)**: `http://localhost:8000/api/v1/docs/`
- **Health Check**: `http://localhost:8000/api/v1/health/`
- **Django Admin**: `http://localhost:8000/admin/`

## Production Stack

See [docs/deployment/production_guide.md](docs/deployment/production_guide.md) and [docs/architecture/overview.md](docs/architecture/overview.md):

```bash
docker compose -f docker-compose.prod.yml up --build -d
```

## Automated Tests & Linting

```powershell
$env:DJANGO_SETTINGS_MODULE = "config.settings.testing"
$env:TEST_USE_SQLITE = "true"
uv run python backend/manage.py makemigrations --check --dry-run
uv run python backend/manage.py check
uv run pytest
uv run ruff check backend frontend
```
