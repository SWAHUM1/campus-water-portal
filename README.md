# Campus Water Body and Drainage Health Log Portal

Software-only campus water and drainage reporting portal.

Current status: **Phase 9 complete; Phase 10 deployed on Render (free tier) with both the frontend and backend hosted from this repository**. The backend includes ONNX Runtime classifier serving, advisory AI endpoints, `rules-v1` plus LightGBM risk scoring, DBSCAN hotspots, perceptual-hash duplicate review, Open-Meteo weather ingestion, analytics/coverage/export endpoints, SMTP email delivery with retries, trusted-proxy handling, and APScheduler jobs with a single-scheduler advisory lock. The React/Vite PWA provides login/register, role-aware navigation, real-data dashboards and list pages, phone-friendly report submission with an IndexedDB draft queue, asset registration, the Leaflet/OpenStreetMap view, an admin duplicate-review page, Chart.js analytics, a notification center, campus coverage settings, and ticket/maintenance/admin-user management. A frontend nginx image, CI workflow, Postman collection, Locust load test, and deployment/backup runbooks are included. The public demo is at https://campus-water-portal.onrender.com; its `/api/*` requests proxy to the backend at https://campus-water-portal-api.onrender.com, and large direct uploads go straight to that backend. Real datasets and trained model artifacts are still not included; the bundled photo classifier and blockage model artifacts are demo-only and not campus-validated.

## Stack

- Python 3.11, FastAPI, Pydantic, SQLAlchemy 2, Alembic
- PostgreSQL 16 + PostGIS 3.4
- MinIO (S3-compatible local object storage)
- Redis 7 (shared sliding-window rate limiter for multi-worker runs)
- Docker Compose through Colima on this machine
- React 19 + Vite 8 + TypeScript frontend with React Router, Axios, Leaflet/react-leaflet, `idb-keyval`, Vitest, and `vite-plugin-pwa`
- ONNX Runtime 1.32 (classifier serving), LightGBM 4.7 + scikit-learn 1.9 (risk scoring/hotspots)
- APScheduler 3.11 (scheduled jobs) and Chart.js 4 (analytics charts)

## Local ports

| Service | Host port | Notes |
|---|---:|---|
| PostgreSQL/PostGIS | 5433 | Host port 5432 is occupied by native PostgreSQL 18 |
| MinIO API | 9000 | |
| MinIO console | 9001 | |
| Backend API | 8001 | Host port 8000 is occupied by another local app; controlled by `BACKEND_PORT` |
| Frontend dev server | 5173 | Vite on `127.0.0.1`; `/api` proxied to `127.0.0.1:8001` |
| Frontend container | 8080 | nginx-served build; `/api` proxied to `backend:8000`; controlled by `FRONTEND_PORT` |
| API docs | http://127.0.0.1:8001/docs | |

## Start services

```sh
cp .env.example .env
docker compose up -d db minio minio-init
```

Run migrations and seed reference data:

```sh
docker compose run --rm backend alembic upgrade head
docker compose run --rm backend python -m app.db.seed
docker compose up -d backend
```

Full stack (backend + nginx frontend) at `http://127.0.0.1:8080`:

```sh
docker compose up -d --build
docker compose exec -T backend python -m app.db.seed
docker compose exec -T -e BOOTSTRAP_ADMIN_PASSWORD='change-this-password' \
  backend python -m app.cli.bootstrap_admin --username admin
```

See `docs/DEPLOYMENT.md` and `docs/BACKUP_RESTORE.md` for production and recovery steps. CI is defined in `.github/workflows/ci.yml`; the Postman collection is under `postman/`; the Locust load test is `load/locustfile.py`.

## Demo data (synthetic)

To populate every screen for a walkthrough, run the demo seeder against the running API:

```sh
backend/.venv/bin/python scripts/seed_demo.py
```

It creates a synthetic campus, 14 assets, 16 reports, four tickets in different states, maintenance records, notifications, audit events, risk scores, weather, duplicates, and a hotspot. It is idempotent enough to re-run. Demo accounts:

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `CampusWater!2026` |
| Field user | `field` | `FieldUser!2026` |
| Viewer | `viewer` | `ViewerUser!2026` |

This data is for UI testing only. It is not a dataset, not training data, and must never be reported as model results.

Verify:

```sh
curl http://127.0.0.1:8001/health
curl http://127.0.0.1:8001/health/ready
curl http://127.0.0.1:8001/api/v1/meta
```

`/health/ready` reports database, PostGIS, object storage, and model status. AI reports `unavailable` until a valid ONNX artifact and sidecar are installed; reporting remains manual. Risk scoring uses `rules-v1` until a valid LightGBM artifact is installed. Email and scheduled jobs are opt-in through `SMTP_*` and `SCHEDULER_ENABLED`; in-app notifications always work.

