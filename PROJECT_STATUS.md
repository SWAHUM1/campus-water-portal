# Project Status

- Project: Campus Water Body and Drainage Health Log Portal
- Current phase: **Phase 9 complete; Phase 10 deployment tooling in progress**
- Last updated: 2026-12-08
- Session note: Phase 9 is complete (ticket/maintenance/admin UI, trusted-proxy handling, CORS/header tightening, authorization matrix tests, accessibility pass, dependency audit) and now includes a Redis-backed shared rate limiter with multi-worker startup. Phase 10 adds a frontend nginx image and Compose service, a CI workflow, a Postman collection, a Locust load test, deployment/backup runbooks, and synthetic demo data. Pillow was upgraded to 13.0.0 to clear CVEs. A local demo photo classifier (EfficientNet-B0 on 62 noisy web images) and a published binary blockage ONNX model now load in Compose; they are demo-only and not campus-validated. Public demo: `https://campus-water-portal.vercel.app` (Vercel frontend, Railway backend and nginx gateway). Real campus data, a LightGBM artifact, campus metrics, live SMTP, and live Open-Meteo verification remain outstanding.

## 1. Snapshot

| Item | Status |
|---|---|
| PDF read and analysed | Complete — 14 pages, 35,713 extracted characters |
| Phase 1 design docs | Complete |
| FastAPI backend foundation | Complete |
| PostgreSQL/PostGIS | Running in Docker on host port `5433` |
| MinIO object storage | Running on `9000/9001`; private bucket created |
| SQLAlchemy models | Complete — 17 application tables |
| Alembic migrations | Complete — head `d5e6f7a8b9c0` (initial `8d6f5e52bf5d`, Phase 8 coverage `9a1b2c3d4e5f`, notification attempts `c4d5e6f7a8b9`, widened model versions `d5e6f7a8b9c0`) |
| Seed roles/asset types | Complete — 3 roles, 6 asset types |
| Bootstrap-admin CLI | Complete; permanent local admin `admin` created (rotate the password before shared use) |
| Backend test harness | Complete — dedicated `campus_water_test` database; migration upgrade/downgrade/upgrade verified on a temporary database |
| Backend tests | **124 passed** |
| Lint/format | `ruff check` and `ruff format --check` pass |
| Docker Compose backend | Rebuilt and healthy on host port `8001` |
| Authentication/RBAC | Complete — Phase 3 |
| Core asset/log/ticket APIs | Complete — Phase 4 |
| Frontend foundation | Complete — Phase 5; React 19 + Vite 8 + TypeScript |
| Reports/photos/GIS | Complete — Phase 6; report form, drafts, asset registration, map, detail pages |
| Frontend tests | **35 passed**; typecheck and production build pass |
| PWA | Manifest, icons, Workbox app-shell cache, IndexedDB draft queue (manual resume) |
| ML training/inference | Implemented — ONNX classifier runtime, risk runtime, hotspots, duplicates, training scripts; local demo photo artifacts installed; real campus artifacts pending |
| Analytics/weather/exports | Complete — summary, coverage, trends, class distribution, response times, logging speed, admin CSV/JSON exports, Open-Meteo cache/refresh |
| Notifications/jobs | Complete — in-app, SMTP email with retries, APScheduler daily risk/weather/overdue/email/weekly corrections, single-scheduler advisory lock |
| Frontend dashboards | Complete — Chart.js analytics, notification center, admin campus coverage editor |
| Real campus data/photos/models | Not available; no model metrics are claimed |
| Git repository | Not initialized in this directory |

## 2. Phase 2 completed

- Installed Docker CLI, Compose, and Colima; started Colima with 4 CPUs, 6 GB memory, and 60 GB disk.
- Created `docker-compose.yml` with `db`, `minio`, `minio-init`, and `backend` services.
- Started PostgreSQL 16 + PostGIS 3.4.3 and MinIO; created private bucket `campus-water-photos`.
- Created the Python 3.11 virtualenv and pinned backend dependencies.
- Implemented FastAPI app factory, settings, structured logging, request IDs, security headers, CORS, and error envelope.
- Implemented `/health`, `/health/ready`, and `/api/v1/meta`.
- Implemented SQLAlchemy models for roles, users, refresh tokens, campuses, asset types, assets, health logs, photos, tickets, ticket events, maintenance records, risk scores, weather, duplicate candidates, notifications, audit logs, and model versions.
- Created and applied the initial Alembic migration.
- Created idempotent seed command for roles and asset types.
- Created bootstrap-admin CLI with no hardcoded password.
- Created a test harness that creates/drops a dedicated test database and runs migrations.
- Verified migration upgrade, downgrade, and re-upgrade; verified seed data and that Alembic autogenerate has no pending operations.
- Built the backend Docker image and verified Compose health checks.

## 3. Phase 3 completed

