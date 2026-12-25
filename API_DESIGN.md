# API Design

- Project: Campus Water Body and Drainage Health Log Portal
- Phase: 9 — ticket/maintenance UI implemented; deployment hardening and dataset acquisition pending
- Base URL: `/api/v1`
- Auth: JWT Bearer access token
- Documentation: Swagger UI at `/docs`, OpenAPI JSON at `/openapi.json`
- Last updated: 2026-12-01
- Implemented now: system, auth, users, campuses, asset types, assets, health logs, photos (metadata/content), tickets, maintenance, notifications, audit logs, AI model status/classify/reload, risk ranking/latest/model/run, DBSCAN hotspots, admin duplicate scan/list/review, analytics summaries/coverage/trends/response-times/logging-speed, admin exports, Open-Meteo weather reads/refresh, and SMTP email delivery. The React/Vite frontend consumes these contracts for dashboards, asset registration, phone report submission with IndexedDB drafts, map/GeoJSON, history, review/confirm/reject, signed-URL photo preview, `/tickets/:ticketId` lifecycle/comments/maintenance, `/admin/users` role/status editing, `/admin/duplicates`, `/analytics`, `/notifications`, and `/admin/campuses`.

## 1. Conventions

### 1.1 General

- JSON request/response bodies unless the endpoint is file upload or export.
- UTC ISO-8601 timestamps in responses (for example `2026-11-22T10:15:30Z`).
- Field names use `snake_case`.
- IDs are integers.
- Coordinates use WGS 84: `latitude` in `[-90, 90]`, `longitude` in `[-180, 180]`.
- Enumerations are lowercase strings.
- No passwords, refresh tokens, or raw storage credentials in responses; access tokens are returned only by login/refresh.

### 1.2 Authentication

```http
Authorization: Bearer <access_token>
```

- Access token lifetime: 30 minutes (configurable).
- Refresh token lifetime: 7 days (configurable), rotated on every refresh.
- The access token is returned in JSON and sent as `Authorization: Bearer <token>`.
- The refresh token is an opaque random value stored only as a SHA-256 hash. It is sent in an `HttpOnly`, `Secure` (in production), `SameSite` cookie named `refresh_token` scoped to `/api/v1/auth`; it is never returned in JSON.
- A non-HttpOnly `csrf_token` cookie is issued with the session. State-changing cookie-authenticated requests must send the same value in the `X-CSRF-Token` header.
- Missing/invalid token: `401`.
- Valid token but insufficient role/object permission: `403`.
- A valid but inactive user is rejected with `403 ACCOUNT_INACTIVE`.

### 1.3 Roles

| Role | Intent |
|---|---|
| `viewer` | Read confirmed public/operational data; own profile/notifications |
| `field_user` | Viewer permissions plus create assets/logs, confirm own logs, manage assigned tickets, add maintenance |
| `admin` | Full management, users, campuses, duplicate review, risk runs, audit, exports |

Permission matrix:

| Capability | Viewer | Field user | Admin |
|---|---:|---:|---:|
| Register/login/refresh/me | yes | yes | yes |
| Read assets/logs/map/dashboard | yes | yes | yes |
| Create asset | no | yes | yes |
| Edit asset | no | creator only | yes |
| Deactivate asset | no | no | yes |
| Create health-log draft + upload photos | no | yes | yes |
| Confirm/reject a pending log | no | own only | any |
| View tickets | yes | yes | yes |
| Acknowledge/resolve ticket | no | assigned only | any |
| Assign/close/cancel ticket | no | no | yes |
| Add maintenance record | no | yes | yes |
| View analytics | yes | yes | yes |
| Export data | no | own logs only | yes |
| Run risk/duplicate scans | no | no | yes |
| Review duplicate candidates | no | no | yes |
| Manage users/campuses/asset types | no | no | yes |
| View audit logs | no | no | yes |
| Read notifications | own | own | own |

### 1.4 Pagination

Query parameters:

```text
page=1          integer >= 1, default 1
page_size=20    integer 1..100, default 20
```

Response envelope:

```json
{
  "items": [],
  "page": 1,
  "page_size": 20,
  "total": 0,
  "pages": 0
}
```

### 1.5 Filtering and sorting

- Filters are explicit query parameters; unsupported filters return `422`.
- `sort` accepts an allow-list per endpoint, for example `sort=-created_at` (descending) or `sort=name`.
- `q` performs a bounded case-insensitive search where documented.
- Date filters use ISO-8601 `from`/`to`; `from <= to`.
- Spatial filters use `bbox=min_lon,min_lat,max_lon,max_lat`.

