# TripPulse — Architecture & Data-Fetching Flow

TripPulse is an **AI-powered multi-tenant hotel lead intelligence & CRM SaaS platform** built as a **Django 5.2 LTS Modular Monolith** with **PostgreSQL 16**, **Celery + Redis** async queues, **Pydantic-validated LLM Structured Outputs**, **Flyway SQL baseline/view tracking**, and a decoupled **Streamlit** dashboard.

---

## 1. High-Level System Architecture

```mermaid
flowchart TB
    UI["Streamlit UI (Port 8501)<br/>Role-Scoped Screens + Website Tour"] -->|HTTP JSON + JWT + X-Organization-ID| API["Django 5.2 LTS + DRF (/api/v1/)<br/>Gunicorn / Nginx Reverse Proxy"]
    API -->|Sync Reads & Writes| PG["PostgreSQL 16 (trippulse)<br/>django_migrations + flyway_schema_history"]
    API -->|Queue Async Tasks| REDIS["Redis 7 Broker / Cache"]
    BEAT["Celery Beat<br/>DatabaseScheduler"] -->|Periodic Hotel Searches| REDIS
    REDIS --> W1["Celery Worker<br/>search | collection | extraction | intelligence | reporting"]
    W1 --> EXT["Pluggable External Providers<br/>Serper / Google CSE / YouTube / OpenAI / Nominatim / Razorpay"]
    W1 --> PG
```

### Modular Monolith Boundaries (`backend/apps/`)

Each app owns its `models.py`, `selectors/` (read queries), `services/` (atomic business writes), `serializers.py`, `views.py`, `urls.py`, `tasks.py`, and `tests/`:

| Domain Group | Django Apps | Core Responsibility |
| :--- | :--- | :--- |
| **Platform Core** | `core`, `audit`, `notifications` | Base UUID/`TenantScopedModel`, `SystemConfiguration`, `/api/v1/health/`, `sync_flyway_history`, immutable `AuditLog`, high-priority lead `Notification` alerts |
| **Identity & Multi-Tenancy** | `accounts`, `organizations`, `subscriptions` | Custom `User` (Argon2 + JWT blacklist + email verify), `Organization`, `Role`, `OrganizationMembership`, `Invitation`, DB-driven plans (`FREE`, `STARTER`, `PROFESSIONAL`, `ENTERPRISE`), `UsageRecord`, `RazorpayPaymentGateway` |
| **Hotel Configuration** | `hotels` | `HotelProfile`, `HotelRoomCategory`, `HotelKeyword`, `HotelSearchConfiguration` (target dates, group sizes, nearby cities, cron schedule), geocoding (`NominatimGeocodingProvider`, `MockGeocodingProvider`) |
| **Discovery & Collection** | `sources`, `search`, `advertisements`, `contacts` | Authorized `Source` registry (`SEARCH_API`, `SOCIAL_API`), dynamic corridor/city/date query builder, URL canonicalization + SHA-256 deduplication, `robots.txt`-compliant collection, immutable `AdvertisementVersion`, E.164 `phonenumbers` contact deduplication |
| **AI & Lead Intelligence** | `travel_intelligence`, `route_intelligence`, `lead_scoring`, `leads` | Prompt-injection-resistant structured LLM extraction (`Pydantic`), verbatim `ExtractedFieldEvidence` verification, English/Hindi `CityAlias` matching, `EXPLICIT_STOP` vs `EXPLICITLY_TRAVEL_THROUGH`, `CONFIRMED_OVERNIGHT` vs `UNKNOWN`, configurable 0–100 scoring, `DuplicateGroup` clustering |
| **Sales CRM & Analytics** | `crm`, `reports`, `analytics` | `LeadAssignment`, `LeadActivity`, booking value tracking, formula-safe `.xlsx` exports (`openpyxl`), tenant KPIs, `/api/v1/super-admin/*` platform console |

---

## 2. How User Requests & Data Fetching Work End-to-End

