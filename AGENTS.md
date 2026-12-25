# AGENTS.md

## Repository state

- Current state: Phases 1–9 are complete. Phase 10 deployment tooling is in progress: the public frontend is on Vercel at `https://campus-water-portal.vercel.app`, the FastAPI/PostGIS backend runs on Railway, and the Railway nginx gateway remains at `https://frontend-production-9bd7f979.up.railway.app` for the `/api` rewrite and large direct uploads. A CI workflow, Postman collection, Locust load test, deployment/backup runbooks, and a Redis-backed shared rate limiter are added; the DB and object-storage restores were rehearsed into scratch targets. Remaining Phase 10 work is running CI remotely. Dataset acquisition remains; do not begin it without user confirmation. A local demo photo classifier (EfficientNet-B0 on 62 noisy web images) and a published binary blockage ONNX model are installed under `backend/ml_artifacts`; they are demo-only, not campus-validated, and must never be reported as campus results. Real campus datasets, a LightGBM artifact, campus metrics, and live SMTP/Open-Meteo verification do not exist. There is no git repo initialized in this directory.
- Before any implementation work, read `PROJECT_STATUS.md` and `IMPLEMENTATION_ROADMAP.md`. Dataset acquisition remains; do not begin it without user confirmation. The design docs remain a plan for later phases, not proof that those features run.
- Local toolchain: Docker/Compose are installed via Colima; start it with `colima start`. Use the Python 3.11 virtualenv at `backend/.venv` or the Python 3.11 container. Node `24.21.0`/npm `11.19.0` run the frontend; `frontend/` is a Vite app on `127.0.0.1:5173` with `/api` proxied to `127.0.0.1:8001`. The Compose frontend serves the built app through nginx on `127.0.0.1:8080` (`.env` `FRONTEND_PORT`) and proxies `/api` to `backend:8000`. Compose maps PostgreSQL/PostGIS to host port `5433` because native PostgreSQL 18 occupies `5432`, and maps the backend to `8001` because another local app occupies `8000`; `.env` controls `BACKEND_PORT`. MinIO uses `9000/9001`.
- The PDF is the authoritative spec. If a tool cannot read PDFs, extract it with:
  ```sh
  python3 -m pip install pypdf
  python3 -c "from pypdf import PdfReader; r=PdfReader('Campus_Water_AI_Project_Plan.pdf'); print('\n'.join(p.extract_text() for p in r.pages))"
  ```
- Code snippets in the PDF (Sections 8.2-8.4) were "syntax-checked but not run on real data." Treat them as starting points, not verified implementations.

## Intended architecture (from the plan)

- FastAPI (Python 3.11) + Pydantic + Uvicorn backend; PostgreSQL + PostGIS; React + Vite PWA with Leaflet/OpenStreetMap and Chart.js.
- Photo classifier: EfficientNet-B0 (ImageNet transfer learning), exported to ONNX and served with ONNX Runtime inside FastAPI on CPU.
- Risk model: LightGBM classifier scored daily by APScheduler; rainfall features from Open-Meteo.
- Storage: Supabase Storage or S3-compatible bucket (MinIO locally); DB stores only photo paths.
- Deploy with Docker Compose; tests with pytest; experiments tracked with MLflow.
- Core modules: (1) 4-class photo health classifier, (2) blockage risk model, (3) DBSCAN hotspots + perceptual-hash duplicate checks.
- Optional only: YOLO debris detector, read-only text-to-SQL assistant, Sentinel-2 NDWI water-body finder.

## Non-negotiable constraints