### 1.6 Error envelope

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "details": [{"field": "latitude", "message": "must be between -90 and 90"}]
  },
  "request_id": "01JEXAMPLE..."
}
```

Status mapping:

| HTTP | Code examples |
|---|---|
| 400 | `INVALID_STATE`, `BAD_REQUEST`, `CONFIRMATION_REQUIRED` |
| 401 | `INVALID_CREDENTIALS`, `TOKEN_MISSING`, `TOKEN_EXPIRED`, `TOKEN_INVALID` |
| 403 | `FORBIDDEN`, `ROLE_REQUIRED`, `ACCOUNT_INACTIVE`, `CSRF_FAILED`, `REGISTRATION_DISABLED` |
| 404 | `NOT_FOUND` |
| 409 | `DUPLICATE_RESOURCE`, `ALREADY_CONFIRMED`, `TICKET_STATE_CONFLICT` |
| 413 | `FILE_TOO_LARGE` |
| 415 | `UNSUPPORTED_FILE_TYPE` |
| 422 | `VALIDATION_ERROR` |
| 429 | `RATE_LIMITED` |
| 500 | `INTERNAL_ERROR` |
| 503 | `AI_UNAVAILABLE`, `STORAGE_UNAVAILABLE`, `WEATHER_UNAVAILABLE`, `DEPENDENCY_UNAVAILABLE` |

### 1.7 Idempotency and state

- `POST /health-logs` creates a new draft; retries may create duplicates, so the frontend disables double submit.
- `PATCH /health-logs/{id}/confirm` is allowed only from `pending`; a second call returns `409`.
- Ticket creation is unique per health log; repeated confirmations cannot create a second ticket.
- Duplicate candidates are advisory and never auto-delete records.

### 1.8 Validation highlights

- Username: 3–64 characters, trimmed, case-insensitive uniqueness.
- Password: minimum 10 characters, maximum 128, no whitespace-only.
- Asset code: 1–40 characters, uppercase/number/dash/underscore, unique.
- Note/description lengths bounded per schema.
- Photo upload: 1–5 files per health log; JPEG/PNG/WebP; default max 10 MB each; decoded-image verification.
- Risk/hotspot parameters bounded (`limit <= 200`, `eps_m` 5–500, `min_samples` 2–50).

## 2. Endpoint catalog

### 2.1 System

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/health` | public | Liveness; no DB dependency |
| GET | `/health/ready` | public | DB/storage/model readiness summary |
| GET | `/api/v1/meta` | public | App version, API version, feature flags, AI availability, model versions |

### 2.2 Authentication

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/api/v1/auth/register` | public | Self-register as `viewer` when enabled |
| POST | `/api/v1/auth/login` | public | Username/password login |
| POST | `/api/v1/auth/refresh` | public (refresh cookie + CSRF) | Rotate refresh token and issue access token |
| POST | `/api/v1/auth/logout` | authenticated + CSRF | Revoke current refresh token |
| GET | `/api/v1/auth/me` | authenticated | Current user and role |
| PATCH | `/api/v1/auth/me/password` | authenticated | Change own password |

`POST /auth/login`

```json
{
  "username": "field.operator",
  "password": "correct horse battery staple"
}
```

Response:

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 1800,
  "user": {"id": 12, "username": "field.operator", "role": "field_user", "is_active": true}
}
```

The response also sets `refresh_token` (HttpOnly) and `csrf_token` (JS-readable) cookies. Refresh and logout require the CSRF header. Successful login and refresh replace the cookies; logout and password changes clear them. Access tokens carry a password-hash fingerprint, so changing/resetting a password invalidates outstanding access tokens immediately as well as all refresh tokens.

`POST /auth/register` accepts `{"username": "...", "password": "..."}` and creates a `viewer`. If `ALLOW_SELF_REGISTRATION=false`, returns `403`. Admin-created users can have any role. Register does not create a session; the user logs in afterward.

### 2.3 Users (admin)

| Method | Path | Description |
|---|---|---|
| GET | `/api/v1/users` | List/search users |
| POST | `/api/v1/users` | Create user with role |
| GET | `/api/v1/users/{user_id}` | User detail |
| PATCH | `/api/v1/users/{user_id}` | Update active state/role with validation |
| PATCH | `/api/v1/users/{user_id}/role` | Change role |
| PATCH | `/api/v1/users/{user_id}/status` | Activate/deactivate |
| POST | `/api/v1/users/{user_id}/reset-password` | Set a temporary password (never returned in logs) |

