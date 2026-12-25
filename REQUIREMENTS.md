# Requirements and Traceability Matrix

- Project: Campus Water Body and Drainage Health Log Portal
- Source of truth: `Campus_Water_AI_Project_Plan.pdf` (14 pages, 35,713 extracted characters)
- Phase: 9 complete (UI and security hardening, Redis shared rate limiter, accessibility); Phase 10 deployment tooling in progress; dataset acquisition pending
- Status: traceability baseline. The matrix below records original design statuses; see `PROJECT_STATUS.md` for current implementation and verification. Phase 8 analytics, weather, notifications, exports, and jobs are implemented; external-provider checks used mocks. Phase 9 adds the ticket lifecycle and maintenance UI.
- Last updated: 2026-12-01

## 1. How to read this document

Requirements are split into:

1. **PDF requirements (`FR`, `ML`, `NFR`)** — explicit in the project plan.
2. **Additional engineering requirements (`ER`)** — needed for a complete, secure, usable application but not specified by the PDF.
3. **Optional enhancements (`OE`)** — explicitly optional in the PDF or useful later.

Every requirement has a planned implementation phase. “Designed” means the requirement is captured and architecturally planned, not implemented.

## 2. Scope summary

The application is a software-only, mobile-first PWA that:

- Registers campus water bodies and drainage assets with GPS points.
- Records condition logs with photos, timestamps, and location.
- Suggests a 4-class health label from a photo and requires human confirmation.
- Predicts 7-day blockage/overflow risk from history and rainfall.
- Detects geographical hotspots and likely duplicates.
- Creates tracked tickets and alerts for `blocked` and `overflow` logs.
- Shows a map, dashboards, history, analytics, and response-time metrics.
- Supports a learning loop from human-corrected labels.

No hardware, sensors, cameras, microcontrollers, or paid AI APIs are required.

## 3. PDF functional requirements

