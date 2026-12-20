# TripPulse — Architecture Overview

## Modular Monolith Domains (`backend/apps/`)

- **Core (`core`)**: Base UUID/tenant-scoped models, `SystemConfiguration`, and `/api/v1/health/` readiness probe.
- **Accounts (`accounts`)**: Custom `User` (Argon2 hashing, `is_super_admin`), JWT auth + token blacklist, email verification, and password reset.
- **Organizations (`organizations`)**: Multi-tenant isolation (`Organization`, `Role`, `OrganizationMembership`, `Invitation`), RBAC permissions (`HasOrganizationPermission`), and suspension enforcement.
- **Hotels (`hotels`)**: `HotelProfile`, `HotelRoomCategory`, `HotelKeyword`, `HotelSearchConfiguration`, and provider-abstracted geocoding (`mock`, `nominatim`).
- **Sources & Search (`sources`, `search`)**: Authorized `SEARCH_API` (`mock`, `serper`, `google_cse`) and `SOCIAL_API` (`mock_social`, `youtube`) discovery, dynamic corridor/city/date query builder, URL canonicalization/hashing, idempotent `SearchJob`, and Celery Beat scheduled execution.
- **Advertisements & Contacts (`advertisements`, `contacts`)**: Polite HTML + robots.txt collection or API-fetched social post preservation, immutable `AdvertisementVersion`, and E.164 `phonenumbers` contact deduplication.
- **Travel Intelligence (`travel_intelligence`)**: Prompt-injection-resistant structured LLM extraction (`Pydantic`), multi-version `ExtractionRun`, and verbatim substring/fuzzy `ExtractedFieldEvidence` verification.
- **Route, Date & Overnight Intelligence (`route_intelligence`)**: Deterministic city alias resolution (`CityAlias` Hindi/English variants), corridor plausibility, partial/overlapping date matching, and strict evidence-backed `CONFIRMED_OVERNIGHT` classification.
- **Lead Scoring, Leads & CRM (`lead_scoring`, `leads`, `crm`)**: Database-driven scoring weights (`LeadScoringConfig`), explainable `LeadScoreReason` rows, cross-source duplicate clustering (`DuplicateGroup`), assignment, outreach activities, and booking revenue tracking.
- **Reports, Subscriptions, Audit, Notifications & Super Admin (`reports`, `subscriptions`, `audit`, `notifications`, `analytics`)**: Async `.xlsx` exports, DB-driven plan limits (`STARTER`, `PROFESSIONAL`, `ENTERPRISE`), Razorpay billing abstraction, immutable `AuditLog`, high-priority lead `Notification`, and `/api/v1/super-admin/*` platform controls.

## Celery Queues

- `search`: `execute_search_job_task`, `dispatch_scheduled_searches_task`
- `collection`: `collect_search_result_task`
- `extraction`: `extract_advertisement_version_task`
- `intelligence`: `generate_leads_for_extraction_run_task`
- `reporting`: `generate_excel_export_task`