- Registration creates `viewer` accounts only when `ALLOW_SELF_REGISTRATION=true`; admin-created users may have any role.
- Login returns a 30-minute JWT access token and sets an opaque 7-day refresh token in an HttpOnly `SameSite` cookie scoped to `/api/v1/auth`.
- Refresh tokens are stored only as SHA-256 hashes and rotate on every refresh. Reusing a revoked token revokes all active refresh tokens for that user.
- Refresh and logout require a double-submit CSRF token (`csrf_token` cookie + `X-CSRF-Token` header).
- Logout revokes the current refresh token and clears both cookies.
- Password change verifies the current password, rehashes with Argon2id, revokes all refresh tokens, and invalidates outstanding access tokens through a password-hash fingerprint claim.
- Access-token authentication rejects missing, malformed, expired, password-stale, and inactive-user tokens.
- RBAC dependencies support `admin`, `field_user`, and `viewer`; admin-only user management is enforced server-side.
- Admin user APIs support list/search, create, detail, role update, status update, and password reset. Self-deactivation/self-demotion and removal of the last active admin are blocked.
- Authentication and admin actions write sanitized audit events; passwords and raw tokens are never stored in audit details.
- Login failures, registration, and refresh have configurable rate limits with `Retry-After`.
- Tests cover hashing, password policy, token expiry/tampering, refresh rotation/reuse, logout revocation, inactive users, role guards, admin user management, audit sanitisation, and rate limiting.
- No database migration was needed: Phase 3 uses the existing `users`, `refresh_tokens`, and `audit_logs` tables.

## 4. Phase 4 completed

- Campus and asset-type management APIs are implemented with admin-only writes.
- Asset APIs support create, detail, edit, soft deactivation, filters, pagination, GeoJSON output, and PostGIS point/bbox handling.
- Asset object permissions are enforced: field/admin can create; creator/admin can edit; only admin can deactivate.
- Health-log APIs support multipart draft creation with 1–5 photos, list/detail, confirm, reject, and add-photo flows.
- Photo processing validates JPEG/PNG/WebP, enforces size/dimension limits, strips EXIF by re-encoding, computes SHA-256 and dHash, stores objects under `photos/YYYY/MM/{uuid}.{ext}`, and records only storage keys in PostgreSQL.
- Privacy blur is best-effort using OpenCV Haar cascades for frontal faces and Russian-style number plates. It is not a guarantee for every face or plate.
- Signed photo URLs default to 5 minutes; authenticated content streaming is available as a fallback.
- At Phase 4 completion, AI was an explicit unavailable hook. Phase 7 now adds advisory classifier serving; without a valid artifact, logs remain manual and `needs_review=true`.
- Human confirmation is mandatory. A second confirmation returns `409 ALREADY_CONFIRMED`; rejected logs cannot be confirmed.
- Low-confidence AI suggestions require `confirm_anyway=true`; the path is covered by tests using a fixture classifier.
- Confirming `blocked` or `overflow` creates exactly one ticket, writes notifications to active admins and the reporter, and writes audit events.
- Ticket APIs support list/detail/update, assignment, acknowledge, comments, resolve, close, and timeline; lifecycle timestamps use database time to avoid clock-skew check violations.
- Maintenance, notifications, and admin audit-read APIs are implemented with object-level permissions.
- Visibility rules are enforced: viewers see only confirmed logs; field users see confirmed logs plus their own pending/rejected logs; photos inherit health-log visibility.
- `/api/v1/meta` now reports Phase 4 features enabled and AI/analytics disabled.
- No Phase 4 migration was needed; all tables already existed in revision `8d6f5e52bf5d`.
- Live Compose smoke test passed: create campus → create asset → upload photo → confirm `blocked` → ticket/notification/audit → restart backend → asset/log/ticket/photo still readable → cleanup.
- Test database now has 62 passing tests, including Phase 4 permissions, validation, upload failure, confirmation idempotency, ticket lifecycle, maintenance, notifications, and audit access.
- `ruff check`, `ruff format --check`, and `alembic check` pass.

## 5. Phase 5 completed

- Created the React 19 + Vite 8 + TypeScript frontend in `frontend/` with React Router 7, Axios, Vitest, Testing Library, and `vite-plugin-pwa` 2.
- Added design tokens and a responsive global design system for the app shell, auth layout, cards, tables, forms, badges, alerts, loading/empty/error states, and phone/desktop navigation.
- Implemented `AuthContext`: refresh-cookie session restore on load, access JWT held in memory only, login/logout, and local-state clearing even when the server logout call fails.
- Implemented the Axios client with `/api/v1` base URL, request-time bearer header, one refresh retry on `401`, CSRF double-submit header on refresh/logout, and no refresh loop on auth endpoints.
- Added guest, protected, and role guards. Unauthenticated users are redirected to login; authenticated users skip guest routes; admin-only routes are hidden from non-admins and rejected by `RoleRoute`.
- Added role-aware navigation and an authenticated app shell with mobile off-canvas navigation, current-user display, and sign-out.
- Added login and registration pages. Public registration creates a viewer account and redirects to sign-in; password confirmation and backend validation errors are shown inline.
- Added role-aware dashboard, assets, reports, tickets, admin users, audit log, and not-found pages backed by real API data. No placeholder buttons were added.
- Dashboard summaries adapt to role: field users/admins see pending review, viewers see confirmed reports; admins also get an active-account summary and user/audit navigation.
- Added loading, empty, error, and success states across data pages, plus client-side search/status/priority/role filters and pagination.
- Added PWA manifest, 192/512 icons, Apple touch icon, favicon, and generated Workbox service worker. The Phase 5 service worker cached the app shell only; Phase 6 later added the IndexedDB draft queue.
- Added Vitest setup and 14 frontend tests covering session restore, anonymous startup, login, successful and failed logout, refresh/CSRF handling, missing-CSRF retry behavior, protected routes, loading state, admin role guard, and guest-route redirect.
- No backend code or migration changed in Phase 5. The existing Phase 4 API contracts were consumed as-is.

Frontend files added in Phase 5:

| Path | Purpose |
|---|---|
| `frontend/package.json`, `package-lock.json` | React/Vite/TypeScript dependencies and scripts |
| `frontend/vite.config.ts` | Vite build, `/api` proxy to `127.0.0.1:8001`, PWA manifest/workbox |
| `frontend/vitest.config.ts`, `frontend/src/test/setup.ts` | jsdom test environment and cleanup |
| `frontend/index.html`, `frontend/public/*` | HTML shell, favicon, PWA and Apple icons |
| `frontend/src/styles/tokens.css`, `global.css` | Design tokens and responsive design system |
| `frontend/src/services/api.ts` | Axios client, in-memory token, refresh/CSRF handling |
| `frontend/src/services/auth.ts`, `resources.ts` | Auth and real API resource calls |
| `frontend/src/context/AuthContext.tsx` | Session restore, login, logout |
| `frontend/src/routes/*` | Guest, protected, role guards and route table |
| `frontend/src/layouts/*` | Auth and authenticated app shells |
| `frontend/src/components/*` | Badges, alerts, spinners, states, pagination, cards |
| `frontend/src/pages/*` | Login, register, dashboard, assets, reports, tickets, admin users, audit, 404 |
| `frontend/src/__tests__/*` | Auth, refresh-client, and route-guard tests |


## 6. Phase 6 completed

- Added `/assets/new` for admins and field users, with campus/type selection, map-click point picking, browser geolocation, optional accuracy display, and real API validation. The map requires a campus centre or a captured point; no fallback coordinate is invented.
- Added `/reports/new` for phone-friendly report submission: asset selection, 1–5 JPEG/PNG/WebP photos from camera or file input, observed time, optional GPS, notes, and human final status.
- Added `/reports/:reportId` review with confirm and reject, preserving the existing human-review loop and one-ticket rule for blocked/overflow confirmations.
- Added `/assets/:assetId` with the asset record, map location, confirmed history, tickets, and maintenance.
- Added `/map` with Leaflet/OpenStreetMap tiles, visible OSM attribution, status-colored CircleMarkers, report popups, and campus/type/status plus explicit map-bounds (`bbox`) filters.
- Added IndexedDB draft storage under `campus-water-portal` / `report-drafts`, with draft recovery, deletion, and manual upload after reconnect. Drafts never store access or refresh tokens; there is no background sync.
- Added photo preview using short-lived signed URLs first and authenticated `/api/v1/photos/{id}/content` as fallback. No public or permanent photo URL is exposed.
- Added Phase 6 API types and resource calls for asset creation/geojson/history/tickets/maintenance/risk, health-log detail/create/confirm/reject, and photo blobs.
- Lazy-loaded map-heavy routes so Leaflet is split from the initial app bundle. Production build now precaches 19 entries with no chunk-size warning.
- Added 8 frontend test files / 22 tests covering auth plus bbox helpers, draft persistence/submission, report submission, asset creation, and Phase 6 page rendering.
- No backend code, migration, or API contract changed in Phase 6. The existing Phase 4 asset, GeoJSON, health-log, photo, history, ticket, and maintenance contracts were consumed as-is.
- Live Playwright phone-viewport smoke passed: login → `/map` marker → reload marker persistence → asset detail confirmed history → report detail photo load, with zero page errors. Temporary user, campus, asset, log, photo, and MinIO object were removed; all smoke tables are empty again.

Phase 6 frontend files added or updated:

| Path | Purpose |
|---|---|
| `frontend/src/types/api.ts` | Maintenance, risk, GeoJSON, and asset-create types |
| `frontend/src/services/resources.ts` | Phase 6 asset/health-log/photo API calls |
| `frontend/src/services/drafts.ts` | IndexedDB draft store and manual submission |
| `frontend/src/utils/geo.ts` | `boundsToBbox` and coordinate validation |
| `frontend/src/hooks/useGeolocation.ts` | Browser geolocation state and accuracy |
| `frontend/src/components/AssetMap.tsx` | Leaflet map, status markers, bbox watcher, legend |
| `frontend/src/components/LocationPicker.tsx` | Map-click location picker |
| `frontend/src/components/PhotoImage.tsx` | Signed URL plus authenticated content fallback |
| `frontend/src/components/ReportDraftsPanel.tsx` | Saved/queued draft resume and upload |
| `frontend/src/pages/AssetNewPage.tsx` | Asset registration with map/geolocation |
| `frontend/src/pages/AssetDetailPage.tsx` | Asset record, map, history, tickets, maintenance |
| `frontend/src/pages/MapPage.tsx` | OSM map with campus/type/status/bbox filters |
| `frontend/src/pages/ReportNewPage.tsx` | Report submission, confirmation, drafts |
| `frontend/src/pages/ReportDetailPage.tsx` | Report review, confirm, reject |
| `frontend/src/routes/AppRoutes.tsx` | Phase 6 routes and lazy map chunks |
| `frontend/src/main.tsx`, `frontend/src/styles/global.css` | Leaflet CSS and Phase 6 responsive styles |
| `frontend/src/__tests__/*` | Draft, geo, report, asset, and page tests |

## 7. Phase 7 implemented