| ID | PDF source | Requirement | Planned phase | Design status |
|---|---|---|---|---|
| FR-001 | p. 1, p. 13 | System must be entirely software-based; no sensors, microcontrollers, cameras, boards, or custom hardware. | All | Designed |
| FR-002 | p. 1-2 | Maintain one central inventory of campus water bodies and drainage points (lakes, ponds, tanks, stormwater drains, culverts, inlets). | 2, 4 | Designed |
| FR-003 | p. 1, p. 3 | Capture GPS position and accuracy in the browser; support at least 95% of sampled geotags within 5 m. | 4, 6 | Designed |
| FR-004 | p. 1-3 | Allow a field user to select an existing asset or add a new asset, then capture/upload a photo. | 4, 6 | Designed |
| FR-005 | p. 2-3 | Store each health log with time, place, photo, condition, reporter, and history. | 2, 4 | Designed |
| FR-006 | p. 1-3, p. 7 | Classify each photo as `clear`, `partial`, `blocked`, or `overflow` with a confidence score. | 7 | Designed |
| FR-007 | p. 2-3 | AI is advisory: a human must confirm or change every suggested photo label. | 7 | Designed |
| FR-008 | p. 7 | Route low-confidence suggestions to human review; default threshold about 0.70, tuned on validation data. | 7 | Designed |
| FR-009 | p. 1, p. 3 | Store AI label, AI confidence, final label, model version, and correction flag. | 2, 7 | Designed |
| FR-010 | p. 3, p. 6 | Export corrected labels weekly for retraining. | 7 | Designed |
| FR-011 | p. 3, p. 7 | Retrain, compare new and old models on the same fixed test set, and deploy only if better. | 7 | Designed |
| FR-012 | p. 1-2, p. 6-7 | Score every active asset daily for the chance of a `blocked` or `overflow` log in the next 7 days. | 7 | Designed |
| FR-013 | p. 2, p. 7 | Produce an “inspect first” asset ranking with risk scores. | 7, 8 | Designed |
| FR-014 | p. 7 | Show the top contributing factors for each risk score. | 7, 8 | Designed |
| FR-015 | p. 2, p. 7 | Detect geographical hotspots by clustering `blocked`/`overflow` log coordinates with DBSCAN. | 7 | Designed |
| FR-016 | p. 2, p. 7 | Flag possible duplicate assets: same type and nearly the same location. | 7 | Designed |
| FR-017 | p. 2, p. 7 | Flag re-used photos using perceptual-hash similarity across logs. | 7 | Designed |
| FR-018 | p. 3 | When the final label is `blocked` or `overflow`, create a tracked ticket and send an alert. | 4, 8 | Designed |
| FR-019 | p. 2-3 | Record ticket timestamps so response time is measurable. | 4, 8 | Designed |
| FR-020 | p. 2-3 | Show water bodies, drains, reports, hotspots, and risk-ranked assets on an interactive Leaflet/OpenStreetMap map. | 6, 8 | Designed |
| FR-021 | p. 2-3 | Provide a dashboard with map, risk list, alerts, and health information. | 5, 8 | Designed |
| FR-022 | p. 4 | Provide JWT or session authentication, role-based access, and HTTPS in deployment. | 3 | Designed |
| FR-023 | p. 4 | Support at least `admin`, `field_user`, and `viewer` roles. | 3 | Designed |
| FR-024 | p. 4 | Store only a login name and role for each user, plus the password verifier required for authentication. | 3 | Designed |
| FR-025 | p. 3-4 | Store photos in object storage; store only the path/key and metadata in the database. | 4 | Designed |
| FR-026 | p. 3-4 | Use PostgreSQL with PostGIS for assets, logs, predictions, spatial queries, and clustering inputs. | 2, 4 | Designed |
| FR-027 | p. 2, p. 6 | Support a rule-based cold-start risk score until enough real positive examples exist. | 7 | Designed |
| FR-028 | p. 2, p. 6 | Train the risk model on portal history plus rainfall; do not present synthetic rows as results. | 7 | Designed |
| FR-029 | p. 2, p. 4 | Integrate Open-Meteo historical and forecast rainfall, with required credit. | 8 | Designed |
| FR-030 | p. 3, p. 8 | Run daily scoring and overdue checks with APScheduler. | 4, 8 | Designed |
| FR-031 | p. 3-4 | Send notifications by SMTP email; Telegram is optional. | 8 | Designed |
| FR-032 | p. 4 | Serve the React frontend as a PWA with service worker and basic offline queue. | 5, 6 | Designed |
| FR-033 | p. 5 | Label definitions must match the PDF: `clear`, `partial`, `blocked`, `overflow`. | 7 | Designed |
| FR-034 | p. 5 | Target at least 1,000 labelled campus photos, about 250 per class, from at least 100 distinct assets. | Data phase | Designed |
| FR-035 | p. 5-6 | Enforce a written labelling guide, two independent labellers, and Cohen’s kappa on at least 100 photos. | Data phase | Designed |
| FR-036 | p. 5-6 | Split train/validation/test by asset and date, never by photo; suggested 70/15/15 assets. | 7 | Designed |
| FR-037 | p. 5-6 | Handle rare classes with class weights, augmentation, and additional post-rain collection. | 7 | Designed |
| FR-038 | p. 5 | Blur faces and number plates before storage; avoid people in frame; photograph from a safe distance. | 4, 6 | Designed |
| FR-039 | p. 4-6 | Use public datasets only as helpers; document source, licence, caveats, and results with/without them. | 7 | Designed |
| FR-040 | p. 6, p. 11 | Report on a held-out campus test set: macro-F1, per-class precision/recall, confusion matrix, and separate recall for `blocked` and `overflow`. | 7, 10 | Designed |
| FR-041 | p. 6, p. 11 | Report risk PR-AUC and recall in the top 10% of risk-ranked assets versus a rule baseline. | 7, 10 | Designed |
| FR-042 | p. 7 | Photo classifier: EfficientNet-B0 (MobileNetV3 alternative), 224×224 RGB, ImageNet normalisation, AdamW, LR 3e-4, ~15 epochs, batch 32, class-weighted cross-entropy, label smoothing, augmentation. | 7 | Designed |
| FR-043 | p. 7 | Compare against a most-common-class baseline and a second backbone. | 7 | Designed |
| FR-044 | p. 7 | Generate Grad-CAM heatmaps for correct and incorrect predictions. | 7 | Designed |
| FR-045 | p. 7 | Export the classifier to ONNX and serve with ONNX Runtime on CPU; log model version per prediction. | 7 | Designed |
| FR-046 | p. 7 | Train LightGBM for risk with a logistic-regression baseline and a time-based split. | 7 | Designed |
| FR-047 | p. 8 | Add `ai_label`, `ai_conf`, `model_version`, and `label_corrected` to `health_logs`. | 2 | Designed |
| FR-048 | p. 8 | Create `risk_scores(asset_id, scored_at, risk, top_factors, model_version)` with PK `(asset_id, scored_at)`. | 2 | Designed |
| FR-049 | p. 6, p. 8 | Use risk features `days_since_inspect`, `blocked_count_90d`, `last_status_code`, `rain_3d_mm`, `rain_7d_mm`, `asset_type_code`; target `blocked_or_overflow_next_7d`. | 7 | Designed |
| FR-050 | p. 2, p. 7 | Identify hotspot radius in the order of a few tens of metres and duplicate assets of the same type within a few metres. | 7 | Designed |
| FR-051 | p. 11 | Measure coverage: registered-and-logged assets / total known assets. | 8 | Designed |
| FR-052 | p. 11 | Measure geotag accuracy against a reference sample within a stated tolerance (for example 5 m). | 8, 10 | Designed |
| FR-053 | p. 11 | Measure response-time reduction against a recorded pre-launch baseline. | 8, 10 | Designed |
| FR-054 | p. 11 | Measure logging speed and the share of AI suggestions accepted without change. | 8, 10 | Designed |
| FR-055 | p. 11 | Measure learning-loop change in macro-F1 between model versions on the same fixed test set. | 7, 10 | Designed |
| FR-056 | p. 13 | Keep AI advisory; missed blockages are mitigated by low-confidence review and scheduled inspections. | 7, 8 | Designed |
| FR-057 | p. 13 | Verify dataset licences and credit all datasets and sources in reporting. | 7, 10 | Designed |
| FR-058 | p. 3, p. 7 | Optional YOLO-type debris detector with bounding boxes. | Optional | Deferred |
| FR-059 | p. 3, p. 7 | Optional read-only text-to-SQL language assistant. | Optional | Deferred |
| FR-060 | p. 2, p. 7 | Optional Sentinel-2 NDWI water-body finder. | Optional | Deferred |
| FR-061 | p. 3 | Use Label Studio for annotation and review. | Data phase | Designed |
| FR-062 | p. 3-4 | Use MLflow/Git/GitHub for experiment and version tracking; DVC optional. | 7, 10 | Designed |
| FR-063 | p. 3-4 | Provide Docker Compose, CI, pytest, Postman, and light Locust load testing. | 9, 10 | Designed |

