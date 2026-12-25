# Technology Stack

- Project: Campus Water Body and Drainage Health Log Portal
- Phase: 1–9 implemented (UI, security hardening, Redis shared rate limiter, and accessibility complete; Phase 10 deployment tooling in progress; dataset acquisition pending)
- Source of truth: `Campus_Water_AI_Project_Plan.pdf`
- Last updated: 2026-12-01

## 1. Principles

- Preserve every technology specified in the PDF. No silent substitutions.
- Prefer free, open-source, locally runnable tools.
- Keep the core app independent of paid services and paid AI APIs.
- Pin exact versions in lockfiles when each component is scaffolded; this document records approved majors and integration roles, not unverified patch versions.
- Every external service must be optional or degrade gracefully.

## 2. Approved stack

### 2.1 Frontend

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| UI library | React | pp. 3-4 | Component-based SPA |
| Build tool | Vite | pp. 3-4 | Dev server and production build |
| Language | TypeScript, HTML5, CSS3 | pp. 3-4 | Application code and styling |
| Routing | React Router | Project brief | Public/auth/role-specific routes |
| HTTP client | Axios | Project brief | API requests with JWT interceptor |
| Global state | React Context API | Project brief | Auth/session and app-level state |
| Charts | Chart.js (`react-chartjs-2`) | pp. 3-4 | Dashboard analytics |
| Maps | Leaflet (`react-leaflet`) | pp. 3-4 | Interactive campus map |
| Map tiles | OpenStreetMap | pp. 3-4 | Base map, with attribution |
| Geolocation | Browser Geolocation API | pp. 3-4 | High-accuracy GPS capture |
| Camera | Browser media/capture input | pp. 3-4 | Photo capture where supported |
| Offline/PWA | Service worker (`vite-plugin-pwa`), Web App Manifest, IndexedDB (`idb-keyval`) | pp. 3-4 | Installability, app-shell cache, and manual-resume report drafts; no background sync |
| Frontend tests | Vitest + React Testing Library | Additional | Critical UI/workflow tests |

Phase 6–7 implemented versions: React `19.3.1`, React DOM `19.3.1`, React Router `7.18.7`, Axios `1.21.1`, Vite `8.4.0`, TypeScript `5.9.3`, Vitest `5.1.2`, `vite-plugin-pwa` `2.0.0`, Leaflet `1.9.4`, react-leaflet `5.0.0`, `idb-keyval` `6.3.0`, and `fake-indexeddb` `6.2.8`. Backend ML runtime uses ONNX Runtime `1.32.0`, LightGBM `4.7.0`, and scikit-learn `1.9.1`. Node `24.21.0`/npm `11.19.0` are the local toolchain.

### 2.2 Backend

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Language | Python 3.11 | p. 3 | Backend runtime |
| Framework | FastAPI | p. 3 | REST API, validation, OpenAPI |
| Validation | Pydantic v2 | p. 3 | Request/response schemas and settings |
| Server | Uvicorn | p. 3 | ASGI server |
| ORM | SQLAlchemy 2.x | Additional | Persistence and transactions |
| Migrations | Alembic | Additional | Versioned schema changes |
| DB driver | psycopg 3 | Additional | PostgreSQL/PostGIS connectivity |
| JWT | python-jose | Additional | Access-token signing/verification; refresh tokens are opaque and hashed |
| Password hashing | passlib + Argon2id (bcrypt fallback) | Additional | Password verifiers |
| File uploads | python-multipart | Additional | Multipart photo uploads |
| HTTP client | httpx | Additional | Open-Meteo and SMTP-adjacent integrations |
| Rate limiting | In-process sliding-window limiter (slowapi/Redis later) | Additional | Auth abuse protection; shared store needed for multiple workers |
| Scheduling | APScheduler | pp. 3-4 | Daily scoring, overdue checks, weather, exports |
| Logging | Python `logging` + structured request middleware | Additional | Operational logs, request IDs |
| Metrics (optional) | prometheus-fastapi-instrumentator | Additional | Health/metrics hardening |

### 2.3 Database and GIS

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Database | PostgreSQL | p. 3 | Persistent relational store |
| Spatial extension | PostGIS | p. 3 | Geography points/polygons, distance, bbox, spatial indexes |
| Spatial type | `geography(Point,4326)`, `geography(Polygon,4326)` | Design decision | Metre-based distance and campus boundaries |
| Migrations | Alembic | Additional | Reproducible schema, extension creation |
| Backup | `pg_dump`/`pg_restore` scripts | Additional | Operational recovery |