- Added canonical serving contracts in `backend/app/ml/contracts.py`: class order `blocked, clear, overflow, partial`, status/feature codes, the 365-day no-inspection sentinel, and sidecar metadata validation.
- Added the ONNX Runtime classifier service with lazy singleton loading, CPU inference, ImageNet preprocessing, softmax probabilities, confidence-based review, and explicit `AI_UNAVAILABLE` behavior when no artifact exists.
- Added `/api/v1/ai/models`, `/api/v1/ai/classify`, and admin `/api/v1/ai/reload`. Classification does not persist images. Reloads are audited.
- Integrated the classifier into health-log draft creation. Suggestions are advisory; a missing/failed model returns `unavailable`, and human confirmation remains mandatory.
- Added `rules-v1` cold-start risk scoring plus LightGBM artifact support with sidecar feature-order validation. LightGBM inference failures fall back to rules and never write a fake version.
- Added risk features: `days_since_inspect`, `blocked_count_90d`, `last_status_code`, `rain_3d_mm`, `rain_7d_mm`, `asset_type_code`. Weather coverage and missing-data flags are stored with each score.
- Added `/api/v1/risk/ranking`, `/api/v1/risk/scores/latest`, `/api/v1/risk/model`, and admin `/api/v1/risk/run`. Runs upsert `risk_scores` in one transaction and audit counts/version/source.
- Added DBSCAN hotspots over confirmed blocked/overflow logs with haversine clustering and deterministic ordering at `/api/v1/analytics/hotspots`.
- Added perceptual-hash photo duplicate scans (Hamming distance) and nearby-asset scans. `/api/v1/duplicates`, `/api/v1/duplicates/scan`, and `/api/v1/duplicates/{id}` are admin-only; candidates are never auto-deleted.
- Added `/admin/duplicates` with scan, filter, preview, confirm, and dismiss actions. The nav and route are admin-gated.
- Added `ml/training/classifier.py`, `ml/training/risk.py`, shared asset/date splitting, and `ml/README.md`. Training refuses insufficient risk data, validates canonical order, and writes artifact sidecars with provenance and metrics.
- Added 12 backend tests (74 total) and 2 frontend tests (24 total). No migration or schema change was needed.

Phase 7 files added or updated:

| Path | Purpose |
|---|---|
| `backend/app/ml/contracts.py` | Canonical class/feature/sentinel contracts and sidecar metadata |
| `backend/app/ml/classifier.py` | ONNX Runtime classifier service and preprocessing |
| `backend/app/ml/risk.py` | `rules-v1` baseline and LightGBM runtime |
| `backend/app/services/ai.py` | Advisory suggestion adapter for health logs |
| `backend/app/services/risk_scoring.py` | Feature builder, score persistence, latest ranking |
| `backend/app/services/hotspots.py` | DBSCAN haversine hotspot clustering |
| `backend/app/services/duplicates.py` | dHash photo and nearby-asset candidate scans |
| `backend/app/api/v1/ai.py`, `risk.py`, `hotspots.py`, `duplicates.py` | Phase 7 APIs |
| `backend/app/schemas/ai.py`, `risk.py`, `hotspots.py`, `duplicates.py` | API response/request contracts |
| `backend/app/services/readiness.py`, `backend/app/api/v1/system.py` | Model provenance and feature flags |
| `backend/app/core/config.py`, `.env.example` | AI rate limits, model paths, duplicate/hotspot thresholds |
| `backend/requirements.txt` | ONNX Runtime, LightGBM, scikit-learn |
| `ml/training/*`, `ml/README.md`, `ml/requirements.txt` | Classifier/risk training, splits, export, provenance |
| `frontend/src/pages/AdminDuplicatesPage.tsx` | Admin duplicate review UI |
| `frontend/src/types/api.ts`, `frontend/src/services/resources.ts` | Duplicate/risk/hotspot API types and calls |
| `frontend/src/utils/navigation.ts`, `frontend/src/routes/AppRoutes.tsx` | Admin route/navigation |
| `frontend/src/styles/global.css` | Duplicate review and preview styles |

## 8. Phase 8 implemented

- Added `campuses.total_known_assets` with a non-negative check constraint and `GET/PATCH` support so coverage has an explicit denominator. Coverage returns `coverage: null` and `configuration_required: true` when the denominator is unset; it never invents one.
- Added Open-Meteo ingestion into `weather_daily`: current/history reads, admin refresh, source timestamps, stale/missing states, last-good cache retention, and audited refresh runs. Missing weather scores 0 mm but records provenance.
- Added analytics APIs: `summary`, `coverage`, `trends`, `class-distribution`, `response-times`, `logging-speed`, and the existing `hotspots`. All use confirmed logs only.
- Added bounded admin-only CSV/JSON exports for assets, health logs, tickets, risk scores, and corrections with row limits, truncation headers, `export_limiter`, and audit events. The weekly corrections writer reuses the same dataset.
- Added `notifications.attempts` plus SMTP delivery with failure capture, retry limits, and an `email_configured` setting. Ticket notifications queue email; confirmed `blocked`/`overflow` logs attempt delivery after commit without failing the confirmation.
- Added APScheduler jobs: daily risk scoring, weather refresh, overdue-ticket checks with 24-hour dedupe, email delivery every 15 minutes, and weekly corrections export. Jobs are disabled by default and use PostgreSQL advisory lock `8675309` for a single-scheduler guard.
- Added `/api/v1/meta` feature flags for email notifications and scheduled jobs.
- Added Chart.js analytics at `/analytics`, the notification center at `/notifications`, and admin coverage editing at `/admin/campuses`. Chart.js and map routes are lazy-loaded.
- Added migrations `9a1b2c3d4e5f` (coverage denominator) and `c4d5e6f7a8b9` (notification attempts). Upgrade/downgrade/upgrade verified.
- Added 4 backend tests (the Phase 8 snapshot reached 80 backend and 27 frontend tests). The new tests cover mocked weather/analytics, SMTP queue/send/retry, admin exports/audit, overdue idempotency, daily risk upsert, corrections export, and the new pages.

