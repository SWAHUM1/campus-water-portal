# Implementation Roadmap

- Project: Campus Water Body and Drainage Health Log Portal
- Phase: 9 complete; Phase 10 in progress (Docker/CI/load/runbooks/Redis done; Vercel frontend + Railway backend live)
- Source: `Campus_Water_AI_Project_Plan.pdf`
- Last updated: 2026-12-01

## 1. Delivery strategy

- Build vertically: infrastructure → auth → core CRUD → frontend integration → AI/ML → analytics → hardening → deployment.
- Keep the app runnable after every phase.
- Never leave a phase with broken imports, failing migrations, or fake “completed” features.
- Treat AI as optional at runtime. Manual logging must work before any model exists.
- Use real data when available; use clearly labeled demo/seed data only for local development.
- Do not fabricate metrics, datasets, model accuracy, or campus coordinates.

## 2. Phase summary

| Phase | Name | PDF weeks | Status |
|---|---|---|---|
| 1 | Requirement analysis and architecture | Week 1 | Complete |
| 2 | Development environment and backend foundation | Weeks 2–4 start | Complete |
| 3 | Authentication and authorization | Weeks 2–4 | Complete |
| 4 | Core backend modules | Weeks 2–4 | Complete |
| 5 | Frontend foundation | Weeks 2–5 | Complete |
| 6 | Reports, photos, and GIS integration | Weeks 5–7 | Complete |
| 7 | AI/ML pipelines and integration | Weeks 5–8 | Implemented — real training data pending |
| 8 | Analytics, weather, notifications | Weeks 8–9 | Implemented — live external verification pending |
| 9 | Full integration and security hardening | Week 9 | Not started |
| 10 | Testing, Docker, CI, deployment, docs | Week 10 | Not started |

The PDF’s 10-week plan overlaps phases; this roadmap keeps the same sequence while allowing parallel work where dependencies permit.

## 3. Phase 1 — Requirement analysis and architecture (complete)

Deliverables:

- [x] Read all 14 PDF pages and extract requirements.
- [x] `REQUIREMENTS.md` — explicit PDF, engineering, and optional requirements with traceability.
- [x] `TECHNOLOGY_STACK.md` — approved stack and additional dependencies.
- [x] `TECHNICAL_ARCHITECTURE.md` — components, data flows, security, deployment.
- [x] `DATABASE_DESIGN.md` — normalized PostGIS schema, constraints, indexes.
- [x] `API_DESIGN.md` — REST contract, roles, errors, examples.
- [x] `IMPLEMENTATION_ROADMAP.md` — this file.
- [x] `PROJECT_STATUS.md` — session handoff and checklist.

Exit criteria: user approval and resolution of the open decisions in Section 12.

## 4. Phase 2 — Development environment and backend foundation

Objectives:

- Create the repository layout, backend package, and tooling.
- Start PostgreSQL/PostGIS and MinIO (Docker Compose preferred; native fallback supported).
- Add SQLAlchemy, Alembic, settings, logging, health checks, and initial migrations.
- Verify database and storage connectivity.

Deliverables:

- `backend/requirements.txt` with pinned versions (Python 3.11).
- FastAPI app factory, `/health`, `/health/ready`, `/api/v1/meta`.
- Pydantic settings loading `.env`; `.env.example`.
- SQLAlchemy engine/session and Alembic baseline.
- PostGIS extension migration and reference tables (`roles`, `asset_types`, `campuses`).
- Initial domain models/migrations for users, assets, health logs, photos, tickets, risk, weather, duplicates, notifications, audit, model versions.
- Docker Compose for `db` and `minio`; optional backend/frontend services.
- Bootstrap script for the first admin (no hardcoded password).
- Seed script for roles and asset types.
- Backend test harness with a test database.

Acceptance criteria:

- `docker compose up db minio` (or native equivalent) starts services.
- Alembic upgrade from empty DB succeeds.
- `/health` returns 200; `/health/ready` reports DB/storage status honestly.
- No secrets committed; `.env` ignored.
- A migration rollback is tested.

Notes:

- Docker, PostgreSQL, PostGIS, and MinIO are not installed on the current machine. Phase 2 starts by installing Docker Desktop/Colima or native Homebrew services.
- The default `python3` is 3.12.7; use `/opt/homebrew/bin/python3.11` or the Python 3.11 container.

## 5. Phase 3 — Authentication and authorization

Objectives:

- Implement registration/login/refresh/logout/password change.
- Add role-based dependencies and audit events.
- Build authentication tests.

Deliverables:

- Password hashing and JWT access/refresh logic.
- `users`, `refresh_tokens` models and migrations.
- Auth router and `/auth/me`.
- Admin user-management endpoints.
- Rate limiting for login/register/refresh.
- Backend tests: hash/verify, token expiry, refresh rotation/revocation, role guards, inactive users.

Acceptance criteria:

- A viewer cannot create assets or confirm logs.
- An expired access token is rejected; refresh rotates and invalidates the old token.
- Logout revokes the refresh token.
- Failed logins are rate-limited and audit-logged without passwords.
- No user email or unnecessary personal data is stored.

Status: **Complete 2026-11-25.** The viewer asset/confirm guard is enforced by the RBAC dependency and is exercised by the Phase 4 tests.

## 6. Phase 4 — Core backend modules

Objectives:

- Implement assets, health logs, photos, tickets, maintenance, notifications, campuses, and audit APIs.
- Enforce the draft → confirm → ticket workflow.
- Integrate private object storage.

Deliverables:

- Asset CRUD with PostGIS location, validation, filters, pagination, soft deactivation.
- Health-log draft creation with photo upload, validation, privacy blur, checksum/pHash.
- AI suggestion hook (returns unavailable if no model).
- Human confirmation and correction flag.
- Automatic ticket + notification + audit creation for `blocked`/`overflow`.
- Ticket lifecycle and timeline.
- Maintenance records.
- Signed photo URLs.
- Repository/service/model/schema structure with business logic outside routers.
- Tests: permissions, validation, persistence, confirmation, ticket creation, upload failures, duplicate asset code, transaction rollback.

Acceptance criteria:

- End-to-end API flow works without AI: create asset → draft log with photo → confirm manual label → ticket created.
- Restarting the backend preserves all records and photos.
- A second confirmation cannot create a second ticket.
- A failed photo upload does not leave a log without a primary photo.
- Only confirmed logs appear in history/analytics inputs.

Status: **Complete 2026-11-27.** Phase 4 APIs, photo storage, confirmation workflow, ticket/notification/audit creation, maintenance, permissions, tests, and Compose restart persistence are verified. AI remains unavailable by design.

## 7. Phase 5 — Frontend foundation

Objectives:

- Scaffold React + Vite PWA; implement design system, routing, auth, and role-aware layouts.
- Connect login/register/me to the backend.

Deliverables:

- Frontend project with folder structure from the architecture.
- Design tokens, responsive layout, navigation, accessible form components.
- Auth context, Axios client, token refresh interceptor.
- Login/register pages, protected routes, role-based navigation.
- Viewer, field-user, and admin dashboards with real summary data.
- Loading/empty/error/success states.
- PWA manifest and service worker baseline.
- Frontend tests for auth and critical guards.

Acceptance criteria:

- Login/logout/refresh works end to end.
- Refreshing the browser preserves the session appropriately.
- Unauthorized routes redirect; forbidden actions are hidden or disabled.
- No placeholder buttons that do nothing.
- Responsive layout works at phone and desktop widths.

Status: **Complete 2026-11-29.** React 19 + Vite 8 + TypeScript frontend, design system, auth context, in-memory access token with refresh interceptor and CSRF handling, guest/protected/role guards, login/register, role-aware dashboards, real-data assets/reports/tickets/users/audit pages, PWA shell, and 14 passing frontend tests are verified. Read-only Phase 5 pages intentionally exclude report submission, photo capture, map/GIS, ticket actions, and admin role/status editing.

## 8. Phase 6 — Reports, photos, and GIS integration

Objectives:

- Build report submission, camera/GPS capture, map display, and location filtering end to end.

Deliverables:

- Add-asset form with map click/geolocation and accuracy display.
- Health-log form: asset selection, camera/file upload, GPS, notes, AI suggestion, confirmation.
- Draft recovery/offline queue for basic failures.
- Leaflet map with OSM attribution, real assets, status markers, report popups, bbox/type/status filters.
- Asset detail/history page.
- Photo preview and signed URL handling.
- Integration tests for create asset → log → map/history.

Acceptance criteria:

- A field user can complete the full log workflow on a phone browser.
- The marker appears from persisted data after a reload.
- Location filtering returns only assets in the bbox/radius.
- Map never shows invented coordinates.
- No photo URL is public or permanent.

Status: **Complete 2026-11-30.** Asset registration with map click/geolocation, report submission with camera/file photos, IndexedDB draft recovery and manual upload, Leaflet/OpenStreetMap status map with campus/type/status/bbox filters, asset/report detail pages, signed-URL preview with authenticated fallback, lazy map chunks, and 22 passing frontend tests are verified. A live Playwright phone-viewport smoke passed login → map marker → reload persistence → asset detail → report detail → photo load; temporary user, campus, asset, log, photo, and stored object were removed. No backend migration or contract change was needed.

