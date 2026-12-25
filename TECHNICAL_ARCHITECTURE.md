# Technical Architecture

- Project: Campus Water Body and Drainage Health Log Portal
- Phase: 1–9 implemented (UI, security hardening, Redis shared rate limiter, and accessibility complete; Phase 10 deployment tooling in progress; dataset acquisition pending)
- Source: `Campus_Water_AI_Project_Plan.pdf`
- Last updated: 2026-12-01

## 1. Architectural goals

- Deliver the PDF’s base portal plus core AI modules in one Python backend.
- Keep human confirmation mandatory for labels and tickets.
- Keep AI optional at runtime: absence of a model must not block field logging.
- Keep geospatial work in PostGIS and duplicate/hotspot logic inspectable.
- Support free local development (Docker Compose or local services) and free-tier deployment.
- Preserve a clean separation between API routes, services, repositories, models, and ML code.

## 2. System context

```mermaid
flowchart LR
    U[Field user / admin / viewer] -->|HTTPS| PWA[React + Vite PWA]
    PWA -->|REST /api/v1| API[FastAPI backend]
    PWA -->|tiles + attribution| OSM[OpenStreetMap]
    API --> DB[(PostgreSQL + PostGIS)]
    API --> ST[MinIO / S3-compatible storage]
    API --> AI[ONNX Runtime classifier]
    API --> RISK[Rule baseline / LightGBM risk]
    API --> WX[Open-Meteo]
    API --> MAIL[SMTP email]
    API --> TG[Telegram optional]
    JOBS[APScheduler] --> API
    ADMIN[Admin browser] --> PWA
```

The PWA and API are separate deployable units but live in one repository. The API owns all authorization, validation, persistence, and model access. The browser never receives storage credentials or database access.

## 3. Logical layers

### 3.1 Frontend

```text
src/
├── components/       reusable UI, states, badges, map, photo, draft panel
├── pages/            auth, dashboard, assets, reports, map, tickets, admin, 404
├── layouts/          auth and authenticated role-aware shells
├── routes/           guest, protected, role guards, lazy map routes
├── services/         axios client, auth/resource APIs, IndexedDB drafts
├── context/          AuthContext
├── hooks/            useAuth, useApiData, geolocation
├── types/            shared API response and enum types
├── utils/            formatters, navigation, error normalisation, bbox helpers
├── test/             Vitest setup
├── __tests__/        auth, route-guard, draft, GIS, and workflow tests
├── assets/           icons and static images
└── styles/           design tokens and global CSS
```

Frontend rules:

- Every visible action calls a real API; no fake success toasts.
- Role-aware routes: public/auth; authenticated viewer read-only; field-user write; admin management.
- Access JWT held in memory by the frontend; refresh token in an HttpOnly cookie. Do not store refresh tokens in `localStorage` or `sessionStorage`.
- Axios interceptor attaches the access token and retries once after refresh.
- Map component fetches `/api/v1/assets/geojson`; it never hardcodes campus coordinates. Map centre comes only from a campus centre or persisted asset data. OpenStreetMap attribution is always visible.
- Phase 6 map-heavy routes are lazy-loaded, so Leaflet is excluded from the initial application chunk.
- Phase 6 report drafts and queued photo blobs live in IndexedDB (`campus-water-portal` / `report-drafts`), never in `localStorage` and never with auth tokens. Reconnect upload is manual; there is no background sync.
- Drafts and queued logs still pass server validation, object permissions, and the human-confirmation loop after reconnect.
- Photo preview uses the short-lived signed URL first and authenticated `/api/v1/photos/{id}/content` as fallback; no public or permanent photo URL is exposed.
- Charts read analytics APIs; no client-side fabrication of metrics.
- Viewer routes remain read-only; field-user/admin mutation routes cover asset registration, report submission/confirmation, report review, ticket lifecycle/comments/maintenance, admin role/status editing, and the admin duplicate-review route.

### 3.2 Backend