## 4. PDF non-functional requirements

| ID | Requirement | Planned phase | Design status |
|---|---|---|---|
| NFR-001 | Mobile-first responsive UI usable in a phone browser. | 5, 6 | Designed |
| NFR-002 | Installable PWA with service worker and basic offline queue. | 5, 6 | Designed |
| NFR-003 | Fast, CPU-only inference on a free host; avoid per-request model loading. | 7 | Designed |
| NFR-004 | Parameterised SQL, password hashing, secrets from environment, no hardcoded credentials. | 2, 3, 9 | Designed |
| NFR-005 | Server-side and client-side validation with meaningful errors. | 4, 9 | Designed |
| NFR-006 | Consistent API errors and graceful handling of database, AI, storage, and weather failures. | 4, 9 | Designed |
| NFR-007 | Application logging without secrets; audit logging for sensitive operations. | 3, 9 | Designed |
| NFR-008 | Accessible forms, labels, focus states, and keyboard navigation. | 5, 9 | Designed |
| NFR-009 | Health-check endpoints and readiness checks. | 2, 9 | Designed |
| NFR-010 | UTC timestamps in storage; campus-local time display in the UI. | 2, 6 | Designed |
| NFR-011 | Rate limiting for authentication and abuse-prone endpoints. | 3, 9 | Designed |
| NFR-012 | File-type, file-size, and image-validity limits; unique storage keys. | 4, 9 | Designed |
| NFR-013 | Configurable CORS allow-list. | 2, 9 | Designed |
| NFR-014 | Database persistence across restarts; no in-memory database for the final app. | 2, 9 | Designed |
| NFR-015 | Privacy by design: minimal personal data, face/plate blur, no public photo access. | 4, 9 | Designed |
| NFR-016 | Free/open-source-first; core app must not depend on a paid AI API. | All | Designed |
| NFR-017 | Keep the application runnable after each completed phase. | All | Designed |

## 5. PDF AI/ML and data requirements

| ID | Requirement | Planned phase | Design status |
|---|---|---|---|
| ML-001 | Class order from `ImageFolder` is alphabetical: `blocked`, `clear`, `overflow`, `partial`; preserve it in training, ONNX export, and serving. | 7 | Designed |
| ML-002 | Use ImageNet-pretrained weights and fine-tune all layers. | 7 | Designed |
| ML-003 | Use augmentation: crop, flip, colour jitter; add brightness/blur/rain-like noise for rare classes. | 7 | Designed |
| ML-004 | Report macro-F1, per-class precision/recall, confusion matrix, and separate blocked/overflow recall. | 7, 10 | Designed |
| ML-005 | Build a risk dataset as one row per asset per day from confirmed logs and rainfall. | 7 | Designed |
| ML-006 | Label is “a blocked or overflow log appeared in the next 7 days.” | 7 | Designed |
| ML-007 | Use a time-based split: train on earlier weeks, test on later weeks. | 7 | Designed |
| ML-008 | Persist model version with every AI prediction and risk score. | 7 | Designed |
| ML-009 | Do not fabricate a dataset, accuracy, metrics, or operational model status. | All | Designed |
| ML-010 | If no model/dataset exists, expose a clearly identified unavailable/demo state and keep manual logging working. | 7 | Designed |