When a hotel manager or owner triggers discovery in Streamlit (**Search Discovery → Run Discovery Search Now**) or Celery Beat fires a scheduled search:

```text
[1] HTTP Request (Streamlit -> Django API)
    POST /api/v1/search-jobs/
    Headers: Authorization: Bearer <JWT>, X-Organization-ID: <org_uuid>
    Body:    { "hotel_id": "...", "source_codes": ["mock_search", "mock_social"], "max_queries": 5 }
       |
       v
[2] Auth, Tenant & Quota Gate (views.py + permissions.py + search/services)
    - HasOrganizationPermission("search.manage") verifies membership & role
    - Quota check consumes 1 search unit against organization's SubscriptionPlan limit
    - generate_queries_for_hotel() builds deduplicated queries from HotelProfile + config + keywords:
      e.g., "Lucknow group tour package December 2026", "Ayodhya tour via Lucknow December 2026"
    - Persists SearchJob + SearchQuery rows -> transaction.on_commit queues execute_search_job_task
       |
       v
[3] Source Dispatch (search queue -> _fetch_hits_for_source)
    - If source.source_type == SEARCH_API -> get_search_provider(provider_key).search(...)
    - If source.source_type == SOCIAL_API -> get_social_provider(provider_key).fetch_public_posts(...)
    - Canonicalizes URLs (strips utm_*/fbclid/gclid), hashes SHA-256, saves unique SearchResult rows
    - Queues collect_search_result_task per unique SearchResult
       |
       v
[4] Content Collection (collection queue -> collect_for_search_result)
    - If SEARCH_API / web page: HttpxPageFetcher checks /robots.txt (cached 1h), fetches HTML,
      strips scripts/nav/footer via BeautifulSoup + lxml
    - If SOCIAL_API with full_post_text: ingests official API post/video text directly (prefetched_body)
    - Computes content_hash -> creates immutable AdvertisementVersion only when content is new/changed
    - Queues extract_advertisement_version_task
       |
       v
[5] Prompt-Safe AI Extraction (extraction queue -> extract_advertisement_version)
    - Wraps text inside <untrusted_advertisement>...</untrusted_advertisement> with anti-injection rules
    - Calls OpenAIProvider (or MockAIProvider) enforcing TravelAdExtractionSchema (Pydantic)
    - Deterministically verifies every LLM quote against raw_content (exact + RapidFuzz >= 88%)
    - Persists TripPackage, ItineraryDay, ItineraryNight, ExtractedFieldEvidence, & E.164 Contacts
    - Queues generate_leads_for_extraction_run_task
       |
       v
[6] Route, Date, Overnight Intelligence & Scoring (intelligence queue)
    - Resolves city aliases (English/Hindi spelling variants) & corridor plausibility
    - Strictly separates EXPLICITLY_TRAVEL_THROUGH (overnight=UNKNOWN) from CONFIRMED_OVERNIGHT
    - Scores 0–100 using DB-configurable LeadScoringConfig weights -> creates LeadMatch + LeadScoreReason
    - Clusters cross-source duplicates (DuplicateGroup) & fires Notification for HIGH_PRIORITY leads
```

---

## 3. Fetching From Different Sources (Websites, YouTube, Instagram, Facebook & Image Ads)

TripPulse separates **authorized discovery interfaces** from core lead intelligence under [`backend/integrations/`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/__init__.py) and strictly **never bypasses logins, CAPTCHAs, or `robots.txt`**.

### A. Websites (`SEARCH_API`)
- **Implemented Adapters**: [`SerperSearchProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/search_providers/serper.py), [`GoogleCustomSearchProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/search_providers/google_cse.py), and [`MockSearchProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/search_providers/mock.py).
- **Flow**: Search API returns organic travel agency / directory / blog URLs → `HttpxPageFetcher` fetches `/robots.txt` → if allowed, downloads HTML (`200 OK`) → extracts clean itinerary & contact text.

### B. YouTube (`SOCIAL_API`)
- **Implemented Adapter**: [`YouTubeSocialProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/social_providers/youtube.py) (uses official **YouTube Data API v3** `search.list` + `videos.list`).
- **Why 2 API calls**: `search.list` truncates descriptions; `videos.list` retrieves the **full untruncated video description** (where tour operators publish day-wise itineraries, WhatsApp numbers, and booking links), channel profile URL, and publish timestamp—stored in `SearchResult.raw_metadata["full_post_text"]` so collection preserves it cleanly without fragile YouTube HTML scraping.