## 9. Phase 7 — AI/ML pipelines and integration

Status: **Implemented 2026-12-01; local demo artifact installed, real training data pending.** ONNX serving, AI endpoints, health-log suggestions, `rules-v1`/LightGBM risk scoring, risk persistence/ranking, DBSCAN hotspots, dHash duplicate scans, admin duplicate review UI, and training scripts are in place. A demo EfficientNet-B0 four-class model trained on noisy web images and a published binary blockage ONNX model load in Compose; both are marked demo and are not campus-validated. No real model metrics are claimed. LightGBM on macOS needs `brew install libomp`.

Objectives:

- Build training/evaluation pipelines and integrate model inference, risk scoring, hotspots, and duplicates.
- Keep unavailable-model states honest.

Deliverables:

- Classifier training pipeline: canonical class order, asset/date split, augmentation, class weights, checkpoints, metrics, ONNX export. Grad-CAM remains a follow-up.
- Classifier evaluation: macro-F1, per-class recall (including blocked/overflow), confusion matrix. Baseline/second-backbone/Grad-CAM remain optional follow-ups.
- ONNX Runtime classifier service loaded once; `/ai/classify`; draft integration.
- Risk pipeline: feature builder, rules baseline, LightGBM + logistic baseline, asset-disjoint split with optional holdout date, PR-AUC, top-10% asset recall, persist `risk_scores`.
- Rule-based cold-start scoring with explicit `rules-v1`.
- DBSCAN hotspots and duplicate asset/photo candidate generation.
- Admin duplicate review API/UI.
- Tests use fixtures; synthetic smoke artifacts/metrics are never reported as real results.

Acceptance criteria:

- Training scripts validate splits with `--dry-run`; real artifact production awaits labelled campus data. The current local demo artifact is for UI walkthroughs only.
- Class order is verified in tests and sidecar validation.
- API returns `ai_status: unavailable` gracefully when no ONNX file exists.
- Risk scoring falls back to `rules-v1` with no fake LightGBM version.
- Hotspot/duplicate endpoints are deterministic on fixtures and never auto-delete.
- Metrics are reproducible and clearly labeled with dataset provenance.

## 10. Phase 8 — Analytics, weather, notifications

Status: **Implemented 2026-12-01; live SMTP/Open-Meteo verification pending.** Open-Meteo caching/refresh, confirmed-log analytics, coverage configuration, bounded admin exports, SMTP email delivery with retries, APScheduler jobs with an advisory-lock guard, Chart.js analytics, notification center, and campus coverage editing are in place. External providers are tested with mocks; no live credentials were used.

Objectives:

- Add dashboards, coverage/response metrics, weather ingestion, alerts, and scheduled jobs.

Deliverables:

- [x] Analytics endpoints: summary, coverage, trends, class distribution, response times, logging speed, risk ranking.
- [x] Chart.js dashboards and risk list.
- [x] Open-Meteo weather ingestion with caching, timeouts, staleness, and attribution.
- [x] SMTP email notifications with retry limits; Telegram remains optional/not implemented.
- [x] APScheduler jobs: daily risk, overdue tickets, weather refresh, email delivery, weekly corrections export, with an advisory-lock guard.
- [x] Notification center and read state.
- [x] Coverage denominator configuration and honest `configuration_required` response when missing.
- [x] Tests with mocked weather/SMTP and job idempotency.

Acceptance criteria:

- Dashboard charts use API data and update after new logs.
- Weather failure does not break the app or erase last good data.
- Blocked/overflow confirmation creates an in-app notification and attempts email.
- Daily job writes risk scores and is audited.
- Coverage is `null` when no denominator is configured; no invented percentage.

## 11. Phase 9 — Full integration and security hardening

Status: **Complete 2026-12-02; Phase 10 deployment tooling in progress, dataset acquisition pending.** `/tickets/:ticketId` supports acknowledge/resolve/close, comments, admin assignment/priority/due/description editing, and maintenance creation; asset detail pages expose maintenance creation. `/admin/users` supports server-enforced role and active-state editing. Trusted-proxy handling, the Redis-backed shared rate limiter with multi-worker startup, CORS/header tightening, an authorization matrix test suite, and an accessibility pass are in place. Every action uses the real Phase 4 API with success/error states and role-gated controls.

Objectives:

- Connect every frontend module, verify authorization, fix integration issues, and review security.

Deliverables:

