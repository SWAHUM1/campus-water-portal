# Deployment runbook

This project ships a Docker Compose stack: PostGIS, MinIO, Redis, the FastAPI backend,
and an nginx-served frontend that proxies `/api` to the backend.

## Local stack

```sh
cp .env.example .env        # development values; replace before any non-local use
colima start                # Docker runtime on macOS
docker compose up -d --build
```

URLs:

- App: `http://127.0.0.1:8080`
- API docs: `http://127.0.0.1:8001/docs`
- API health: `http://127.0.0.1:8001/health/ready`
- MinIO console: `http://127.0.0.1:9001`

First-time database seeding and admin creation:

```sh
docker compose exec -T backend python -m app.db.seed
docker compose exec -T -e BOOTSTRAP_ADMIN_PASSWORD='change-this-password' \
  backend python -m app.cli.bootstrap_admin --username admin
```

Migrations run automatically on backend startup if the entrypoint is configured
to do so; otherwise run them explicitly:

```sh
docker compose exec -T backend alembic upgrade head
```

## Temporary public demo

For a short-lived public link without a server or domain:

```sh
brew install cloudflared
cloudflared tunnel --url http://127.0.0.1:8080 --no-autoupdate
```

The printed `https://*.trycloudflare.com` URL is public while the tunnel process and
the local stack run. It is not a production deployment; stop it with Ctrl-C or
`pkill cloudflared`, and only expose demo data.

## Render deployment (current demo)

Both services deploy automatically from this repository's `main` branch on Render's free tier (no credit card required):

- Public app (Render static site `campus-water-portal`): `https://campus-water-portal.onrender.com`
  - Root directory: `frontend`
  - Build command: `npm ci && npm run build`; publish directory: `dist`
  - Build-time variable: `VITE_UPLOAD_BASE_URL=https://campus-water-portal-api.onrender.com/api/v1` so browser health-log uploads bypass the static-site proxy and go directly to the backend.
  - Rewrite routes: `/api/*` → `https://campus-water-portal-api.onrender.com/api/*` (priority 0); `/*` → `/index.html` for SPA routing (priority 1).
  - Session cookies work through the same-origin `/api/*` rewrite; `/api/v1/auth/refresh` uses the `refresh_token` and `csrf_token` cookies set on the frontend origin.
- Backend (Render web service `campus-water-portal-api`): `https://campus-water-portal-api.onrender.com`
  - Docker runtime with root directory `backend`, health check path `/health` (lightweight; `/health/ready` checks DB, storage, and AI and is intentionally not the platform health check).
  - Managed PostgreSQL + PostGIS on Neon (free tier) and private photo storage on Backblaze B2 (free tier, S3-compatible).
  - `WEB_CONCURRENCY=1`, `RATE_LIMIT_BACKEND=memory`, `COOKIE_SECURE=true`, `CORS_ORIGINS=https://campus-water-portal.onrender.com`.
  - AI stays enabled on the 512 MB free instance with `PRIVACY_BLUR_ENABLED=true`, `PHOTO_MAX_DIMENSION=1024`, and the bundled demo artifacts at `/app/ml_artifacts/photo_classifier_demo/photo_classifier.onnx` and `/app/ml_artifacts/photo_blockage.onnx`. Stored photos are capped at 1024 px on the longest side; uploads take roughly 6–16 seconds on the shared 0.1 CPU.
  - `SCHEDULER_ENABLED=false` in the demo so optional background jobs do not contend with the free CPU. Enable it only after keep-alive is reliable.
- Render's free web service sleeps after 15 minutes idle. `.github/workflows/keepalive.yml` pings `/health` from GitHub Actions, and a free uptime monitor (for example UptimeRobot, no card required) should check `https://campus-water-portal-api.onrender.com/health` every 5 minutes to keep the backend warm. The frontend static site does not sleep.
- Pushing to `main` triggers automatic Render redeploys for both services (when files in the relevant root directory change).
- Demo accounts and seeded records are synthetic; rotate all demo passwords and production secrets before real use.

## Legacy Vercel + Railway notes (historical)

The project was previously deployed with a Vercel frontend and Railway backend/gateway. That Vercel project and Railway deployment are retired; use the Render deployment above.

## Production checklist

Set these in the deployment environment (never commit real secrets):

- `APP_ENV=production`
- `APP_SECRET_KEY` — strong random value, at least 32 characters.
- `COOKIE_SECURE=true` and serve over HTTPS.
- `CORS_ORIGINS` — the exact public frontend origin(s), comma-separated. For the current Render demo: `https://campus-water-portal.onrender.com`.
- `DATABASE_URL` — managed PostgreSQL with PostGIS.
- `S3_*` — real private bucket and credentials.
- `TRUSTED_PROXY_IPS` — the load balancer/proxy CIDR(s) that set `X-Forwarded-For`.
  Leave empty if the backend is not behind a trusted proxy.
- `RATE_LIMIT_BACKEND=redis` and `REDIS_URL` — share rate limits across workers and
  allow `WEB_CONCURRENCY>1`. Use `memory` only for a single process. The app
  refuses multiple workers unless the shared store is configured.
- `WEB_CONCURRENCY` — number of Uvicorn workers; raise only with the Redis store and enough memory for a model copy per worker. Keep `1` on the current Render free demo.
- `SCHEDULER_ENABLED=true` on exactly one instance if jobs should run (disabled in the current Render demo; see above).
- `SMTP_*` and Open-Meteo are optional; jobs stay disabled unless enabled.

Run `docker compose config` to confirm the resolved environment before deploying.

## Reverse proxy / TLS

Terminate TLS at a reverse proxy (nginx, Caddy, or a cloud load balancer) and
forward to the frontend container. The backend must see the proxy as a trusted
peer via `TRUSTED_PROXY_IPS` before it honors `X-Forwarded-For`. The frontend
nginx already sets `X-Forwarded-For` and `X-Forwarded-Proto`.

## Health and smoke checks

```sh
curl -f http://127.0.0.1:8001/health/ready
curl -f http://127.0.0.1:8080/api/v1/meta
curl -f https://campus-water-portal-api.onrender.com/health
curl -f https://campus-water-portal-api.onrender.com/health/ready
curl -f https://campus-water-portal.onrender.com/api/v1/meta
```

Then log in through the UI, create a campus and asset, submit a report, confirm it,
and verify ticket/notification creation.

## Public hosting

A public URL needs a host and domain you control (for example a VM, Render, Fly.io,
or a managed container service) plus credentials. This repository does not include
provider credentials. Once a host is available, deploy the same Compose stack or
the backend/frontend images separately, set the production variables above, and
point DNS at the proxy.