### 2.4 Campuses and asset types

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/campuses` | authenticated | List campuses |
| POST | `/api/v1/campuses` | admin | Create campus with optional boundary/centre |
| GET | `/api/v1/campuses/{campus_id}` | authenticated | Campus detail |
| PATCH | `/api/v1/campuses/{campus_id}` | admin | Configure name/boundary/centre/zoom |
| GET | `/api/v1/asset-types` | authenticated | List active asset types |
| POST | `/api/v1/asset-types` | admin | Add asset type |
| PATCH | `/api/v1/asset-types/{id}` | admin | Rename/deactivate type |

Campus boundary/centre are real administrator-provided values. The API must reject invalid polygons and never invent defaults beyond an optional configured map centre.

### 2.5 Assets

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/assets` | authenticated | List/filter assets |
| POST | `/api/v1/assets` | field/admin | Register asset |
| GET | `/api/v1/assets/{asset_id}` | authenticated | Asset detail |
| PATCH | `/api/v1/assets/{asset_id}` | creator/admin | Edit asset |
| DELETE | `/api/v1/assets/{asset_id}` | admin | Soft-deactivate |
| GET | `/api/v1/assets/{asset_id}/health-logs` | authenticated | Confirmed history with pagination |
| GET | `/api/v1/assets/{asset_id}/tickets` | authenticated | Tickets for asset |
| GET | `/api/v1/assets/{asset_id}/risk` | authenticated | Latest and recent risk scores |
| GET | `/api/v1/assets/{asset_id}/maintenance` | authenticated | Maintenance history |
| GET | `/api/v1/assets/geojson` | authenticated | Map FeatureCollection |

Asset filters: `campus_id`, `asset_type_id`, `status`, `q`, `bbox`, `is_active`, `page`, `page_size`, `sort`.

`POST /assets` example:

```json
{
  "asset_code": "DRN-NORTH-014",
  "name": "North hostel stormwater drain 14",
  "asset_type_id": 4,
  "campus_id": 1,
  "description": "Inlet beside the north hostel path",
  "latitude": 12.97161,
  "longitude": 77.59462,
  "location_accuracy_m": 4.2
}
```

Response `201` with asset detail including `created_by`, timestamps, and `location` as `{latitude, longitude}`.

`GET /assets/geojson` returns:

```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "type": "Feature",
      "geometry": {"type": "Point", "coordinates": [77.59462, 12.97161]},
      "properties": {
        "asset_id": 14,
        "asset_code": "DRN-NORTH-014",
        "name": "North hostel stormwater drain 14",
        "asset_type": "stormwater_drain",
        "latest_status": "partial",
        "latest_status_at": "2026-11-20T09:10:00Z",
        "risk": 0.72,
        "open_ticket_id": 7
      }
    }
  ]
}
```