PostGIS is required, not optional. The final app must not use SQLite or an in-memory database.

### 2.4 Object storage

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Storage API | S3-compatible client (`boto3`) | pp. 3-4 | Upload, signed URL, delete |
| Local default | MinIO | pp. 3-4 | Free local object storage |
| Production option | Supabase Storage or any S3-compatible bucket | pp. 3-4 | Deploy-time choice |
| Database | Stores only bucket/key + metadata | pp. 3-4 | No image blobs in PostgreSQL |

Bucket remains private. Photos are served through short-lived signed URLs or an authenticated download route.

### 2.5 Authentication and security

- JWT access token, default 30-minute expiry.
- Rotating refresh token, default 7-day expiry, stored as a hash in PostgreSQL.
- Password hashing with a maintained passlib context; no plaintext or reversible storage.
- Role-based access control: `admin`, `field_user`, `viewer`.
- HTTPS required in deployment; reverse proxy terminates TLS.
- CORS allow-list from environment.
- Rate limits on login, registration, refresh, and image classification.
- File validation: allowed MIME types (`image/jpeg`, `image/png`, `image/webp`), maximum size (default 10 MB), decoded-image verification, randomised storage keys.
- Secrets only through environment variables; `.env.example` contains placeholders, never real values.
- Audit log for security-relevant and state-changing actions.

### 2.6 AI/ML — vision

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Deep learning | PyTorch | pp. 3-4 | Training and export |
| Vision models | torchvision + timm | pp. 3-4 | EfficientNet-B0; MobileNetV3 alternative |
| Augmentation | Albumentations (+ torchvision transforms) | pp. 3-4 | Training augmentation |
| Explainability | pytorch-grad-cam | pp. 3-4 | Grad-CAM heatmaps |
| Image I/O | Pillow, OpenCV | pp. 3-4 | Validation, preprocessing, privacy blur |
| Training environment | Google Colab / Kaggle free GPU | p. 3 | Optional free training |
| Experiment tracking | MLflow (local or free) | pp. 3-4 | Runs, metrics, artifacts |
| Annotation | Label Studio | pp. 3-4 | Labelling and review |

Classifier contract:

- Classes in exact alphabetical order: `blocked`, `clear`, `overflow`, `partial`.
- Input 224×224 RGB, ImageNet mean/std.
- Output logits; softmax confidence; `needs_review` when confidence < configured threshold (default 0.70).
- Serving uses ONNX Runtime CPU with a lazy, thread-safe singleton. Export requires `ml/requirements.txt` (PyTorch/torchvision/ONNX).
- A `.json` sidecar is required for provenance, demo state, metrics, and class-order validation.
- No model artifact means `ai_status = "unavailable"`; manual labelling still works.

### 2.7 AI/ML — risk, clustering, duplicates

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Tabular ML | scikit-learn, LightGBM, pandas, NumPy | pp. 3-4, p. 7 | Risk model and evaluation |
| Baselines | Dummy/most-common and logistic regression | p. 7 | Prove learned value |
| Clustering | scikit-learn DBSCAN (HDBSCAN optional) | pp. 2, 7 | Hotspots and asset proximity |
| Perceptual hash | Pillow dHash (`imagehash` optional) | pp. 2, 7 | Re-used photo candidates |
| Evaluation | PR-AUC, top-10% recall, macro-F1, confusion matrix | pp. 6-7, 11 | Honest reporting |

Risk contract:

- Target: `blocked_or_overflow_next_7d`.
- v1 features: `days_since_inspect`, `blocked_count_90d`, `last_status_code`, `rain_3d_mm`, `rain_7d_mm`, `asset_type_code`.
- Asset-disjoint split; optional date holdout keeps later assets out of training/validation.
- Cold start: `rules-v1` score, explicitly labelled as rules, not a trained model. LightGBM is used only when a valid artifact and sidecar are installed.
- macOS LightGBM requires `brew install libomp`; the API falls back to `rules-v1` if the native library is unavailable.
- `forecast_rain_48h` may be evaluated for v2 but is not silently added to v1.