```text
backend/app/
├── api/
│   ├── deps.py                 auth, DB session, role guards, pagination
│   └── v1/
│       ├── auth.py             register, login, refresh, logout, me, password
│       ├── users.py            admin user management
│       ├── campuses.py         campus boundary/configuration
│       ├── asset_types.py      reference data
│       ├── assets.py           asset CRUD, history, risk, GeoJSON
│       ├── health_logs.py      draft, photo upload, confirm, review
│       ├── tickets.py          lifecycle, assignment, timeline
│       ├── maintenance.py      maintenance records
│       ├── notifications.py    in-app notification reads
│       ├── ai.py               classify, model status
│       ├── risk.py             latest scores, ranking, manual run
│       ├── analytics.py        coverage, trends, responses, hotspots, exports
│       ├── duplicates.py       scan and human review
│       ├── weather.py          current/history/refresh
│       ├── audit.py            admin audit log
│       └── system.py           health, readiness, meta
├── core/
│   ├── config.py               Pydantic settings from environment
│   ├── security.py             hashing, JWT create/verify, refresh rotation
│   ├── logging.py              structured logging, request IDs
│   ├── errors.py               error envelope and exception handlers
│   └── middleware.py           request ID, timing, security headers
├── db/
│   ├── base.py                 declarative base
│   ├── session.py              engine/session factory
│   └── seed.py                 roles, asset types, optional demo data
├── models/                     SQLAlchemy models
├── schemas/                    Pydantic request/response schemas
├── repositories/               SQL/ORM queries, no business rules
├── services/
│   ├── auth_service.py
│   ├── asset_service.py
│   ├── health_log_service.py
│   ├── ticket_service.py
│   ├── notification_service.py
│   ├── analytics_service.py
│   ├── storage_service.py
│   ├── weather_service.py
│   └── risk_service.py
├── ml/
│   ├── classifier.py           ONNX session lifecycle + preprocessing
│   ├── risk.py                 rule baseline + LightGBM inference
│   ├── duplicate.py            pHash and candidate generation
│   ├── hotspots.py             DBSCAN over confirmed logs
│   ├── privacy.py              face/plate blur
│   └── model_registry.py       active versions/artifacts
├── gis/
│   ├── geometry.py             WKT/GeoJSON/point helpers, SRID checks
│   └── queries.py              bbox/distance/geofence queries
├── jobs/
│   ├── scheduler.py            APScheduler setup
│   ├── risk_scoring.py         daily asset scoring
│   ├── overdue_tickets.py      overdue checks
│   ├── weather_refresh.py      Open-Meteo ingestion
│   └── correction_export.py    weekly labelled-photo export
├── utils/                      pagination, time, files, retries
└── main.py                     app factory, routers, middleware, startup
```

Rules:

- Routers validate input and enforce roles; services own workflows/transactions; repositories own queries.
- No raw SQL built from user input. Parameterise all queries.
- Model sessions and storage clients are created once at startup and injected.
- Long-running scans/exports run in a scheduler or background task with an audit event and status, not inside a request that can time out.
- External calls use explicit connect/read timeouts and bounded retries.

### 3.3 ML/training workspace

```text
ml/
├── datasets/         manifests only; actual images are git-ignored
├── notebooks/        Colab/Kaggle notebooks and exploration
├── training/         classifier and risk training scripts
├── evaluation/       metrics, confusion matrices, Grad-CAM, error analysis
├── models/           exported artifacts (git-ignored except placeholders)
└── inference/        shared preprocessing/feature contracts
```

Training code is not imported by the API at request time. The API consumes exported ONNX/LightGBM artifacts through configured paths.

Actual Phase 7 implementation: `backend/app/ml/contracts.py` (canonical classes/features/sidecars), `backend/app/ml/classifier.py` (lazy ONNX Runtime singleton), `backend/app/ml/risk.py` (`rules-v1` + LightGBM), `backend/app/services/risk_scoring.py`, `hotspots.py`, and `duplicates.py`. `ml/training/common.py`, `classifier.py`, and `risk.py` implement asset-disjoint splits with optional date holdout and artifact metadata export.

### 3.4 Infrastructure

```text
infrastructure/
├── docker/           Dockerfiles, PostGIS init, MinIO init
└── scripts/          bootstrap, seed, backup, restore, model install
```

## 4. Primary data flows

### 4.1 Authentication

```mermaid
sequenceDiagram
    participant B as Browser
    participant API as FastAPI
    participant DB as PostgreSQL
    B->>API: POST /auth/login {username,password}
    API->>DB: load user + role
    API->>API: verify password
    API-->>B: access JWT + HttpOnly refresh cookie + CSRF cookie
    B->>API: Bearer access token on requests
    API->>API: validate signature/expiry/role
    B->>API: POST /auth/refresh + CSRF header
    API->>DB: validate hashed refresh token, rotate
    API-->>B: new access JWT + rotated cookies
```

