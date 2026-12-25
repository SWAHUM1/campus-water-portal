# Backup and restore runbook

Back up two things: the PostgreSQL database (including PostGIS data) and the
MinIO bucket that stores photo objects. The database stores photo keys only, so a
DB-only backup cannot restore images.

## Database backup

```sh
mkdir -p backups
docker compose exec -T db pg_dump -U campus -d campus_water -Fc \
  > backups/campus_water_$(date +%Y%m%d_%H%M%S).dump
```

## Object storage backup

Mirror the private bucket to a local directory:

```sh
docker run --rm --network container:campus-water-portal-minio-1 \
  -v "$PWD/backups/minio:/backup" --entrypoint /bin/sh minio/mc -c \
  "mc alias set local http://127.0.0.1:9000 minioadmin minioadmin123 && \
   mc mirror local/campus-water-photos /backup/campus-water-photos"
```

Adjust credentials to match the deployment. Store both artefacts off-host and
apply your normal retention policy.

## Restore database

```sh
docker compose exec -T db pg_restore -U campus -d campus_water --clean --if-exists \
  < backups/campus_water_YYYYMMDD_HHMMSS.dump
docker compose exec -T backend alembic upgrade head
```

Restoring into a fresh database: create the database first, then run
`pg_restore` without `--clean`.

## Restore object storage

```sh
docker run --rm --network container:campus-water-portal-minio-1 \
  -v "$PWD/backups/minio:/backup" --entrypoint /bin/sh minio/mc -c \
  "mc alias set local http://127.0.0.1:9000 minioadmin minioadmin123 && \
   mc mirror /backup/campus-water-photos local/campus-water-photos"
```

Keep the bucket private (`mc anonymous set none local/campus-water-photos`).

## Verify a restore

1. `curl -f http://127.0.0.1:8001/health/ready`
2. Log in and open an asset with a known photo; confirm the signed URL loads.
3. Confirm a health log still links to its ticket and notifications.
4. Check `/api/v1/analytics/summary` returns non-zero counts if data existed.

## Rehearsal status

- Database: the dump/restore path was rehearsed into a scratch database
  (`campus_water_restore_check`) and row counts matched.
- Object storage: on 2026-12-02 the `campus-water-photos` bucket was mirrored to local
  disk, restored into a scratch bucket, and SHA-256 digests matched across source, backup,
  and restore (16 objects, 363,589 bytes). The scratch bucket and local copy were then
  removed.
- A full production restore into the live bucket has not been performed; rehearse that
  against staging before relying on this procedure for a real incident.