### 2.8 Model serving

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Format | ONNX | p. 7 | Portable classifier artifact |
| Runtime | ONNX Runtime (CPU) | p. 7 | In-process inference in FastAPI |
| Lifecycle | Load once at startup; hot-swap only via explicit model reload | p. 7 | Avoid per-request model loading |
| Registry | `model_versions` table + artifact path settings | Additional | Version logging and active-model status |
| Failure mode | HTTP 503 with `ai_status: "unavailable"` or explicit manual mode | Additional | No fake predictions |

### 2.9 Weather, jobs, notifications

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Weather | Open-Meteo historical/forecast API | pp. 3-4 | Rainfall observations and forecasts |
| Scheduler | APScheduler | pp. 3-4 | Daily scoring, overdue checks, refresh/export jobs |
| Email | SMTP via Python standard library | pp. 3-4 | Ticket/overdue alerts |
| Telegram | Optional bot adapter | pp. 3-4 | Optional alert channel |
| In-app | Notifications table + API | Additional | Reliable local notification UX |

Open-Meteo attribution: “Weather data by Open-Meteo.com”. OpenStreetMap attribution: “© OpenStreetMap contributors”.

### 2.10 Testing and quality

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Backend tests | pytest, pytest-asyncio, HTTPX | p. 4 | Unit and API integration tests |
| API manual tests | Postman collection | p. 4 | Documented endpoint checks |
| Load tests | Locust | p. 4 | Light load test |
| Frontend tests | Vitest, React Testing Library | Additional | Auth, forms, critical rendering |
| Lint/format | Ruff (backend), ESLint + Prettier (frontend) | Additional | Consistent code quality |
| Type checks | Python typing + `mypy` optional; JavaScript checked by ESLint | Additional | Catch contract errors |
| E2E (optional) | Playwright | Additional | Full browser workflow |

### 2.11 Development, deployment, operations

| Layer | Technology | PDF source | Use |
|---|---|---|---|
| Version control | Git + GitHub | pp. 3-4 | Source control and review |
| Containers | Docker | pp. 3-4 | Reproducible runtime |
| Orchestration | Docker Compose | pp. 3-4 | Local stack |
| CI | GitHub Actions | pp. 3-4 | Lint, tests, builds |
| Deployment target | Render / Railway / Fly.io free tier, or equivalent | p. 4 | Optional hosting |
| Model demo | Hugging Face Spaces (optional) | p. 4 | Optional model demonstration |
| Data versioning | DVC (optional) | p. 4 | Dataset versioning |
| Docs | Markdown + OpenAPI | Additional | Developer/operator handoff |

## 3. Target environment

| Component | Target | Current machine (verified 2026-11-25) |
|---|---|---|
| Python | 3.11 (Docker `python:3.11-slim`) | `backend/.venv` uses Python 3.11.17; Docker image uses `python:3.11-slim` |
| Node.js | 20 LTS or newer; pin in `.nvmrc` | v24.21.0 |
| npm | Version bundled with Node; pin via lockfile | 11.19.0 |
| PostgreSQL | 16+ with PostGIS 3.4+ | PostgreSQL 16 + PostGIS 3.4.3 in Docker on host port `5433` |
| Docker | Docker Engine + Compose v2 | Docker 29.10.0 + Compose 5.8.0 via Colima |
| Git | 2.x | 2.39.5 |
| MinIO | Current stable | `elestio/minio` pinned image on `9000/9001` |
| OS | macOS/Linux | macOS |

Phase 2/3 use Python 3.11 (not the default 3.12 interpreter) or the Docker image to honor the PDF. Docker/PostgreSQL/MinIO installation or equivalent local services is a Phase 2 prerequisite. Phase 7 runtime dependencies are ONNX Runtime, LightGBM, and scikit-learn; Phase 8 adds APScheduler and Chart.js. Training additionally needs PyTorch, torchvision, and ONNX.

## 4. Additional dependencies and why they are needed

| Dependency | Reason |
|---|---|
| SQLAlchemy + Alembic | Normalized models, transactions, reproducible migrations |
| psycopg 3 | Modern PostgreSQL driver with async support if needed |
| python-jose | Access-token signing/verification; refresh tokens are opaque and hashed |
| passlib + Argon2id/bcrypt | Secure password hashing with bcrypt verification fallback |
| python-multipart | FastAPI multipart photo uploads |
| httpx | Timeout-controlled Open-Meteo calls |
| boto3 | S3-compatible storage abstraction |
| In-process limiter | Rate limiting; promote to slowapi/Redis for multiple workers |
| APScheduler | Required scheduled jobs |
| Pillow + OpenCV | Image validation, resizing, face/plate blur |
| imagehash | Perceptual-hash duplicate detection |
| `react-router-dom` | Role-aware routing |
| `axios` | Central API client and interceptors |
| `react-chartjs-2` + `chart.js` | Dashboards |
| `react-leaflet` + `leaflet` | Map |
| `vite-plugin-pwa` | Service worker/manifest without custom build complexity |

