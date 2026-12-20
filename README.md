# TripPulse — AI-Powered Hotel Lead Intelligence & Business Development SaaS

**TripPulse** is a multi-tenant B2B SaaS platform built with **Django 5.2 LTS**, **Django REST Framework**, **PostgreSQL 16** (with **Flyway `flyway_schema_history`** + `django_migrations`), **Celery & Redis**, **OpenAI Structured Outputs (Pydantic)**, and an interactive role-based **Streamlit** dashboard with a built-in **Website Tour**.

It helps independent hotels and hospitality chains discover group travel & tour packages across **websites and social platforms** before groups book elsewhere—separating confirmed overnight accommodation needs from transit-only pass-through mentions using grounded verbatim evidence.

---

## Documentation Index

- **Architecture & Data-Fetching Flow** (Websites, YouTube, Instagram/Facebook & Image Ads): [`docs/architecture/overview.md`](docs/architecture/overview.md)
- **Role Scopes, Onboarding Roadmap & Screen Wireframes**: [`docs/architecture/wireframes.md`](docs/architecture/wireframes.md)
- **Production Deployment, TLS/Nginx & Backup Guide**: [`docs/deployment/production_guide.md`](docs/deployment/production_guide.md)

---

## Key Capabilities & Tech Stack

- **Backend & Multi-Tenancy**: Django 5.2 LTS Modular Monolith (`backend/apps/`) with custom Argon2 `User`, SimpleJWT + blacklist, strict `X-Organization-ID` tenant isolation, RBAC (`ORG_OWNER`, `ORG_ADMIN`, `HOTEL_MANAGER`, `HOTEL_SALES_EXEC`), and `SUPER_ADMIN` console.
- **Database & Migrations**: PostgreSQL 16 (`trippulse`) with Django Migrations (`django_migrations`) + Flyway SQL tracking (`flyway_schema_history` + `vw_hotel_lead_pipeline_summary` via `infrastructure/flyway/` & `manage.py sync_flyway_history`).
- **Authorized Web & Social Discovery** (`backend/integrations/`):
  - **Web Search**: `SerperSearchProvider` (`serper`), `GoogleCustomSearchProvider` (`google_cse`), `MockSearchProvider` (`mock`), polite `robots.txt` page fetcher (`HttpxPageFetcher`)
  - **Social & Video**: `YouTubeSocialProvider` (`youtube` via YouTube Data API v3), `MockSocialProvider` (`mock_social`)
  - **AI & Intelligence**: `OpenAIProvider` (`openai` Structured Outputs via Pydantic), `MockAIProvider` (`mock`), RapidFuzz evidence verification, `phonenumbers` E.164 normalization, English/Hindi city aliases, configurable 0–100 lead scoring
  - **Geocoding & Billing**: `NominatimGeocodingProvider` (OpenStreetMap), `RazorpayPaymentGateway` (India INR)
  - **Open-Source Self-Hosted Alternatives**: Swap OpenAI for **Ollama/vLLM**, Serper/Google CSE for **SearXNG**, YouTube API for **Invidious/Piped**, and Sentry Cloud for **GlitchTip** via provider adapters.
- **Role-Based Frontend & Website Tour**: Streamlit MVP (`frontend/streamlit_app/`) showing **`Logged in as: <Role>`** with role-tailored screens (`Super Admin`, `Overview`, `Qualified Leads`, `CRM Performance`, `Search Discovery`, `Hotels & Config`, `Billing & Plan`, `Team & Invites`, and pre/post-login **Website Tour**).

---

## Local Setup With PostgreSQL 16 + DBeaver (Git Bash)

1. **Create `.env`** from `.env.example`:
   ```bash
   cp .env.example .env
   ```
   Set your local PostgreSQL settings in `.env`:
   - For **native Windows PostgreSQL 16 without Redis**: set `POSTGRES_HOST=localhost`, `POSTGRES_PASSWORD=<your-pg-password>`, `DEV_USE_SQLITE=False`, `DEV_NO_REDIS=True`, `API_BASE_URL=http://127.0.0.1:8000/api/v1`.
   - For **Docker Postgres + Redis**: start `docker compose up -d postgres redis` and set `DEV_NO_REDIS=False` (`POSTGRES_PASSWORD=postgres`).

2. **Migrate, Sync Flyway History & Load Multi-Tenant Dummy Data**:
   ```bash
   export DJANGO_SETTINGS_MODULE=config.settings.development
   uv sync --all-groups
   uv run python backend/manage.py migrate
   uv run python backend/manage.py sync_flyway_history
   uv run python backend/manage.py seed_demo_data
   ```
   Inspect in **DBeaver** (`localhost:5432`, Database `trippulse`, Username `postgres`) to view all `59` Django tables, **`flyway_schema_history`**, and **`vw_hotel_lead_pipeline_summary`**.

3. **Run Backend & Frontend Locally (2 Git Bash Terminals)**:
   ```bash
   # Terminal 1 — Django REST API
   export DJANGO_SETTINGS_MODULE=config.settings.development
   uv run python backend/manage.py runserver 0.0.0.0:8000
   ```
   ```bash
   # Terminal 2 — Streamlit UI (Role Screens + Website Tour)
   export API_BASE_URL=http://127.0.0.1:8000/api/v1
   export PYTHONPATH=frontend
   uv run streamlit run frontend/streamlit_app/app.py --server.port 8501
   ```

*(Optional SQLite offline mode without PostgreSQL: set `DEV_USE_SQLITE=true`, migrate, run `seed_demo_data`, and inspect `backend/dev_demo.sqlite3` in DBeaver SQLite.)*

---

## Local Demo Accounts (`DEBUG=True` via `seed_demo_data`)

All seeded accounts share password `DemoPass!2026`:

| Role | Email | Workspace & Scope |
| :--- | :--- | :--- |
| **SaaS Super Admin** | `admin@trippulse.demo` | Platform console: all orgs, all hotels, plans, sources, failed jobs, audit logs |
| **Organization Owner** | `owner@nexushospitality.demo` | **Nexus Hospitality**: `Hotel Nexus` (Lucknow) & `Hotel Nexus Kashi` (Varanasi), billing, team invites |
| **Hotel Sales Executive** | `sales@nexushospitality.demo` | Outbound sales desk: qualified leads, contacts, CRM activity & booking updates |
| **Second Org Owner** | `owner@awadhstays.demo` | **Awadh Heritage Stays**: `Awadh Palace Inn` (Ayodhya) — verifies tenant isolation |

---

## Docker Compose & Production Stack

```bash
# Development Docker stack (add `--profile flyway` to run Flyway container)
docker compose up --build -d

# Production stack (Nginx + non-root Gunicorn + Postgres + Redis + Celery + Streamlit)
docker compose -f docker-compose.prod.yml up --build -d
```

- **Streamlit Frontend**: http://127.0.0.1:8501
- **OpenAPI Swagger Docs**: http://127.0.0.1:8000/api/v1/docs/
- **Health Check**: http://127.0.0.1:8000/api/v1/health/
- **Django Admin**: http://127.0.0.1:8000/admin/

---

## Automated Verification & Linting

```bash
export DJANGO_SETTINGS_MODULE=config.settings.testing
export TEST_USE_SQLITE=true
uv run python backend/manage.py makemigrations --check --dry-run
uv run python backend/manage.py check
uv run pytest
uv run ruff check backend frontend
```