## 6. Additional engineering requirements

These are necessary for a complete application but are not explicit in the PDF.

| ID | Requirement | Planned phase |
|---|---|---|
| ER-001 | SQLAlchemy ORM and Alembic migrations. | 2 |
| ER-002 | User registration, login, logout, access-token refresh, password change. | 3 |
| ER-003 | Admin user management: create, activate/deactivate, change role, reset password. | 3 |
| ER-004 | Configurable campus record with boundary polygon, centre, and map defaults; no invented coordinates. | 2, 4 |
| ER-005 | Asset CRUD with soft deactivation, asset types, filters, pagination, and history. | 4 |
| ER-006 | Health-log draft → human confirmation workflow; only confirmed logs count for coverage, tickets, analytics, and risk training. | 4, 7 |
| ER-007 | Ticket lifecycle with assignment, acknowledge, resolve, close, notes, and timeline. | 4, 8 |
| ER-008 | Maintenance records linked to assets and optionally tickets. | 4, 8 |
| ER-009 | In-app notifications plus SMTP email; optional Telegram adapter. | 4, 8 |
| ER-010 | Analytics endpoints for coverage, trends, class distribution, response times, risk ranking, and hotspots. | 8 |
| ER-011 | CSV/JSON export of filtered records and model-correction datasets. | 8 |
| ER-012 | Admin review UI for duplicate photo/asset candidates; never auto-delete. | 7, 9 |
| ER-013 | Audit log for authentication, role changes, asset changes, log confirmations, ticket changes, and admin jobs. | 3, 9 |
| ER-014 | Clearly labelled demo/seed data for local development only; never presented as real results. | 2, 9 |
| ER-015 | Object-storage abstraction supporting local MinIO and S3-compatible backends. | 4 |
| ER-016 | Short-lived signed photo URLs; no public bucket. | 4, 9 |
| ER-017 | Automatic face/plate blur before storage; record whether blurring ran. | 4 |
| ER-018 | Scheduled jobs for daily risk scoring, overdue-ticket checks, weather refresh, and weekly correction export. | 8 |
| ER-019 | External-service timeouts, retries with limits, and graceful degradation. | 4, 8, 9 |
| ER-020 | Active-model registry/status endpoint and model-artifact path configuration. | 7 |
| ER-021 | Consistent pagination, filtering, sorting, and search conventions. | 4 |
| ER-022 | OpenAPI/Swagger documentation at `/docs` and `/openapi.json`. | 2 |
| ER-023 | Docker Compose for PostgreSQL/PostGIS, MinIO, backend, frontend, and optional scheduler profile. | 10 |
| ER-024 | Backend unit/integration tests with pytest; frontend tests for critical workflows. | 4-10 |
| ER-025 | GitHub Actions CI for lint, tests, and build. | 10 |
| ER-026 | Postman collection and Locust load-test script. | 10 |
| ER-027 | Professional design system with loading, empty, error, and success states; confirm destructive actions. | 5, 9 |
| ER-028 | No dead buttons or fake success messages; every implemented action hits a real API. | 5-9 |
| ER-029 | README and operational docs sufficient for another developer to run and maintain the app. | 1, 10 |
| ER-030 | Backup/export procedure and restore notes. | 10 |

## 7. Optional enhancements

| ID | Enhancement | Default |
|---|---|---|
| OE-001 | YOLO debris detector with bounding boxes (AGPL-3.0 caveat). | Not in MVP |
| OE-002 | Read-only text-to-SQL assistant with schema prompt and SQL shown to the user. | Not in MVP |
| OE-003 | Sentinel-2 NDWI candidate water-body finder. | Not in MVP |
| OE-004 | ONNX Runtime Web client-side inference. | Not in MVP |
| OE-005 | Sentence-transformers semantic search or RAG over notes. | Not in MVP |
| OE-006 | Telegram notification adapter. | Configurable, optional |
| OE-007 | MLflow tracking UI and DVC dataset versioning. | Development tooling |
| OE-008 | Prometheus-compatible metrics. | Later hardening |