## 5. Deviations and changes

No technology specified in the PDF has been replaced.

- The PDF already replaces Flask with FastAPI; this plan follows FastAPI.
- SQLAlchemy, Alembic, psycopg, passlib, python-jose, boto3, Pillow, Shapely, numpy, OpenCV headless, Vitest, and Ruff are **additions** required to deliver a complete app; they do not replace PDF choices. The rate limiter is in-process by default and switches to Redis (`RATE_LIMIT_BACKEND=redis`, `REDIS_URL`) for multi-worker deployments.
- PostGIS `geography` is chosen over generic `geometry` to make metre-based radius queries correct without manual projection.
- ONNX Runtime is CPU-only as specified; no GPU service is required at runtime.

Any future substitution must be recorded here with the reason, impact, and migration notes.

## 6. Licensing and attribution obligations

| Component/data | Obligation |
|---|---|
| Ultralytics YOLO (optional) | AGPL-3.0; do not ship closed-source integration without review |
| Open-Meteo | Credit “Weather data by Open-Meteo.com”; follow free-use terms |
| OpenStreetMap | Visible “© OpenStreetMap contributors” attribution; follow tile usage policy |
| AlleyFloodNet | Paper CC BY 4.0; verify Kaggle dataset licence before use |
| TACO | MIT licence; verify annotations and images |
| IWHR floating-debris set | Licence not stated in PDF; verify before use |
| ImageNet weights | Standard pretrained-weight terms via timm/torchvision |
| Google Colab / Kaggle / MLflow / Label Studio | Follow each service’s free-tier terms |
| Campus photos | Obtain consent/privacy review; blur faces and plates |

## 7. Environment variables (planned, names only)

```text
APP_ENV=development
APP_SECRET_KEY=
ACCESS_TOKEN_EXPIRE_MINUTES=30
REFRESH_TOKEN_EXPIRE_DAYS=7
DATABASE_URL=postgresql+psycopg://...
CORS_ORIGINS=http://localhost:5173
STORAGE_BACKEND=minio
S3_ENDPOINT_URL=http://localhost:9000
S3_ACCESS_KEY=
S3_SECRET_KEY=
S3_BUCKET=campus-water-photos
S3_REGION=us-east-1
MAX_UPLOAD_MB=10
PHOTO_CLASSIFIER_ONNX_PATH=
RISK_MODEL_PATH=
AI_CONFIDENCE_THRESHOLD=0.70
AI_MAX_REQUESTS=20
AI_WINDOW_SECONDS=60
DUPLICATE_PHOTO_HAMMING_THRESHOLD=8
DUPLICATE_ASSET_DISTANCE_M=10
HOTSPOT_EPS_M=40
HOTSPOT_MIN_SAMPLES=3
OPEN_METEO_BASE_URL=https://api.open-meteo.com/v1
CAMPUS_DEFAULT_LAT=
CAMPUS_DEFAULT_LON=
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM=
SMTP_TO=
TELEGRAM_BOT_TOKEN=
TELEGRAM_CHAT_ID=
ALLOW_SELF_REGISTRATION=true
```

`.env.example` will contain these placeholders only. Real values go in `.env` and are git-ignored.

## 8. Tooling decisions to verify in Phase 2

- Confirm FastAPI/Pydantic/SQLAlchemy/Alembic compatibility on Python 3.11.
- Confirm psycopg 3 and PostGIS container versions.
- Resolved: passlib uses Argon2id for new hashes with bcrypt verification fallback; pinned argon2-cffi and bcrypt 4.0.1.
- Confirm `vite-plugin-pwa` and React Router versions after scaffolding.
- Resolved: ONNX Runtime CPU `1.32.0`, LightGBM `4.7.0`, and scikit-learn `1.9.1` install on the local Python 3.11 environment; macOS LightGBM additionally needs `libomp`.
- Pin all resolved versions in `requirements.txt`/lockfiles and commit them.