Phase 8 files added or updated:

| Path | Purpose |
|---|---|
| `backend/app/services/weather.py`, `backend/app/api/v1/weather.py` | Open-Meteo cache, staleness, current/history/refresh |
| `backend/app/services/analytics.py`, `backend/app/api/v1/analytics.py` | Summary, coverage, trends, class distribution, response times, logging speed, exports |
| `backend/app/services/exports.py` | Bounded CSV/JSON exports and corrections writer |
| `backend/app/services/email_delivery.py` | SMTP queue, send, retry, and skip behavior |
| `backend/app/services/jobs.py` | APScheduler jobs and advisory-lock scheduler guard |
| `backend/app/services/tickets.py`, `health_logs.py` | Email queue and post-confirm delivery hooks |
| `backend/app/models/reference.py`, `operations.py` | Coverage denominator and notification attempts |
| `backend/alembic/versions/9a1b2c3d4e5f_phase8_campus_coverage.py` | Coverage migration |
| `backend/alembic/versions/c4d5e6f7a8b9_phase8_notification_attempts.py` | Notification attempts migration |
| `backend/app/core/config.py`, `.env.example` | SMTP, scheduler, export, and coverage settings |
| `backend/tests/test_phase8_analytics_weather.py` | Analytics/weather tests |
| `backend/tests/test_phase8_notifications_jobs_exports.py` | Email/export/job tests |
| `frontend/src/pages/AnalyticsPage.tsx` | Chart.js analytics dashboard |
| `frontend/src/pages/NotificationsPage.tsx` | Notification center |
| `frontend/src/pages/AdminCampusesPage.tsx` | Coverage denominator editor |
| `frontend/src/services/resources.ts`, `types/api.ts` | Phase 8 API clients/types |
| `frontend/src/routes/AppRoutes.tsx`, `utils/navigation.ts` | Phase 8 routes/navigation |
| `frontend/src/__tests__/phase8-pages.test.tsx` | Phase 8 page tests |

## 8a. Phase 9 implemented (ticket/maintenance/admin UI and security hardening)

- Added `/tickets/:ticketId` (`TicketDetailPage`) backed by the existing ticket detail, timeline, update, and lifecycle endpoints. Viewers get a read-only view; assigned field users can acknowledge, resolve, comment, and add maintenance; admins can additionally assign, change priority/due/description, close, and cancel.
- Added a reusable `MaintenanceForm` (activity, performed-at, notes) that calls the real `createMaintenance` API with success/error states. It is embedded in the ticket detail page and asset detail page for non-viewers.
- Added ticket detail links from the tickets list, asset detail, and report detail pages, and a lazy `/tickets/:ticketId` route.
- No backend code, migration, or API contract changed. The Phase 4 ticket/maintenance contracts were consumed as-is; assignments are limited to active field users/admins, and role labels use `roleLabel` so `field_user` renders as "Field user".
- Added admin role and active-state editing on `/admin/users` via `PATCH /api/v1/users/{id}`. The server still rejects self-demotion, self-deactivation, and removing the last active admin; the form surfaces those errors instead of hiding them.
- Added 5 frontend tests (`phase9-tickets.test.tsx`) covering admin assignment, assigned-field-user resolve, unassigned read-only, maintenance creation, and role-gated actions, plus 3 (`phase9-admin-users.test.tsx`) covering prefill, save, and server-error handling. Frontend suite is now **35 passed**; typecheck and production build pass.
- Added security hardening: trusted-proxy handling for `X-Forwarded-For` (ignored unless the direct peer is in `TRUSTED_PROXY_IPS`, then walked right-to-left), startup rejection of invalid proxy entries and `WEB_CONCURRENCY>1` unless the shared Redis limiter is configured, tightened CORS methods/headers, and added `X-Permitted-Cross-Domain-Policies`/`Cross-Origin-Opener-Policy` headers.
- Added an authorization matrix test suite covering admin-only reads/writes, viewer shared reads, viewer write rejections, and unauthenticated rejections (28 tests). Backend suite is now **123 passed**; Ruff check/format pass.

Phase 9 files added or updated:

| Path | Purpose |
|---|---|
| `frontend/src/pages/TicketDetailPage.tsx` | Ticket record, timeline, lifecycle actions, comments, admin edits, maintenance |
| `frontend/src/components/MaintenanceForm.tsx` | Reusable maintenance creation form |
| `frontend/src/pages/AssetDetailPage.tsx` | Maintenance creation form and ticket links |
| `frontend/src/pages/TicketsPage.tsx`, `ReportDetailPage.tsx` | Ticket detail links |
| `frontend/src/routes/AppRoutes.tsx` | Lazy `/tickets/:ticketId` route |
| `frontend/src/services/resources.ts`, `types/api.ts` | Ticket/maintenance/user-update API clients and types |
| `frontend/src/pages/AdminUsersPage.tsx` | Admin role and active-state editing |
| `frontend/src/styles/global.css` | Timeline styles |
| `frontend/src/__tests__/phase9-tickets.test.tsx` | Phase 9 ticket/maintenance tests |
| `frontend/src/__tests__/phase9-admin-users.test.tsx` | Admin role/status editing tests |
| `backend/app/core/request.py` | Trusted-proxy-aware client IP resolution |
| `backend/app/main.py`, `backend/app/core/middleware.py` | Worker guard, CORS tightening, security headers |
| `backend/tests/test_authorization_matrix.py` | Role/authorization matrix tests |