### C. Instagram & Facebook (Public Group / Page Posts)
- **Current Implementation**:
  - Offline development & E2E tests use [`MockSocialProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/social_providers/mock.py) (includes realistic Facebook group tour announcements alongside YouTube posts).
  - In live mode (`SEARCH_PROVIDER=serper` or `google_cse`), public Facebook Pages/Groups and public Instagram posts/Reels indexed by Google can be discovered through authorized search queries (e.g., `site:facebook.com "Lucknow group tour" December 2026` or `site:instagram.com "Ayodhya tour via Lucknow"`), capturing the indexed title, URL, and snippet without scraping behind login walls.
  - Direct **Meta Graph API** / **Instagram Graph API** ingestion requires adding a `MetaSocialProvider(BaseSocialProvider)` using an approved Meta Business app token (not yet implemented in code; [`BaseSocialProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/social_providers/base.py) is the ready interface for it).

### D. Example: What If a Traveller / Agency Posts an **Image Ad or Flyer** (Instagram Poster / Facebook JPEG)?
Suppose a travel agency uploads a flyer image (*"25 Pax Delhi–Lucknow–Ayodhya Tour, 2 Nights Charbagh Stay, Call +91-9839001122"*) with little or no text in the post caption:
1. **Current Behavior (Honest Limitation)**:
   - Currently, `parse_advertisement_html` and [`OpenAIProvider`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/backend/integrations/ai_providers/openai_provider.py) process **text only** (`AdvertisementVersion.raw_content`). If all route/date/phone details live inside the image pixels and not the caption or alt-text, current extraction leaves those fields `null` / `UNKNOWN` rather than guessing.
2. **Planned Extension Architecture (Clean Drop-In)**:
   - **Capture media URLs**: Record permitted public `og:image` / `media_url` / thumbnail URLs inside `SearchResult.raw_metadata` & `AdvertisementVersion.metadata`.
   - **OCR / Vision Transcription Step** (inside `collection` or `extraction`): Run either **OpenAI Vision (`gpt-4o-mini` multimodal `image_url`)** or open-source **Tesseract / PaddleOCR** to transcribe poster text and append `[Poster Image OCR Text]` to `AdvertisementVersion.raw_content`.
   - **Unchanged Intelligence Pipeline**: Once transcribed into `raw_content`, the exact same Pydantic extraction, `ExtractedFieldEvidence` grounding, E.164 phone normalization, overnight stay classification, and 0–100 scoring run automatically without changing downstream business logic.

---

## 4. Database & Migration Architecture

- **Primary Database**: PostgreSQL 16 (`trippulse`), 59 relational tables managed by Django ORM & `django_migrations`.
- **Flyway Compatibility**: [`infrastructure/flyway/`](file:///c:/Dev/Workspace/Projects/AI/AI-Powered%20Hotel%20Lead%20Intelligence%20Saas%20Plantform/infrastructure/flyway/conf/flyway.conf) + `manage.py sync_flyway_history` maintain **`flyway_schema_history`** (`V1` baseline + `V2` `vw_hotel_lead_pipeline_summary` analytics view) cleanly alongside Django migrations.
- **Tenant Data Model**: `Advertisement`, `AdvertisementVersion`, `TripPackage`, and `Contact` are shared public source entities; `HotelProfile`, `SearchJob`, `LeadMatch`, `LeadScoreReason`, `LeadActivity`, `Notification`, and `Subscription` are strictly tenant-isolated via `organization_id`.