## 8. Missing resources and external dependencies

These are not available in the repository today and must be supplied or configured before dependent work:

| Resource | Needed for | Status |
|---|---|---|
| Campus asset inventory and total denominator | 90% coverage target, seed data, risk model | Missing; Phase 1 campus survey |
| Campus boundary and real asset coordinates | Map configuration, geofencing, coverage | Missing; must be supplied by administrators; never invented |
| 1,000+ labelled campus photos from 100+ assets | Classifier training | Missing; field collection |
| Trained EfficientNet/MobileNet ONNX artifact | Photo classifier | Missing; training pipeline required |
| Trained LightGBM artifact | Risk model | Missing; cold-start rules first |
| Label Studio project and labelling guide | Annotation and kappa | Missing; Phase 1 survey |
| Local PostgreSQL + PostGIS service | Persistence and spatial queries | Not installed on this machine |
| Local MinIO or S3 credentials | Photo storage | Not installed |
| SMTP credentials/recipient | Email alerts | Missing; optional in local demo |
| Telegram bot token | Optional alerts | Missing; optional |
| Open-Meteo | Rainfall features | No key required; credit required |
| OpenStreetMap tiles | Map | No key required; attribution and usage policy required |
| LLM API key or local model | Optional assistant | Missing; optional |
| Baseline complaint response times | Response-time reduction claim | Missing; must be recorded before launch |
| GitHub repository and CI secrets | CI/CD | Missing; optional until deployment |

## 9. Decisions defaulted for design (subject to approval)

| Decision | Default | Rationale |
|---|---|---|
| “Report” entity naming | Use `health_logs` as the report/condition record | Matches the PDF schema and keeps AI columns in one place |
| Photo classification review | Create a draft log with AI suggestion, then confirm via API | Enforces the human-in-the-loop requirement |
| Public registration | New self-registered users receive `viewer`; admin promotes to `field_user` | Safe default; admin can also create users directly |
| Personal data | Username + role + password verifier; no email/profile fields | Honors “store only login name and role” |
| Authentication | JWT access token (30 min) + rotating refresh token (7 days, hashed) | Secure, stateless API access with usable sessions |
| Primary keys | Integer identity columns; timestamps `TIMESTAMPTZ` in UTC | Matches PDF examples, simple joins, timezone-safe |
| Spatial type | PostGIS `geography(Point,4326)` and `geography(Polygon,4326)` | Metre-based radius queries and accurate campus boundaries |
| Storage | S3-compatible abstraction; MinIO default locally | Free local development; Supabase/S3 possible later |
| Model absent | AI status `unavailable`; manual label and logging remain functional | No fabricated predictions |
| Risk model absent | Explicit `rule_baseline` scores with `model_version = rules-v1` | Honest cold start per PDF |
| Hotspots | Computed on demand (Python DBSCAN over confirmed logs) | Simple, reproducible, inspectable; no stale cluster tables |
| Duplicates | Persisted advisory candidates with admin review | Supports inspection; does not auto-delete |
| Weather forecast feature | Keep PDF’s six v1 features; `forecast_rain_48h` is a v2 candidate | Avoid changing the specified feature set without evaluation |
| Frontend state | Context API + Axios | Required by the project brief |

## 10. Out of scope / prohibited

- Hardware, sensors, IoT boards, fixed cameras, or microcontroller firmware.
- Automatic deletion of reports or duplicate assets.
- Using an LLM to modify database data.
- Presenting synthetic risk rows, demo seeds, or untrained models as real results.
- Inventing campus locations, asset counts, accuracy figures, or response-time baselines.
- Making the core application depend on a paid AI API.

## 11. Acceptance criteria for the completed project

1. A user can register/login, create or select an asset, submit a photo with GPS, receive an AI suggestion or an explicit unavailable state, and confirm the label.
2. Confirmed `blocked`/`overflow` logs create tickets and notifications; response timestamps are stored.
3. Assets, logs, tickets, photos metadata, risk scores, and audit events persist across restarts in PostgreSQL.
4. The map shows real configured assets/logs; filters and geospatial queries work.
5. Daily risk ranking, hotspot detection, and duplicate candidates are available; duplicates require human review.
6. The classifier and risk model have reproducible training/evaluation pipelines and honest metrics on a held-out, asset/date-split test set.
7. Coverage, geotag accuracy, response time, classifier macro-F1/blocked-overflow recall, and risk top-10% recall are reportable.
8. Docker Compose starts the local stack; tests pass; Swagger documents the API; no secrets are committed.