- Software only: no sensors, microcontrollers, cameras, or custom hardware.
- AI is advisory: a human always confirms the photo label and ticket. Confidence below ~0.70 goes to review; choose the threshold on validation data.
- Split train/validation/test by asset and date, never by photo; suggested 70/15/15 assets. Photo-level splitting leaks data and inflates scores.
- `torchvision.datasets.ImageFolder` yields alphabetical class order: `blocked, clear, overflow, partial`. Keep this order in training, ONNX export, and serving.
- Label definitions (p. 5): `clear` = open path/no debris; `partial` = up to ~half obstructed or slow flow; `blocked` = mostly/fully obstructed, water backing up; `overflow` = water above drain/bank or pond spilling.
- Risk model cold start: use the original rule-based score until enough positive rows exist. Synthetic rows may test code, but must be labelled synthetic and never reported as results.
- Privacy/safety: blur faces and number plates before storage; store only login name and role; photograph from a safe distance.
- Licensing: verify each dataset's licence; Ultralytics YOLO is AGPL-3.0; Open-Meteo requires credit; OpenStreetMap requires attribution.
- Honest reporting: held-out campus test set split by asset/date; report per-class recall for `blocked` and `overflow`, not only overall accuracy; report macro-F1, PR-AUC, and recall in the top 10% of risk-ranked assets.

## Implemented schema

- Initial migration `backend/alembic/versions/8d6f5e52bf5d_initial_schema.py` creates PostGIS and all Phase 2 tables.
- `health_logs` includes `ai_label`, `ai_conf`, `model_version`, and `label_corrected`.
- `risk_scores` has PK `(asset_id, scored_at)`, `top_factors JSONB`, and `model_version`.
- Risk features: `days_since_inspect`, `blocked_count_90d`, `last_status_code`, `rain_3d_mm`, `rain_7d_mm`, `asset_type_code`; target `blocked_or_overflow_next_7d`.
- The PostGIS geocoder/topology extensions are intentionally not installed; database `search_path` is `public` so Alembic does not see PostGIS system tables. `docker/init/99-postgis-settings.sh` enforces this on fresh volumes.
- Phase 3 added no migration. It uses the existing `users`, `refresh_tokens`, and `audit_logs` tables.
- Phase 4 added no migration. It uses the existing asset, health-log, photo, ticket, maintenance, notification, and audit tables.
- Phase 5 added no migration or backend schema change. It consumes the Phase 3/4 API contracts.
- Phase 6 added no migration or backend schema change. It consumes the Phase 4 asset, GeoJSON, health-log, photo, history, ticket, and maintenance contracts.
- Phase 7 added no migration or backend schema change. It uses the existing `risk_scores`, `weather_daily`, `duplicate_candidates`, health-log, photo, and audit tables.
- Phase 8 adds `campuses.total_known_assets` (migration `9a1b2c3d4e5f`) and `notifications.attempts` (migration `c4d5e6f7a8b9`). Phase 10 widens `health_logs.model_version` and `risk_scores.model_version` to 120 characters (migration `d5e6f7a8b9c0`). Current head is `d5e6f7a8b9c0`.

## Implemented authentication invariants

- New password hashes use Argon2id through passlib; bcrypt verification remains for old hashes. Password policy is 10–128 characters, not whitespace-only.
- Access tokens are 30-minute HS256 JWTs with `sub`, `role`, `type`, `pwd` (password-hash fingerprint), `iss`, `iat`, `exp`, and `jti`.
- Refresh tokens are 7-day opaque random values stored only as SHA-256 hashes. They are sent only in an HttpOnly `refresh_token` cookie scoped to `/api/v1/auth`, rotate on every refresh, and are revoked on logout/password change/deactivation.
- Refresh and logout require a double-submit `csrf_token` cookie plus `X-CSRF-Token` header.
- A revoked refresh token reused triggers revocation of all active refresh tokens for that user.
- Role guards are server-side. Admin user management prevents self-deactivation/self-demotion.
- Audit events store actor, action, entity, request id, IP/user agent, and sanitised details; never passwords or raw tokens.
- Rate limits are sliding windows. The default in-memory store is single-process; set `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` for a shared store. The app refuses `WEB_CONCURRENCY>1` unless the Redis store is configured. Health-log creation is limited to 30/hour/user.