## 9. Local environment and ports

| Item | Value |
|---|---|
| Docker runtime | Colima, Docker 29.10.0, Compose 5.8.0 |
| Python | `backend/.venv`, Python 3.11.17 |
| Node/npm | Node `24.21.0`, npm `11.19.0` |
| Frontend dev server | Vite 8 on `127.0.0.1:5173`; `/api` proxied to `127.0.0.1:8001` |
| PostgreSQL/PostGIS | `postgis/postgis:16-3.4`, host port `5433` |
| Native PostgreSQL | PostgreSQL 18 listens on host port `5432` and was left untouched |
| MinIO | `elestio/minio` pinned digest, host ports `9000/9001` |
| Backend | host port `8001` mapped to container port `8000` |
| Unrelated local app | Occupies host port `8000`; do not kill it without asking |
| Database search path | `public, "$user"` |
| Alembic version | `8d6f5e52bf5d` |

`postgis_tiger_geocoder` and `postgis_topology` are intentionally not installed. The init script `docker/init/99-postgis-settings.sh` enforces this and pins `search_path` on fresh volumes; this prevents Alembic from treating PostGIS system tables as application tables.

## 10. Files added or updated in Phase 4

| Path | Purpose |
|---|---|
| `backend/app/api/v1/campuses.py` | Campus CRUD and GeoJSON boundary handling |
| `backend/app/api/v1/asset_types.py` | Asset-type CRUD |
| `backend/app/api/v1/assets.py` | Asset CRUD, GeoJSON, history, tickets, risk, maintenance |
| `backend/app/api/v1/health_logs.py` | Multipart draft creation, confirm/reject, photo routes |
| `backend/app/api/v1/photos.py` | Photo metadata/signed URL and authenticated content |
| `backend/app/api/v1/tickets.py` | Ticket list/detail/update/lifecycle/timeline |
| `backend/app/api/v1/maintenance.py` | Maintenance record CRUD |
| `backend/app/api/v1/notifications.py` | Own notifications and read state |
| `backend/app/api/v1/audit.py` | Admin audit search |
| `backend/app/api/deps.py` | Added storage dependency |
| `backend/app/api/v1/__init__.py` | Registers Phase 4 routers |
| `backend/app/api/v1/system.py` | Phase 4 feature flags |
| `backend/app/schemas/common.py` | GeoPoint, UserRef, GeoJSON helpers |
| `backend/app/schemas/reference.py` | Campus and asset-type schemas |
| `backend/app/schemas/assets.py` | Asset and risk schemas |
| `backend/app/schemas/tickets.py` | Ticket, event, and maintenance schemas |
| `backend/app/schemas/health.py` | Health-log, photo, and AI schemas |
| `backend/app/schemas/operations.py` | Notification and audit schemas |
| `backend/app/services/storage.py` | S3 storage backend and dependency |
| `backend/app/services/photos.py` | Upload validation, EXIF stripping, privacy blur, hashes |
| `backend/app/services/ai.py` | Unavailable AI suggestion hook |
| `backend/app/services/access.py` | Object-level permissions |
| `backend/app/services/reference.py` | Campus geometry conversion |
| `backend/app/services/assets.py` | Asset queries, PostGIS filters, GeoJSON, CRUD |
| `backend/app/services/health_logs.py` | Draft/confirm/reject/photo workflow and visibility |
| `backend/app/services/tickets.py` | Ticket lifecycle, notifications, audit |
| `backend/app/services/maintenance.py` | Maintenance queries and CRUD |
| `backend/app/services/notifications.py` | Notification list/read state |
| `backend/app/core/config.py` | Storage/upload/privacy/rate-limit settings |
| `backend/app/core/rate_limit.py` | Health-log creation limiter |
| `backend/requirements.txt` | Added Pillow, Shapely, numpy, opencv-python-headless |
| `backend/tests/test_reference.py` | Campus and asset-type API tests |
| `backend/tests/test_assets.py` | Asset CRUD, GeoJSON, filters, permissions |
| `backend/tests/test_health_logs.py` | Upload, confirm, reject, visibility, idempotency |
| `backend/tests/test_tickets.py` | Ticket lifecycle, timeline, permissions |
| `backend/tests/test_operations.py` | Maintenance, notifications, audit access |
| `backend/tests/conftest.py` | Fake storage, image fixture, reference factories, test cleanup |
| `docker-compose.yml` | Hardened `minio-init` retry/exit behavior |
| `.env.example` | Phase 4 optional settings |
| `API_DESIGN.md` | Phase 4 implementation status and contracts |
| `README.md` | Phase 4 status and core API notes |
| `AGENTS.md` | Phase 4 completion and Phase 5 handoff |
| `IMPLEMENTATION_ROADMAP.md` | Phase 4 completion status |

## 11. Commands executed successfully

```sh
colima start --cpu 4 --memory 6 --disk 60
docker compose up -d db minio minio-init
docker compose build backend
docker compose up -d backend
docker compose ps

cd backend
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/alembic check

cd frontend
npm install
npm run typecheck
npm test
npm run build
npm run dev
```