- Access token: 30 minutes, contains user id, role, token type, password-hash fingerprint, issuer, issued/expiry, and `jti`.
- Refresh token: 7 days, random opaque token hashed at rest, sent only in an HttpOnly cookie, rotated on use, revoked on logout.
- A double-submit CSRF cookie/header protects refresh and logout.
- Failed login attempts are rate-limited and logged without passwords.

### 4.2 Photo log with human confirmation

```mermaid
sequenceDiagram
    participant B as PWA
    participant API as FastAPI
    participant S as Object storage
    participant AI as ONNX classifier
    participant DB as PostgreSQL
    B->>B: select/add asset + geolocate + capture photos
    B->>API: POST /health-logs (multipart, draft)
    API->>S: validate + blur + store photos
    API->>AI: classify primary photo (if available)
    AI-->>API: label, confidence, model version
    API->>DB: insert draft log + photo metadata + AI fields
    API-->>B: draft with suggestion and needs_review
    B->>API: PATCH /health-logs/{id}/confirm {final_label}
    API->>DB: confirm log, set correction flag
    alt final label is blocked or overflow
        API->>DB: create ticket + notification + audit event
        API->>API: queue email alert
    end
    API-->>B: confirmed log (+ ticket if created)
```

Key rules:

- The AI suggestion never becomes the final label without confirmation.
- `status` is null while pending; `review_status` transitions `pending → confirmed` or `pending → rejected`.
- Only confirmed logs count toward coverage, analytics, risk training, hotspots, and tickets.
- If AI is unavailable, the draft returns `ai_status = "unavailable"` and the user must choose a label manually.
- The `label_corrected` flag is true only when a human changes a non-null AI suggestion.

### 4.3 Daily risk scoring

```mermaid
sequenceDiagram
    participant J as APScheduler
    participant API as Risk service
    participant WX as Open-Meteo
    participant DB as PostgreSQL
    J->>API: daily run (campus)
    API->>WX: fetch rainfall history/forecast
    WX-->>API: daily rainfall
    API->>DB: upsert weather_daily
    API->>DB: build asset-day feature rows
    API->>API: score with rules-v1 or active LightGBM
    API->>DB: insert risk_scores rows
    API->>DB: audit event + optional summary notification
```

- One `risk_scores` row per asset per run.
- `top_factors` is a JSON object with feature values/contributions (for LightGBM use SHAP or built-in contributions where available; for rules, list rule hits).
- If LightGBM is absent or invalid, use the rule score and set `model_version = "rules-v1"`.
- No synthetic feature rows are written into production risk tables.

### 4.4 Hotspots and duplicates

- Hotspots: run DBSCAN in Python over confirmed `blocked`/`overflow` log coordinates, with configurable `eps_m` (default 40 m) and `min_samples` (default 3). Return cluster id, centroid, count, assets, date range, and member logs. Computed on demand; no automatic deletion.
- Duplicate assets: candidate when same `asset_type_id` and PostGIS `ST_DWithin` below a configurable distance (default 10 m). Admin review required.
- Re-used photos: compute pHash on upload; scan for Hamming distance below a configurable threshold (default 8/64). Persist advisory candidates in `duplicate_candidates`.
- Duplicate detection never deletes or merges records automatically.

### 4.5 Learning loop

1. Corrections are already stored on confirmed logs (`ai_label`, `status`, `label_corrected`).
2. Weekly export produces a labelled manifest grouped by asset and date, not by random photo.
3. Training happens offline (Colab/local).
4. New model is evaluated on the same fixed held-out split as the current model.
5. Deploy only if the target metrics improve without unacceptable blocked/overflow recall regression.
6. Register the new version and switch the active artifact via an explicit admin action.

## 5. Security architecture