## Implemented Phase 4 invariants

- Assets are created by field users/admins; only the creator or an admin can edit; only admins can soft-deactivate.
- Health-log drafts require 1–5 photos. Uploads are JPEG/PNG/WebP, max 10 MB each, and are decoded before storage.
- Photo processing strips EXIF by re-encoding, stores only SHA-256/dHash and the object key in PostgreSQL, and serves short-lived signed URLs. Authenticated content streaming is a fallback.
- Uploaded photos are downscaled to at most `photo_max_dimension` (default 2048 px) before privacy blur, encoding, and AI classification; this bounds memory on large phone photos. The AI-only endpoint applies the same cap after decode.
- Privacy blur is best-effort with OpenCV Haar cascades for frontal faces and Russian-style number plates; it is not guaranteed for every face or plate.
- At Phase 4 completion, AI was an unavailable hook; Phase 7 now adds advisory classifier serving. Every label remains human-confirmed and `needs_review=true` when confidence is low or no model is available.
- A second confirmation returns `409 ALREADY_CONFIRMED`. Rejected logs cannot be confirmed. Low-confidence AI suggestions require `confirm_anyway=true` once a model exists.
- Confirming `blocked` or `overflow` creates exactly one ticket, notifies active admins and the reporter, and writes audit events.
- Viewers see only confirmed logs. Field users see confirmed logs plus their own pending/rejected logs. Photos inherit health-log visibility.
- Ticket lifecycle timestamps use database time to avoid clock-skew check violations. Only admins assign/close; only admins or the assignee acknowledge/resolve/comment.
- Maintenance records are created by field users/admins; the creator or an admin can edit. Audit logs are admin-only.

## Implemented Phase 5 invariants

- The access JWT is held in memory only; it is never written to `localStorage` or `sessionStorage`.
- The refresh token remains an HttpOnly cookie scoped to `/api/v1/auth`. The frontend reads only the JS-visible `csrf_token` cookie and sends it as `X-CSRF-Token` on refresh/logout.
- A `401` from a normal API call triggers at most one refresh attempt; auth endpoints are excluded from the retry loop. A failed refresh dispatches `auth:expired` and clears the in-memory token.
- Logout clears local auth state even when the server logout call fails.
- Guest, protected, and role guards are client-side UX only; the backend remains the authority. Admin navigation and routes are hidden/redirected for non-admins.
- Data pages call real API endpoints and render loading, empty, error, and success states. There are no placeholder action buttons.
- Phase 5 pages were read-only; Phase 6 adds asset registration, report submission/photo capture, map/GIS, and report review. Phase 9 adds ticket lifecycle, comments, assignment, maintenance UI, and admin role/status editing.
- The Phase 5 PWA cached the app shell only; Phase 6 adds an IndexedDB draft queue with manual resume/upload.


## Implemented Phase 6 invariants

- Routes `/assets/new` and `/reports/new` are available to admins and field users; viewers remain read-only and are redirected away from mutation routes.
- Asset registration supports map-click selection, browser geolocation, optional accuracy display, campus/type selection, and real API validation. A map requires a campus centre or a captured point; no fallback coordinate is invented.
- Report submission supports asset selection, 1–5 JPEG/PNG/WebP photos from camera or file input, observed time, optional GPS, notes, and human final status. A blocked/overflow confirmation creates at most one ticket through the existing backend workflow.
- The AI suggestion panel is honest: it reports `unavailable` until a real model exists. Low-confidence `confirm_anyway` remains gated on an available suggestion.
- Draft reports and queued photo blobs are stored in IndexedDB under `campus-water-portal` / `report-drafts`, not `localStorage`. Drafts never store access or refresh tokens. Uploads are resumed manually; there is no background sync. Shared-device users must delete drafts.
- `/map` reads `/api/v1/assets/geojson`, shows OpenStreetMap tiles with visible OSM attribution, renders status-colored markers and popups, and supports campus/type/status plus explicit map-bounds (`bbox`) filtering. Map centre comes only from the campus centre or persisted asset data.
- `/assets/:assetId` shows the asset record, map location, confirmed history, tickets, and maintenance. `/reports/:reportId` supports review, confirm, and reject while preserving the human-review loop.
- Photo preview uses the short-lived signed URL first and authenticated `/api/v1/photos/{id}/content` as fallback. No public or permanent photo URL is exposed.
- Map-heavy routes are lazy-loaded so Leaflet is split from the initial app bundle.
- Frontend tests cover bbox helpers, draft persistence/submission, report submission, asset creation, and Phase 6 page rendering.