### 2.6 Health logs (reports)

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/api/v1/health-logs` | field/admin | Create draft, upload 1–5 photos, run AI suggestion |
| GET | `/api/v1/health-logs` | authenticated | List/filter logs |
| GET | `/api/v1/health-logs/{log_id}` | authenticated | Log detail with photos and AI fields |
| PATCH | `/api/v1/health-logs/{log_id}/confirm` | owner/admin | Human-confirm final label |
| PATCH | `/api/v1/health-logs/{log_id}/reject` | owner/admin | Reject a pending log |
| POST | `/api/v1/health-logs/{log_id}/photos` | owner/admin | Add a photo to a pending log |
| GET | `/api/v1/health-logs/{log_id}/photos` | authenticated | Photo metadata and signed URLs |

`POST /health-logs` is `multipart/form-data`:

| Field | Type | Required | Notes |
|---|---|---|---|
| `asset_id` | integer | yes | Must exist and be active |
| `observed_at` | ISO timestamp | no | Defaults to server now |
| `latitude` | number | no | Defaults to asset location |
| `longitude` | number | no | Required if latitude supplied |
| `location_accuracy_m` | number | no | From browser GPS |
| `notes` | string | no | Bounded |
| `photos` | file[] | yes | 1–5; one is marked primary |

Draft response `201`:

```json
{
  "id": 91,
  "asset_id": 14,
  "review_status": "pending",
  "status": null,
  "observed_at": "2026-11-22T10:15:30Z",
  "location": {"latitude": 12.97161, "longitude": 77.59462},
  "location_accuracy_m": 4.2,
  "photos": [
    {
      "id": 201,
      "is_primary": true,
      "content_type": "image/jpeg",
      "size_bytes": 1843200,
      "privacy_blurred": true,
      "url": "https://storage.example/signed?expires=..."
    }
  ],
  "ai": {
    "status": "ok",
    "label": "blocked",
    "confidence": 0.83,
    "needs_review": false,
    "model_version": "photo-v1"
  },
  "ticket": null,
  "reported_by": {"id": 12, "username": "field.operator"}
}
```

AI-unavailable response uses the same shape with:

```json
"ai": {
  "status": "unavailable",
  "label": null,
  "confidence": null,
  "needs_review": true,
  "model_version": null
}
```

`PATCH /health-logs/{id}/confirm`

```json
{
  "final_status": "blocked",
  "notes": "Debris after rain; water backing up.",
  "confirm_anyway": true
}
```

- `final_status` is required and must be one of the four PDF labels.
- `label_corrected` is computed as `final_status != ai_label` when an AI label exists.
- If final status is `blocked` or `overflow`, the response includes the created ticket.
- If the log is already confirmed, returns `409 ALREADY_CONFIRMED`.
- Low-confidence suggestions require `confirm_anyway: true` when `needs_review` is true; this prevents accidental acceptance.

Confirm response:

```json
{
  "id": 91,
  "review_status": "confirmed",
  "status": "blocked",
  "label_corrected": false,
  "confirmed_at": "2026-11-22T10:18:02Z",
  "ticket": {
    "id": 7,
    "ticket_number": "CWP-000007",
    "status": "open",
    "priority": "high",
    "created_at": "2026-11-22T10:18:02Z"
  }
}
```

### 2.7 Photos

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/photos/{photo_id}` | authenticated | Metadata + short-lived signed URL |
| GET | `/api/v1/photos/{photo_id}/content` | authenticated | Authenticated stream fallback |

Signed URLs are short-lived (default 5 minutes). The API checks asset/log visibility before signing.

### 2.8 AI

| Method | Path | Role | Description |
|---|---|---|---|
| POST | `/api/v1/ai/classify` | field/admin | Stateless classify one image |
| GET | `/api/v1/ai/models` | authenticated | Availability, active versions, provenance |
| POST | `/api/v1/ai/reload` | admin | Reload active artifacts from configured paths |

`POST /ai/classify` is `multipart/form-data` with one `file`. It does not persist the image.

```json
{
  "service_status": "ok",
  "label": "partial",
  "confidence": 0.61,
  "needs_review": true,
  "model_version": "photo-v1",
  "classes": ["blocked", "clear", "overflow", "partial"],
  "probabilities": {
    "blocked": 0.12,
    "clear": 0.09,
    "overflow": 0.18,
    "partial": 0.61
  },
  "demo": false
}
```

If the model is missing, return `503`:

```json
{
  "error": {
    "code": "AI_UNAVAILABLE",
    "message": "Photo classifier artifact is not installed; manual labelling is required."
  },
  "request_id": "..."
}
```

### 2.9 Tickets

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/tickets` | authenticated | List/filter tickets |
| GET | `/api/v1/tickets/{ticket_id}` | authenticated | Detail |
| PATCH | `/api/v1/tickets/{ticket_id}` | admin; field assignee | Update allowed fields |
| POST | `/api/v1/tickets/{ticket_id}/acknowledge` | admin/assignee | Set acknowledged timestamp |
| POST | `/api/v1/tickets/{ticket_id}/assign` | admin | Assign user |
| POST | `/api/v1/tickets/{ticket_id}/resolve` | admin/assignee | Resolve with notes |
| POST | `/api/v1/tickets/{ticket_id}/close` | admin | Close |
| POST | `/api/v1/tickets/{ticket_id}/comments` | admin/assignee | Add timeline note |
| GET | `/api/v1/tickets/{ticket_id}/timeline` | authenticated | Ordered ticket events |

Frontend: `/tickets/:ticketId` consumes the detail, timeline, update, acknowledge, assign, resolve, close, comments, and maintenance endpoints. Viewers are read-only; assigned field users can acknowledge/resolve/comment/add maintenance; admins can additionally assign, edit priority/due/description, close, and cancel.

Ticket filters: `status`, `priority`, `assigned_to`, `asset_id`, `campus_id`, `from`, `to`.

Acknowledge response includes `acknowledged_at`; response time is derived from `created_at`.

### 2.10 Maintenance

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/maintenance-records` | authenticated | List/filter |
| POST | `/api/v1/maintenance-records` | field/admin | Record activity |
| GET | `/api/v1/maintenance-records/{record_id}` | authenticated | Detail |
| PATCH | `/api/v1/maintenance-records/{record_id}` | admin/creator | Correct description/timestamp |