## Authentication quick start

Create the first admin:

```sh
docker compose run --rm -it -e BOOTSTRAP_ADMIN_USERNAME=admin backend \
  python -m app.cli.bootstrap_admin
```

Log in and use the access token:

```sh
curl -i -c cookies.txt -X POST http://127.0.0.1:8001/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"your-password"}'
```

The login response returns an access token and sets two cookies:

- `refresh_token`: opaque, HttpOnly, rotated on every refresh.
- `csrf_token`: readable by the frontend and required as `X-CSRF-Token` on refresh/logout.

```sh
CSRF=$(awk '$6 == "csrf_token" {print $7}' cookies.txt)
curl -b cookies.txt -c cookies.txt -X POST http://127.0.0.1:8001/api/v1/auth/refresh \
  -H "X-CSRF-Token: $CSRF"
```

Access tokens last 30 minutes; refresh tokens last 7 days and rotate. Set a strong `APP_SECRET_KEY` and `COOKIE_SECURE=true` behind HTTPS in deployment.

## Frontend

Node `24.21.0` and npm `11.19.0` are the local toolchain:

```sh
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. Vite proxies `/api` to the backend on `127.0.0.1:8001`, so start the backend first. Sign in with an admin created through the bootstrap CLI, or create a viewer account from the registration page when `ALLOW_SELF_REGISTRATION=true`.

The access JWT stays in memory only. The refresh token remains an HttpOnly cookie; the frontend reads the JS-visible `csrf_token` cookie and sends it as `X-CSRF-Token` on refresh/logout. A `401` from a normal API call triggers at most one refresh attempt.

Field users and admins can register assets at `/assets/new`, submit reports at `/reports/new`, review reports at `/reports/:id`, and inspect assets at `/assets/:id`. Ticket detail lives at `/tickets/:ticketId`, where viewers are read-only, assigned field users can acknowledge/resolve/comment/add maintenance, and admins can additionally assign, edit priority/due/description, close, and cancel. The map at `/map` reads persisted GeoJSON from `/api/v1/assets/geojson`, shows OpenStreetMap tiles with required attribution, and supports campus/type/status plus explicit map-bounds filtering. `/analytics` shows coverage, trends, class distribution, response times, logging speed, and the latest risk ranking; `/notifications` is the notification center; `/admin/campuses` configures the coverage denominator. Map-heavy and Chart.js routes are lazy-loaded so Leaflet and Chart.js stay out of the initial bundle.

Report drafts and queued photo blobs live in IndexedDB (`campus-water-portal` / `report-drafts`), not `localStorage`; they never contain auth tokens. Uploads resume manually from the reports page after reconnect. The service worker caches the app shell only; there is no background sync, so shared-device users should delete drafts they no longer need. Photos are previewed through short-lived signed URLs with authenticated content streaming as fallback; no public or permanent photo URL is exposed. Admins can edit roles and account activation on `/admin/users`; the server blocks self-demotion, self-deactivation, and removing the last active admin.

## Core API quick start

After creating an admin and logging in, the core workflow is:

1. `POST /api/v1/campuses` and `GET /api/v1/asset-types` (admin writes; reads are authenticated).
2. `POST /api/v1/assets` with a campus, asset type, and WGS 84 point.
3. `POST /api/v1/health-logs` as `multipart/form-data` with 1–5 JPEG/PNG/WebP photos.
4. `PATCH /api/v1/health-logs/{id}/confirm` with `final_status` set to one of `blocked`, `clear`, `overflow`, or `partial`.
5. Confirming `blocked`/`overflow` creates a ticket, notifies active admins and the reporter, and writes audit events.
6. Use `/api/v1/tickets`, `/api/v1/maintenance-records`, `/api/v1/notifications`, and `/api/v1/audit-logs` for follow-up.

Photo objects are stored privately in MinIO/S3; PostgreSQL stores hashes and object keys. Signed photo URLs default to 5 minutes. AI suggestions are advisory and only appear when a valid classifier artifact is configured; every label remains human-confirmed.

Phase 7/8 endpoints:

- `POST /api/v1/ai/classify`, `GET /api/v1/ai/models`, admin `POST /api/v1/ai/reload`
- `GET /api/v1/risk/ranking`, `GET /api/v1/risk/scores/latest`, `GET /api/v1/risk/model`, admin `POST /api/v1/risk/run`
- `GET /api/v1/analytics/hotspots`
- Analytics: `GET /api/v1/analytics/summary`, `coverage`, `trends`, `class-distribution`, `response-times`, `logging-speed`; admin `GET /api/v1/analytics/exports`
- Weather: `GET /api/v1/weather/current`, `GET /api/v1/weather/history`, admin `POST /api/v1/weather/refresh`
- Admin duplicate review: `GET /api/v1/duplicates`, `POST /api/v1/duplicates/scan`, `PATCH /api/v1/duplicates/{id}`

Auth endpoints:

- `POST /api/v1/auth/register` (viewer self-registration, if enabled)
- `POST /api/v1/auth/login`
- `POST /api/v1/auth/refresh`
- `POST /api/v1/auth/logout`
- `GET /api/v1/auth/me`
- `PATCH /api/v1/auth/me/password`
- Admin user management under `/api/v1/users`

## Bootstrap the first admin

The command prompts for a password and never accepts a hardcoded default:

```sh
docker compose run --rm -it -e BOOTSTRAP_ADMIN_USERNAME=admin backend \
  python -m app.cli.bootstrap_admin