## Implemented Phase 7 invariants

- Canonical classifier order is `blocked, clear, overflow, partial` in contracts, training, ONNX export, and serving. Never reorder classes.
- `/api/v1/ai/classify` is stateless and authenticated to field users/admins. `/api/v1/ai/models` exposes availability, version, demo flag, provenance, metrics, and error; `/api/v1/ai/reload` is admin-only and audited.
- A missing or failed classifier returns `AI_UNAVAILABLE`/`unavailable`; health-log drafts remain usable with manual labels. AI suggestions never bypass human confirmation or the low-confidence `confirm_anyway` gate.
- Model sidecars are required for provenance. Photo-classifier metadata must match canonical classes; risk metadata must match the six feature names. No fake model versions are written.
- Risk scoring uses `rules-v1` until a valid LightGBM artifact is installed. Feature order is `days_since_inspect, blocked_count_90d, last_status_code, rain_3d_mm, rain_7d_mm, asset_type_code`; no-inspection sentinel is 365 days.
- Missing weather rows score 0 mm but are recorded in `risk_scores.features.provenance.data_quality`; do not silently invent weather.
- Risk runs upsert one row per active asset per timestamp in one transaction. Only admins trigger runs; authenticated users can read ranking/latest scores/model metadata.
- DBSCAN hotspots use confirmed `blocked`/`overflow` logs with haversine distance and deterministic ordering. No ticket or asset is changed by clustering.
- Duplicate scans compare photo dHash Hamming distance and nearby assets. Candidates are advisory, admin-reviewed, and never auto-deleted. Only admins can list/scan/review.
- `/admin/duplicates` is admin-gated. Preview URLs remain short-lived signed URLs; no public/permanent photo URL is introduced.
- Training splits are asset-disjoint (optional holdout date), never photo-level. Risk training refuses insufficient positives/negatives. Synthetic/fixture metrics must never be reported as real results.
- Real artifacts are configured via `PHOTO_CLASSIFIER_ONNX_PATH` and `RISK_MODEL_PATH`; `/api/v1/ai/models` and `/meta` must stay honest when they are absent.

## Implemented Phase 8 invariants

- Analytics and coverage count confirmed logs only. Coverage uses `campuses.total_known_assets`; when it is unset, coverage is `null` with `configuration_required: true`, never an invented denominator.
- Weather comes from Open-Meteo into `weather_daily` with source timestamps and stale/missing states. Refresh is admin-only and audited. Failures retain the last good cache; missing days score 0 mm but record provenance.
- Analytics endpoints are `summary`, `coverage`, `trends`, `class-distribution`, `response-times`, and `logging-speed`. Exports are admin-only, bounded, audited, and return CSV/JSON with row/truncation headers.
- Exports never include secrets, password hashes, refresh tokens, or photo bytes. Corrections exports contain labelled metadata only.
- Email notifications are queued as notification rows; SMTP is attempted after commit and failures stay `failed` with sanitized errors. Delivery is skipped unless SMTP is configured. In-app notifications always work.
- Scheduled jobs are disabled unless `SCHEDULER_ENABLED=true`. Weather refresh, daily risk, overdue checks, email delivery, and weekly corrections export use a PostgreSQL advisory lock so only one process schedules them. Overdue checks dedupe within 24 hours.
- `/analytics` is authenticated; exports are admin-only. `/notifications` is per-user and read-state scoped. `/admin/campuses` is admin-gated.
- Chart.js is an addition, not a replacement for real API data. Do not fabricate trend points or coverage values.
- The export rate limiter shares the configured backend; with `RATE_LIMIT_BACKEND=redis` it is safe across multiple API workers.