```json
{
  "asset_id": 14,
  "ticket_id": 7,
  "activity_type": "cleaning",
  "description": "Removed silt and plastic debris from the inlet.",
  "performed_at": "2026-11-22T15:00:00Z"
}
```

### 2.11 Risk

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/risk/ranking` | authenticated | Latest scores sorted descending |
| GET | `/api/v1/risk/scores/latest` | authenticated | Paginated latest per asset |
| GET | `/api/v1/assets/{asset_id}/risk` | authenticated | Asset risk history |
| GET | `/api/v1/risk/model` | authenticated | Active risk model metadata |
| POST | `/api/v1/risk/run` | admin | Trigger scoring for a campus/date |

Ranking query: `campus_id`, `limit` (default 20, max 200), `min_risk`.

```json
{
  "scored_at": "2026-11-22T02:00:00Z",
  "model_version": "rules-v1",
  "total": 1,
  "items": [
    {
      "asset_id": 14,
      "asset_code": "DRN-NORTH-014",
      "asset_name": "North hostel stormwater drain 14",
      "campus_id": 1,
      "asset_type_id": 4,
      "risk": 0.72,
      "risk_band": "high",
      "scored_at": "2026-11-22T02:00:00Z",
      "model_version": "rules-v1",
      "top_factors": {
        "blocked_count_90d": 2,
        "rain_3d_mm": 41.2,
        "days_since_inspect": 12,
        "rule_hits": ["blocked_twice_90d", "rain_3d"],
        "contributions": {"blocked_count_90d": 0.24, "rain_3d_mm": 0.1},
        "scoring_mode": "rules"
      },
      "features": {
        "days_since_inspect": 12,
        "blocked_count_90d": 2,
        "last_status_code": 2,
        "rain_3d_mm": 41.2,
        "rain_7d_mm": 65.0,
        "asset_type_code": 4,
        "provenance": {
          "source": "rules",
          "scored_as_of": "2026-11-22",
          "data_quality": {
            "rain_3d_days_available": 3,
            "rain_7d_days_available": 6,
            "missing_weather_data": true
          }
        }
      }
    }
  ]
}
```

Risk runs upsert one row per active asset per timestamp in one transaction. If LightGBM is unavailable or fails, the run uses `rules-v1`; a fake LightGBM version is never written. Missing weather contributes 0 mm but is marked in `features.provenance.data_quality`.

### 2.12 Hotspots and duplicates

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/analytics/hotspots` | authenticated | DBSCAN clusters over confirmed blocked/overflow logs |
| POST | `/api/v1/duplicates/scan` | admin | Run photo/asset candidate scan |
| GET | `/api/v1/duplicates` | admin | List candidates by status/kind |
| PATCH | `/api/v1/duplicates/{candidate_id}` | admin | Confirm/dismiss pending candidate |

Hotspot query: `campus_id`, `days` (7–365, default 90), `eps_m` (5–500, default 40), `min_samples` (2–50, default 3). Only confirmed `blocked`/`overflow` logs are clustered. Duplicate list query: `status` (`pending` default, `confirmed`, `dismissed`, `all`), `kind` (`photo`/`asset`).

```json
{
  "items": [
    {
      "cluster_id": "hotspot-1",
      "centroid_latitude": 12.9717,
      "centroid_longitude": 77.5948,
      "radius_m": 38.4,
      "event_count": 5,
      "asset_count": 2,
      "blocked_count": 3,
      "overflow_count": 2,
      "latest_observed_at": "2026-11-20T09:10:00Z",
      "assets": [
        {"asset_id": 14, "asset_code": "DRN-NORTH-014", "asset_name": "North hostel stormwater drain 14"}
      ]
    }
  ],
  "total": 1,
  "days": 90,
  "eps_m": 40.0,
  "min_samples": 3,
  "event_count": 5
}
```