Phase 4 smoke test: bootstrapped a temporary admin, created a campus and asset, uploaded a JPEG, confirmed a `blocked` log, verified the generated ticket, notification, and audit event, restarted the backend, verified the asset/log/ticket/photo persisted, then deleted the smoke data and stored object. The `users`, `campuses`, `assets`, `health_logs`, and `tickets` tables are empty again.

Phase 5 smoke test: started Vite on `127.0.0.1:5173`, verified the app shell returned 200 and `/api/v1/meta` proxied to the backend, created a temporary admin, and exercised login → refresh → `/auth/me` → logout through the Vite proxy. Logout returned 204 with the bearer token, and the temporary user plus audit rows were removed afterward.

Phase 6 smoke test: used a temporary admin, created a temporary `SMOKE6` campus and `SMOKE6-DRAIN-1` stormwater asset, uploaded a JPEG report, confirmed it as blocked, and drove Chromium at a 390×844 phone viewport through login → `/map` marker → reload persistence → asset detail history → report detail photo load. The page reported one marker before and after reload and zero page errors. Cleanup deleted the temporary user, campus, asset, log, photo, audit rows, tokens, and MinIO object; `users`, `campuses`, `assets`, `health_logs`, `photos`, `tickets`, and `audit_logs` are all empty. A temporary Playwright script in `/tmp` was used only for this smoke and is not part of the repository.

## 12. Verification results

| Check | Result |
|---|---|
| Compose DB health | Healthy |
| Compose MinIO health | Healthy |
| MinIO bucket | `campus-water-photos`, private |
| Migrations | Head `d5e6f7a8b9c0`; upgrade/downgrade/upgrade verified on a temporary database |
| `alembic check` | No new upgrade operations detected |
| Backend test suite | **124 passed** |
| Backend lint | Pass |
| Backend format check | Pass |
| Frontend test suite | **35 passed** |
| Frontend typecheck | Pass |
| Frontend production build | Pass; PWA generated 20 precache entries; Leaflet and Chart.js split from the initial chunk |
| Vite dev server | `/` returned 200 on `127.0.0.1:5173` |
| Vite `/api` proxy | `/api/v1/meta` returned backend metadata |
| Auth through Vite proxy | Login, refresh, `/auth/me`, and logout passed |
| Phase 6 phone-viewport browser smoke | Pass — login, map marker, reload persistence, asset/report detail, photo load, 0 page errors |
| Compose backend health | Healthy |
| `/health/ready` | 200; DB/PostGIS and storage `ok`; AI `partial` (photo demo available, risk rules-v1) |
| `/api/v1/meta` | 200; core/risk/hotspot/duplicate/analytics/weather/job flags reflect configuration; AI true with the local demo artifact |
| Phase 4 end-to-end smoke | Pass |
| Backend restart persistence | Pass — asset/log/ticket/photo still readable |
| Failed upload rollback | Pass — no log left without a primary photo |
| Second confirmation | Pass — `409 ALREADY_CONFIRMED`, no second ticket |
| Viewer visibility | Pass — pending logs hidden from viewers |
| Bootstrap CLI | Creates admin with Argon2id hash |
| ONNX serving smoke | Pass — local demo 4-class ONNX and published binary blockage ONNX loaded; demo flag true; `/api/v1/ai/models` reports photo=True, risk=False |
| Risk rules smoke | Pass — `rules-v1` scoring, weather coverage metadata, and ranking verified |
| Hotspot/duplicate fixture tests | Pass — deterministic clusters and admin review flow |
| Training split smoke | Pass — classifier/risk `--dry-run` with clearly synthetic fixture CSVs |
| Phase 8 analytics/weather tests | Pass — mocked Open-Meteo and analytics/coverage endpoints |
| Phase 8 email/export/job tests | Pass — mocked SMTP, admin exports/audit, overdue dedupe, daily risk upsert, corrections export |
| Vercel + Railway deployment | Live — Vercel public frontend; Railway PostGIS, Redis, S3-compatible bucket, backend, and nginx gateway; `/api/v1/meta` 200; seeded demo data |

## 13. Known issues and limitations