## Implemented Phase 9 invariants

- `/tickets/:ticketId` is backed by the existing ticket detail/timeline/update/lifecycle endpoints. Viewers are read-only; assigned field users can acknowledge/resolve/comment/add maintenance; admins can additionally assign, edit priority/due/description, close, and cancel.
- Ticket assignment choices are limited to active field users/admins, and role labels render `field_user` as "Field user" via `roleLabel`.
- Maintenance creation calls the real `createMaintenance` API (activity, performed-at, notes) and is available to non-viewers on ticket and asset detail pages. No backend contract changed.
- No dead buttons or fake success paths: every Phase 9 action awaits the real API and surfaces success/error state.
- `/admin/users` supports admin role and active-state editing through `PATCH /api/v1/users/{id}`. Self-demotion, self-deactivation, and removing the last active admin are rejected by the server and surfaced in the form; it is not a client-only guard.
- `TRUSTED_PROXY_IPS` controls `X-Forwarded-For` parsing: the header is ignored unless the direct peer is a configured proxy, and the resolved client walks the chain from the right skipping trusted hops. Invalid trusted-proxy entries fail startup.
- CORS is restricted to configured origins with explicit methods and headers. Security headers include `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `X-Permitted-Cross-Domain-Policies`, and `Cross-Origin-Opener-Policy`; HSTS is production-only.
- The rate limiter supports a Redis-backed sliding window (`RATE_LIMIT_BACKEND=redis`, `REDIS_URL`); `validate_runtime_settings` refuses `WEB_CONCURRENCY>1` only when the shared store is not configured. The Compose `redis` service backs the local multi-worker setup.
- Accessibility: `AppLayout` has a skip link to `#main-content` (focusable `main`), the mobile nav exposes `aria-expanded`/`aria-controls`, loading panels use `aria-live="polite"`, and global CSS honors `prefers-reduced-motion`.
- Dependency audit: `npm audit --omit=dev` is clean. Pillow is `13.0.0`; photo dHash uses `tobytes()` rather than the deprecated `getdata()`. `python-jose`/`ecdsa` no-fix advisories remain tracked.

## Implemented Phase 10 invariants

- The frontend production image builds with Node 24 and serves static assets from nginx 1.27; `/api/` proxies to `backend:8000` (resolved per request so backend restarts do not stale the upstream), SPA routes fall back to `index.html`, hashed assets are cache-immutable, and `sw.js` is no-cache. The gateway allows up to 100 MB request bodies and 120-second proxy reads for photo uploads.
- The Compose `frontend` service publishes `${FRONTEND_PORT:-8080}:80` and waits for the backend health check. `.env.example` carries `FRONTEND_PORT=8080`.
- The Compose `redis` service provides the shared sliding-window limiter; `docker-compose.yml` runs the backend with `--workers ${WEB_CONCURRENCY}` when it is above 1 and keeps `--reload` otherwise.
- CI (`.github/workflows/ci.yml`) runs backend lint/tests against PostGIS + MinIO services, frontend typecheck/test/build, and a Compose image build. It has not run on a remote yet.
- `postman/Campus-Water-Portal.postman_collection.json` logs in and stores the access token for read-only API checks; `load/locustfile.py` is a read-only Locust smoke test.
- `scripts/seed_demo.py` populates clearly-labelled synthetic demo data through the real API for UI walkthroughs. Never treat its photos, risk scores, or counts as real data or model results.
- Vercel serves the public frontend and rewrites `/api/(.*)` to the Railway nginx gateway; a filesystem handler keeps static assets and SPA fallback correct. The Railway gateway proxies `/api` to `backend.railway.internal:8000`.
- Railway deployment uses a PostGIS database service, managed Redis, a Railway S3-compatible bucket, and private networking. The backend binds IPv6 (`BIND_HOST=::`); the frontend nginx template uses Railway's private DNS resolver (`[fd12::10]`). Run the backend with `WEB_CONCURRENCY=1` on the current Railway memory limit; two workers load duplicate ONNX models and risk OOM during photo processing.
- `VITE_UPLOAD_BASE_URL` points the browser's health-log upload directly at the Railway gateway (`https://frontend-production-9bd7f979.up.railway.app/api/v1`) so multi-MB reports bypass the Vercel edge. The normal API remains relative through Vercel. This env is build-time; rebuild the Vercel deployment after changing it.
- `docs/DEPLOYMENT.md` and `docs/BACKUP_RESTORE.md` document the local stack, Railway deployment, production checklist, and DB + object-storage backup/restore. The DB dump/restore was rehearsed into a scratch database; the object-storage mirror/restore was rehearsed into a scratch bucket with matching SHA-256 digests.