- [x] Admin pages: users, campuses, asset types, duplicates, audit log, exports.
- [x] Ticket management UI for field users/admins.
- [x] Maintenance UI.
- [ ] End-to-end workflow tests (manual + automated where feasible).
- [x] Authorization matrix tests for every role (`test_authorization_matrix.py`).
- [x] File-upload abuse tests (type, size, corrupt image) — covered in backend Phase 4 tests.
- [x] CORS/security-header review; trusted-proxy handling; worker guard.
- [x] Secrets scan and dependency audit follow-up (Pillow upgraded; no-fix `python-jose`/`ecdsa` advisories tracked).
- [x] Error-state review across the UI for Phase 9 actions.
- [x] Accessibility pass.
- [x] Admin role/status editing UI (server-enforced guards).
- [x] Shared Redis rate-limit store before multi-worker deployment.

Acceptance criteria:

- No dead buttons or fake success paths.
- Every role sees only permitted actions/data.
- All critical workflows persist after restart.
- No secrets in the repository or logs.
- Security checklist signed off in `PROJECT_STATUS.md`.

## 12. Phase 10 — Testing, Docker, CI, deployment, docs

Status: **In progress 2026-12-08.** Backend (124 tests) and frontend (35 tests) suites, frontend nginx Dockerfile, full Compose stack with health checks, CI workflow, Postman collection, Locust load test, deployment runbook, and backup/restore runbook are in place. DB and object-storage restores were rehearsed into scratch targets. A Vercel-hosted demo is live at `https://campus-water-portal.vercel.app` with the FastAPI backend and nginx gateway on Railway; a verified CI run still requires a remote.

Objectives:

- Finish automated tests, packaging, deployment instructions, and final documentation.

Deliverables:

- [x] Backend unit/integration tests; frontend critical-path tests.
- [x] Postman collection; Locust smoke load test.
- [x] Dockerfiles for backend/frontend; full Docker Compose; health checks.
- [ ] GitHub Actions: lint, tests, build, dependency/security scan (workflow added; not yet run remotely).
- [x] Deployment runbook for a free-tier host; Vercel frontend + Railway backend deployed.
- [x] Backup/restore runbook.
- [x] Final README and operator docs.
- [x] Metrics report templates that distinguish measured vs unavailable data (`docs/METRICS_REPORT_TEMPLATE.md`).

Acceptance criteria:

- [x] `docker compose up --build` starts a working local stack.
- [ ] CI passes on a clean checkout (workflow not yet executed remotely).
- [x] Migrations run from empty DB and from the previous release.
- [x] Documented commands work without hidden manual steps.
- [ ] Final report includes only verified metrics and clearly labels demo/unavailable states.

## 13. Critical path and dependencies

```text
Phase 1 approval
  -> Phase 2 DB/PostGIS + backend skeleton
  -> Phase 3 auth
  -> Phase 4 core API (assets/logs/tickets/storage)
  -> Phase 5 frontend auth/shell
  -> Phase 6 GIS + report workflow
  -> Phase 7 AI/ML integration (can start model training earlier in parallel)
  -> Phase 8 analytics/jobs/weather
  -> Phase 9 hardening
  -> Phase 10 tests/deploy/docs
```

Parallelizable work:

- Classifier training/data collection can start once the labelling guide and storage exist.
- Risk feature builder can start once confirmed logs and weather data exist.
- Frontend design system can start with Phase 3 API stubs, but must connect to real APIs before Phase 6 exit.
- Documentation and test data can be prepared alongside implementation.

## 14. Definition of done (per phase)

- Code compiles/imports and the affected services start.
- Migrations apply forward and backward on a clean database.
- Tests for the new behavior pass; existing tests still pass.
- No secrets or generated artifacts are committed.
- `PROJECT_STATUS.md` is updated with commands, tests, known issues, and next step.
- The app remains runnable end to end for completed workflows.
- AI metrics are never invented or presented without provenance.

## 15. Resuming in a later session

1. Read `PROJECT_STATUS.md`.
2. Read this roadmap and the relevant design docs.
3. Inspect the current code and `git status` if the repo is initialized.
4. Run the documented setup/tests before adding features.
5. Continue from the first unchecked item; do not redo completed work.

## 16. Approval gate

Phase 2 does not start until the user approves this plan and resolves or accepts the defaults in Section 17.

## 17. Decisions requiring user confirmation

| Question | Default if no objection |
|---|---|
| Self-registration policy | Public registration creates `viewer`; admin promotes |
| Local services | Docker Compose preferred; native Homebrew fallback if Docker unavailable |
| Refresh-token storage | HttpOnly secure cookie where deployment allows; otherwise documented sessionStorage fallback |
| Campus identity/boundary | Administrator supplies real values; no invented defaults |
| Initial admin account | Bootstrap CLI with prompted/env password |
| Email alerts in local demo | Disabled unless SMTP configured; in-app notifications always work |
| Optional modules | Not in MVP; add only after core acceptance |