- Native PostgreSQL 18 occupies host port `5432`; the Docker database uses `5433` to avoid interference.
- An unrelated app occupies host port `8000`; the backend uses `8001` through `.env` `BACKEND_PORT=8001`.
- The PostgreSQL/PostGIS image emits a `linux/amd64` platform warning on arm64; it runs successfully.
- `minio/minio` and `quay.io/minio/minio` pulls failed, so Compose uses a pinned `elestio/minio` image.
- The pinned MinIO image's `mc` binary can exit with status 139 after completing bucket setup. `minio-init` now uses bounded retries and tolerates that exit so the backend can start; verify the bucket remains private on fresh volumes.
- Docker Buildx is unavailable; Compose falls back to the classic builder.
- The rate limiter supports a Redis-backed sliding window. `RATE_LIMIT_BACKEND=memory` keeps the single-process store; `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` shares limits across workers and instances. Startup refuses `WEB_CONCURRENCY>1` unless the Redis store is configured. The Compose `redis` service backs the local multi-worker run.
- Rate limiting honors `X-Forwarded-For` only when the direct peer is listed in `TRUSTED_PROXY_IPS`, walking the chain right-to-left. Leave the setting empty when not behind a trusted proxy; invalid entries fail startup.
- Privacy blur is best-effort. OpenCV face detection and the Russian-plate cascade do not guarantee that every face or plate is removed.
- Reports can be submitted and reviewed, and assets can be registered. Ticket lifecycle actions, maintenance creation, and admin role/status editing are now available in the frontend. Analytics exports are synchronous and bounded; very large exports should move to a background job.
- The PWA service worker caches the app shell only. Drafts and queued photo blobs are stored in IndexedDB (`campus-water-portal` / `report-drafts`) and uploaded manually after reconnect; there is no background sync. Shared-device users must delete drafts.
- `/map` filtering uses explicit map bounds (`bbox`) plus campus/type/status; a radius filter is not implemented. Map centre comes only from a campus centre or persisted asset data.
- IndexedDB drafts are not encrypted. They never contain auth tokens, but photos and notes remain on the device until uploaded or deleted.
- The admin users page supports role and active-state editing; server-side guards prevent self-demotion, self-deactivation, and removing the last active admin.
- `npm audit --omit=dev` reports no production vulnerabilities. The dev toolchain reports 4 moderate advisories in `vite-plugin-pwa`/`workbox-build` through `glob`/`minimatch`; do not force-downgrade the PWA plugin without checking Vite 8 compatibility.
- AI/risk/hotspot/duplicate/analytics code exists. A demo photo classifier and a published binary blockage model are installed, but there is no campus-trained ONNX classifier, LightGBM risk artifact, campus inventory, labelled campus photos, or baseline response-time data. `/ai/models` and `/meta` mark the photo model as demo and keep risk on rules-v1.
- The training scripts have only been dry-run against clearly synthetic fixtures. No model metrics from real data are claimed; do not present fixture or synthetic metrics as results.
- LightGBM on this macOS host needs the OpenMP runtime (`brew install libomp`); without it, the API safely falls back to `rules-v1` but the LightGBM path remains unverified locally.
- Open-Meteo and SMTP were verified with mocked transports/tests, not live external calls in this environment; configure `SMTP_*` and keep jobs disabled unless intended.
- No campus boundary, real asset inventory, labelled photos, or baseline response-time data exists.
- No permanent admin account is committed to source; a local `admin` was created with the bootstrap CLI. Rotate its password before any shared deployment.
- `.env` contains development-only credentials; production requires a strong `APP_SECRET_KEY` and `COOKIE_SECURE=true` behind HTTPS.
- No git repository is initialized. A CI workflow exists at `.github/workflows/ci.yml` but has not run remotely; a remote repository is still required.
- Dependency audit: `npm audit --omit=dev` is clean; Pillow was upgraded to 13.0.0. `pip-audit` still reports no-fix advisories for `python-jose 3.5.0` (`PYSEC-2026-4298`) and `ecdsa 0.19.2` (`PYSEC-2026-1325`); track upstream fixes.
- Test warnings remain for passlib importing the deprecated Python `crypt` module, passlib reading the Argon2 version, Starlette's `httpx` test-client deprecation, and Pillow's `getdata` deprecation; none affect correctness.

## 14. Next phase — Integration hardening and dataset acquisition

Phase 9 is complete: ticket/maintenance/admin UI, security hardening (including the Redis shared limiter), accessibility, and the dependency audit. Real training data, artifacts, and live-provider verification remain the main gaps.

Completed Phase 9 work:

- [x] Add ticket lifecycle and maintenance actions in the frontend where previously API-only.
- [x] Add admin role/status editing in the frontend.
- [x] Trusted-proxy handling, CORS/security-header tightening, invalid-proxy and multi-worker startup guards.
- [x] Authorization matrix tests for every role.

Remaining Phase 9 work:

- [ ] Verify SMTP, Open-Meteo, and scheduler behavior against configured external services.
- [x] Replace the in-process rate limiter with a Redis-backed shared store; multi-worker startup is enabled when it is configured.
- [x] Add an accessibility pass.
- [x] Run a secrets scan and dependency audit; upgrade Pillow to 13.0.0.
- [ ] Decide dataset sources and licences, then collect asset-disjoint labelled photos and portal risk history.
- [ ] Train/export real ONNX and LightGBM artifacts and report honest holdout metrics.
- [ ] Keep risk provenance, holdout metrics, human review, and unavailable states intact.
- [ ] Update docs and tests after each increment.

## 15. Phase 10 — Deployment tooling

Completed:

- [x] Frontend production image (`frontend/Dockerfile`, `frontend/nginx.conf`) and Compose `frontend` service on `8080`.
- [x] CI workflow (`.github/workflows/ci.yml`): backend lint/tests with PostGIS + MinIO services, frontend typecheck/test/build, Compose image build.
- [x] Postman collection (`postman/Campus-Water-Portal.postman_collection.json`).
- [x] Locust load test (`load/locustfile.py`).
- [x] Deployment runbook (`docs/DEPLOYMENT.md`) and backup/restore runbook (`docs/BACKUP_RESTORE.md`).
- [x] Full-stack local verification at `http://127.0.0.1:8080` and a working admin login.
- [x] Synthetic demo seeder (`scripts/seed_demo.py`) populates every screen for role walkthroughs; it is labelled demo data, not a dataset.
- [x] Redis-backed shared rate limiter and Compose `redis` service; backend runs two workers locally.

Remaining:

- [ ] Run CI on a remote repository.
- [ ] Deploy to a host/domain the operator controls and publish the URL.
- [x] Rehearse DB backup/restore into a scratch database and object-storage mirror/restore into a scratch bucket; SHA-256 digests matched.
- [x] Add final metrics report templates that separate measured and unavailable data (`docs/METRICS_REPORT_TEMPLATE.md`).