- **Authentication:** JWT access + rotating opaque refresh; refresh hashes at rest; HttpOnly refresh cookie with double-submit CSRF; logout revokes.
- **Authorization:** dependency-based role guards; object-level checks for assigned tickets and field-user actions.
- **Passwords:** passlib with Argon2id and bcrypt fallback; minimum length; never logged.
- **Secrets:** environment only; `.env` git-ignored; startup fails fast if required secrets are missing in production.
- **Input:** Pydantic schemas, enum/range checks, query limits, safe sort allow-lists.
- **Uploads:** MIME + magic-byte + decoded-image checks; size limit; randomised keys; private bucket; signed retrieval.
- **Privacy:** face/plate blur before storage; no unnecessary personal data; EXIF stripped unless explicitly needed; photographed location stored as the log point, not full EXIF.
- **Transport:** HTTPS in deployment; secure cookie flags for refresh tokens.
- **CORS:** explicit allow-list with explicit methods and headers; no wildcard with credentials.
- **Proxies:** `X-Forwarded-For` is ignored unless the direct peer is in `TRUSTED_PROXY_IPS`; the client IP is resolved by walking the chain right-to-left past trusted hops, and invalid entries fail startup.
- **Rate limits:** login, register, refresh, health-log creation, classification, and export; the limiter is in-process by default, and `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` shares limits across workers. Startup refuses `WEB_CONCURRENCY>1` unless the shared store is configured.
- **Audit:** log actor, action, entity, request id, IP/user agent, and sanitised details.
- **Headers:** frame denial, content-type sniffing protection, referrer policy, cross-domain-policy denial, cross-origin opener isolation, and HSTS in production.
- **Database:** least-privilege app role; migrations role separate in production.
- **LLM (optional):** read-only DB role, SQL shown to the user, no data modification.

## 6. AI/ML serving architecture

- `ClassifierService` lazily loads one ONNX session per process under a thread-safe lock. Missing artifacts return `AI_UNAVAILABLE`; health-log drafts still work with manual labels.
- Preprocessing is shared between training and serving: RGB, 224×224 center crop, ImageNet normalisation, NCHW float32.
- Softmax confidence is returned; `needs_review` uses the configured threshold (default 0.70).
- `model_version` comes from the required `.json` sidecar, which also carries demo/provenance/metrics. Sidecars must match the canonical class order.
- Grad-CAM remains an offline follow-up; it is not part of synchronous serving.
- Risk inference loads one LightGBM model and validates the six feature names from its sidecar. Missing features cause an explicit error, not silent zero-filling. Any inference failure falls back to `rules-v1`.
- Missing weather days score 0 mm but are recorded under `risk_scores.features.provenance.data_quality`; weather is never silently invented.
- `GET /ai/models` and `/risk/model` report availability, versions, metrics provenance, demo state, and error. `/meta` derives AI availability from the same validated status.
- Placeholder/synthetic weights are never presented as trained results. Demo state is carried in metadata and API responses.
- Duplicate and hotspot results are advisory. DBSCAN clusters use confirmed blocked/overflow logs; dHash candidates are admin-reviewed and never auto-deleted.

## 7. Data and storage architecture

- PostgreSQL stores users, assets, logs, tickets, risk scores, weather, duplicate candidates, notifications, and audit logs.
- PostGIS stores point/polygon geography columns with GIST indexes.
- Object storage stores originals and privacy-processed images; PostgreSQL stores bucket/key, content type, size, checksums, pHash, blur status, and uploader.
- Photo retrieval uses short-lived signed URLs; the API checks authorization before signing.
- Weekly correction exports and analytics CSV exports write to `EXPORT_DIR`; current HTTP exports are synchronous and bounded by `EXPORT_MAX_ROWS`. Large exports should move to a background job before production scale.

## 8. Background jobs

| Job | Schedule | Responsibility | Failure mode |
|---|---|---|---|
| `risk_scoring` | Daily, configurable | Build features, score active assets, upsert `risk_scores` | Log error; keep previous scores; no partial run commit |
| `overdue_tickets` | Daily | Flag/notify overdue tickets with 24h dedupe | Log and retry next run |
| `weather_refresh` | Daily | Upsert Open-Meteo observations/forecast | Retain last good data; record status |
| `email-delivery` | Every 15 minutes | Send pending email notifications with retry limits | Leave `failed`; retry on next run |
| `correction_export` | Weekly | Export corrected labels manifest | No destructive action; retry |
| `duplicate_scan` | Optional nightly | Generate duplicate candidates | Advisory only |

Scheduler is disabled unless `SCHEDULER_ENABLED=true`. A PostgreSQL advisory lock (`8675309`) ensures only one API process schedules jobs. Job runs that change data (daily risk, email delivery, corrections export) write audit events.

## 9. Error handling and observability