### 2.13 Analytics and exports

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/analytics/summary` | authenticated | Confirmed-log counts, open tickets, AI/weather status |
| GET | `/api/v1/analytics/coverage` | authenticated | Confirmed-logging coverage vs `campuses.total_known_assets` |
| GET | `/api/v1/analytics/trends` | authenticated | Logs/tickets by day/week |
| GET | `/api/v1/analytics/class-distribution` | authenticated | Confirmed label counts |
| GET | `/api/v1/analytics/response-times` | authenticated | Mean/median time to acknowledge/resolve |
| GET | `/api/v1/analytics/logging-speed` | authenticated | Mean seconds per log and AI-acceptance rate |
| GET | `/api/v1/analytics/exports` | admin | Bounded CSV/JSON export by dataset, audited |

Exports: `dataset=assets|health_logs|tickets|risk_scores|corrections`, `from`, `to`, `format=csv|json`. Exports are bounded by `EXPORT_MAX_ROWS`, return `X-Export-Rows` and `X-Export-Truncated`, and are rate-limited/audited. Photo bytes, secrets, password hashes, and refresh tokens are never exported.

Coverage requires an administrator-configured total known asset count per campus. If absent, return `coverage: null` with `configuration_required: true`; never invent a denominator.

### 2.14 Notifications and weather

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/notifications` | authenticated | Own notifications |
| PATCH | `/api/v1/notifications/{id}/read` | authenticated | Mark one read |
| PATCH | `/api/v1/notifications/read-all` | authenticated | Mark all read |
| GET | `/api/v1/weather/current` | authenticated | Latest cached weather for a campus |
| GET | `/api/v1/weather/history` | authenticated | Cached observed rainfall |
| POST | `/api/v1/weather/refresh` | admin | Fetch Open-Meteo now |

Weather responses distinguish `observed` and `forecast` explicitly and include source timestamps, `fetched_at`, `stale`, and missing-day provenance. Admin refresh is audited; failures preserve the last good cache. Notification responses include `status`, sanitized `error`, `attempts`, and `read_at`; email is attempted after commit only when SMTP is configured.

### 2.15 Audit

| Method | Path | Role | Description |
|---|---|---|---|
| GET | `/api/v1/audit-logs` | admin | Paginated audit search |

Filters: `actor_user_id`, `action`, `entity_type`, `from`, `to`.

## 3. Rate limits (initial defaults)

| Scope | Limit |
|---|---|
| Login | 5 failures/minute/IP; successes do not count, but attempts are blocked once the threshold is reached |
| Register | 5/hour/IP |
| Refresh | 30/hour/user |
| AI classify | 20/minute/user |
| Health-log creation | 30/hour/user |
| Export | 5/hour/user (configurable) |

Limits are configurable. Return `429` with `Retry-After`. The limiter is in-process by default; set `RATE_LIMIT_BACKEND=redis` with `REDIS_URL` to share limits across multiple API workers/instances.

## 4. CORS, headers, and uploads

- CORS origins from `CORS_ORIGINS`; credentials allowed only for explicit origins.
- Security headers: `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, HSTS in production.
- Upload limits enforced before reading the whole body where possible and again after decoding.
- EXIF is stripped from stored images unless a documented need exists.
- File names are never used directly as storage keys; use UUID/ULID keys with validated extensions.

## 5. OpenAPI

- Every router declares response models, error responses, and role requirements in the description/dependencies.
- Swagger UI is available at `/docs`; ReDoc at `/redoc` if enabled.
- The OpenAPI schema is checked in CI for accidental breaking changes.
- Postman collection mirrors the same endpoints and is updated when the API changes.

## 6. API examples for error cases

Duplicate asset code:

```json
{
  "error": {
    "code": "DUPLICATE_RESOURCE",
    "message": "An asset with code DRN-NORTH-014 already exists.",
    "details": [{"field": "asset_code"}]
  },
  "request_id": "..."
}
```

Confirmation of a non-pending log:

```json
{
  "error": {
    "code": "ALREADY_CONFIRMED",
    "message": "This health log is already confirmed."
  },
  "request_id": "..."
}
```

AI unavailable:

```json
{
  "error": {
    "code": "AI_UNAVAILABLE",
    "message": "Photo classifier is not installed; manual labelling is required."
  },
  "request_id": "..."
}
```

Storage unavailable during draft creation:

```json
{
  "error": {
    "code": "STORAGE_UNAVAILABLE",
    "message": "Photo storage is unavailable. The log was not created."
  },
  "request_id": "..."
}
```