```

For non-interactive automation, set `BOOTSTRAP_ADMIN_PASSWORD` in the environment; do not commit it.

## Backend development

The backend must use Python 3.11:

```sh
cd backend
/opt/homebrew/bin/python3.11 -m venv .venv
.venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/alembic upgrade head
.venv/bin/python -m app.db.seed
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8001 --reload
```

## Tests and lint

The test harness creates and drops a dedicated `campus_water_test` database. PostgreSQL/PostGIS and MinIO must be running.

```sh
cd backend
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

Frontend checks:

```sh
cd frontend
npm run typecheck
npm test
npm run build
```

The backend suite currently has 124 passing tests; the frontend suite has 35. Frontend coverage includes auth restore/login/logout, refresh/CSRF handling, guest/protected/role guards, draft persistence, bbox helpers, report submission, asset creation, map rendering, detail pages, duplicate review, analytics charts, notifications, campus coverage settings, ticket lifecycle/maintenance actions, and admin role/status editing. Backend coverage includes an authorization matrix across roles plus trusted-proxy resolution, worker-guard, CORS, and security-header checks.

## ML training

The `ml/` workspace trains and exports the advisory models. It does not ship datasets or artifacts.

```sh
backend/.venv/bin/pip install -r ml/requirements.txt
PYTHONPATH=backend backend/.venv/bin/python ml/training/classifier.py \
  --manifest data/photo_manifest.csv --output-dir ml/artifacts/photo_classifier
PYTHONPATH=backend backend/.venv/bin/python ml/training/risk.py \
  --manifest data/risk_rows.csv --output-dir ml/artifacts/risk_model
```

Use `--dry-run` to validate asset-disjoint splits without training. The classifier export writes `photo_classifier.onnx` plus a required `.json` sidecar with class order, provenance, and metrics. Risk training refuses insufficient positives/negatives and writes `risk_model.txt` plus metadata. On macOS, LightGBM needs `brew install libomp`. Never report synthetic/fixture metrics as real results.

## Migrations

```sh
cd backend
.venv/bin/alembic current
.venv/bin/alembic upgrade head
.venv/bin/alembic downgrade base
.venv/bin/alembic check
```

The initial migration creates the PostGIS extension and all Phase 2 tables. Phase 8 adds `campuses.total_known_assets` and `notifications.attempts`. PostGIS geocoder/topology extensions are intentionally removed; the database search path is pinned to `public` so Alembic does not treat PostGIS system tables as application tables.

## Constraints

- AI is advisory; a human confirms every photo label and ticket.
- Class order is `blocked, clear, overflow, partial` everywhere.
- Do not report synthetic or invented metrics.
- Real campus boundaries, assets, photos, and model artifacts are not included.
- `.env` is ignored; `.env.example` contains development-only credentials and must not be used as production secrets.
- Refresh tokens are stored hashed and only sent in HttpOnly cookies; never put them in local storage or logs.
- The rate limiter is per-process by default. Set `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` to share limits and allow `WEB_CONCURRENCY>1`; the Compose `redis` service backs the local multi-worker setup.
- `TRUSTED_PROXY_IPS` controls whether `X-Forwarded-For` is honored. Leave it empty unless the app sits behind a known reverse proxy; invalid entries fail startup.
- Scheduled jobs are disabled by default and use a PostgreSQL advisory lock so only one process schedules them. Email is skipped unless `SMTP_HOST` and `SMTP_TO` are set.
- Privacy blur is best-effort and does not guarantee every face or plate is removed.
- Real ONNX/LightGBM artifacts and labelled campus data are absent. Do not present fixture, synthetic, or manually invented metrics as model results. `/ai/models` and `/meta` must remain honest when artifacts are missing.
- Duplicate and hotspot results are advisory. Duplicate candidates are never auto-deleted; admins confirm or dismiss them.
- The frontend never stores the access token in `localStorage` or `sessionStorage`; do not add that shortcut.
- The PWA shell cache is not an offline workflow. Phase 6 drafts are stored in IndexedDB and uploaded manually after reconnect; there is no background sync.