## Working expectations

- Phases 5–9 are implemented and verified to the extent possible without real data; Phase 10 tooling is added and a Vercel-hosted demo with a Railway gateway is live. Dataset acquisition remains; continue only with user confirmation. Preserve auth/RBAC, the human-review loop, object permissions, draft privacy, OSM attribution, AI-advisory behavior, analytics honesty, and holdout/metrics rules.
- Run `.venv/bin/pytest`, `.venv/bin/ruff check .`, and `.venv/bin/ruff format --check .` from `backend/` before declaring backend changes complete. The backend suite currently has 124 passing tests.
- Run `npm run typecheck`, `npm test`, and `npm run build` in `frontend/` before declaring frontend changes complete. The frontend suite currently has 35 passing tests; the production build is code-split so Leaflet and Chart.js are not in the initial chunk.
- The Compose smoke test covers create campus → asset → photo upload → confirm → ticket/notification/audit → backend restart → persistence. The Phase 6 browser smoke covers login → map marker → reload persistence → asset/report detail → photo load on a phone viewport. Phase 8 external providers are tested with mocks unless SMTP/Open-Meteo are configured. Clean up temporary smoke data, users, and stored objects afterward.
- Run `PYTHONPATH=backend backend/.venv/bin/python ml/training/classifier.py --manifest ... --dry-run` and the risk equivalent to validate splits without training. Training requires `ml/requirements.txt`; on macOS LightGBM needs `brew install libomp`.
- Never commit datasets, trained artifacts, or synthetic metrics. Keep artifacts outside the repository or under an ignored local directory.
- Keep Compose port mappings and `.env` aligned: DB host `5433`, backend host `8001` on this machine, MinIO `9000/9001`, frontend dev server `5173`, frontend container `8080`. Keep jobs disabled by default unless the scheduler is intended; keep `SMTP_*` unset in local tests.
- The frontend production audit is clean (`npm audit --omit=dev`). The dev toolchain has 4 moderate advisories through `vite-plugin-pwa`/`workbox-build`/`glob`/`minimatch`; do not force-downgrade the PWA plugin without checking Vite 8 compatibility. `pip-audit` still reports no-fix `python-jose`/`ecdsa` advisories; track upstream.
- Do not skip the human-review loop, invent metrics, or present synthetic rows as results. Campus assets, labelled photos, and model artifacts are still prerequisites for real training.
- Target outcomes: >=90% of assets logged, >=95% geotags within 5 m, macro-F1 ~0.80, blocked/overflow recall ~0.85, and measurable reduction in ticket response time versus a recorded baseline.
- Reference sections: architecture p. 3, stack pp. 3-4, datasets pp. 4-6, models p. 7, code starters pp. 8-10, metrics p. 11, risks p. 13.