- Standard error envelope: `code`, `message`, `details`, `request_id`.
- HTTP mapping: 400 validation/business, 401 auth, 403 role/object permission, 404 missing, 409 conflict, 413 too large, 415 unsupported media, 422 schema, 429 rate limit, 500 unexpected, 503 dependency/model unavailable.
- No stack traces or secrets in client responses; full details go to server logs with the request id.
- `/health` liveness; `/health/ready` checks DB and storage (and reports model status without failing manual-only mode).
- Structured logs include request id, user id (if authenticated), route, status, duration, and error code.
- Optional Prometheus metrics: request latency/counts, upload failures, AI unavailable count, job duration, ticket creation count.

## 10. Deployment topology

### Local development

```text
docker compose:
  db        postgres + postgis
  minio     object storage
  backend   FastAPI (python:3.11-slim)
  frontend  Vite dev server or built nginx
  scheduler optional profile
```

- `.env` from `.env.example`.
- Alembic migration runs as an explicit command, not automatically on every container start.
- Seed script adds roles/asset types; demo data is a separate explicit flag.

### Free-tier production option

- Backend container or Render/Railway/Fly.io service.
- Managed PostgreSQL with PostGIS (verify provider support) or a self-managed instance.
- S3-compatible bucket (Supabase/S3) with private access.
- Frontend static build served by a CDN/host.
- Scheduler as a separate process/service.
- TLS enforced; environment secrets managed by the platform.
- Model artifacts stored privately and mounted/downloaded at deploy time.

## 11. Directory map (target)

```text
Campus-Water-Portal/
├── frontend/
├── backend/
│   ├── app/
│   ├── tests/
│   ├── alembic/
│   └── requirements.txt
├── ml/
├── infrastructure/
│   ├── docker/
│   └── scripts/
├── docs/
├── docker-compose.yml
├── .env.example
├── .gitignore
├── README.md
├── PROJECT_STATUS.md
├── REQUIREMENTS.md
├── TECHNOLOGY_STACK.md
├── TECHNICAL_ARCHITECTURE.md
├── DATABASE_DESIGN.md
├── API_DESIGN.md
└── IMPLEMENTATION_ROADMAP.md
```

## 12. Key architecture decisions

| ADR | Decision | Reason | Consequence |
|---|---|---|---|
| ADR-001 | Keep FastAPI + React in one repository | PDF stack; simple course deployment | Two runtimes but one CI/repo |
| ADR-002 | Draft-then-confirm health logs | Enforces human-in-the-loop | Extra state and endpoint |
| ADR-003 | PostGIS `geography` | Correct metre distances | Requires PostGIS everywhere |
| ADR-004 | Private object storage + signed URLs | Photo privacy | Storage auth must be configured |
| ADR-005 | Rule baseline before LightGBM | PDF cold-start requirement | Two scoring paths with explicit version |
| ADR-006 | On-demand DBSCAN hotspots | Simple and inspectable | Cost grows with logs; add caching later if needed |
| ADR-007 | Persist duplicate candidates, never auto-delete | Safety and admin review | Review UI/API required |
| ADR-008 | AI unavailable is a first-class state | No fabricated predictions | UI must support manual-only mode |
| ADR-009 | Minimal user PII | PDF privacy requirement | No per-user email; notifications use in-app + ops SMTP recipient |
| ADR-010 | Integer IDs + UTC timestamps | Compatibility and simplicity | Public APIs expose numeric IDs; acceptable for this project |

## 13. Risks and mitigations

| Risk | Mitigation |
|---|---|
| No training data at first | Manual logging and rules first; collect across weeks; never fake metrics |
| Model domain shift | Split by asset/date, human confirmation, retraining from corrections |
| GPS error near buildings | Store accuracy, show tolerance, sample-validate against references |
| Weather API outage | Retain last good data, mark stale, risk run reports degradation |
| Storage unavailable | Health readiness shows failure; draft creation rejects photo-dependent logs clearly |
| Scheduler duplicate runs | Single scheduler instance or DB lock |
| Large photo/export abuse | Size limits, rate limits, async exports |
| Privacy incident | Blur before storage, private bucket, signed URLs, minimal PII, audit logs |

## 14. Decisions and remaining inputs

- Public self-registration creates a `viewer`; admins can promote users.
- Local development uses Docker Compose via Colima.
- Refresh tokens use an HttpOnly cookie plus double-submit CSRF; access tokens are held in memory by the frontend.
- Still needed: the initial campus name/boundary, the real asset inventory, labelled photos, model artifacts, and a response-time baseline.
