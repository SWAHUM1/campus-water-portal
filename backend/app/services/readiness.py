import logging
from typing import Any

import boto3
from botocore.config import Config
from sqlalchemy import text

from app.core.config import Settings
from app.db.session import engine
from app.ml.contracts import load_artifact_metadata
from app.ml.risk import RULES_MODEL_VERSION

logger = logging.getLogger(__name__)


def check_database() -> dict[str, Any]:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            extension = connection.execute(
                text("SELECT extversion FROM pg_extension WHERE extname = 'postgis'")
            ).scalar_one_or_none()
        if extension is None:
            return {
                "status": "error",
                "message": "PostGIS extension is not installed",
            }
        return {"status": "ok", "postgis_version": extension}
    except Exception:
        logger.exception("Database readiness check failed")
        return {"status": "error", "message": "Database connection failed"}


def check_storage(settings: Settings) -> dict[str, Any]:
    if not settings.storage_configured:
        return {"status": "error", "message": "Object storage is not configured"}

    try:
        client = boto3.client(
            "s3",
            endpoint_url=settings.s3_endpoint_url,
            aws_access_key_id=settings.s3_access_key,
            aws_secret_access_key=settings.s3_secret_key,
            region_name=settings.s3_region,
            use_ssl=settings.s3_use_ssl,
            config=Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                connect_timeout=2,
                read_timeout=2,
                retries={"max_attempts": 1, "mode": "standard"},
            ),
        )
        client.head_bucket(Bucket=settings.s3_bucket)
        return {
            "status": "ok",
            "bucket": settings.s3_bucket,
            "backend": settings.storage_backend,
        }
    except Exception:
        logger.exception("Object storage readiness check failed")
        return {"status": "error", "message": "Object storage check failed"}


def _artifact_status(path: str | None, *, kind: str, available: bool) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "available": available,
        "version": None,
        "demo": False,
        "provenance": None,
        "metrics": {},
        "error": None,
    }
    if not path:
        return payload
    if not available:
        payload["error"] = "Artifact path is configured but the file is missing"
        return payload
    try:
        metadata = load_artifact_metadata(path, expected_kind=kind)
    except ValueError as exc:
        payload["available"] = False
        payload["error"] = str(exc)
        return payload
    payload.update(
        {
            "version": metadata.get("version"),
            "demo": bool(metadata.get("demo", False)),
            "provenance": metadata.get("provenance"),
            "metrics": metadata.get("metrics") or {},
        }
    )
    return payload


def model_status(settings: Settings) -> dict[str, Any]:
    photo = _artifact_status(
        settings.photo_classifier_onnx_path,
        kind="photo_classifier",
        available=settings.photo_classifier_available,
    )
    photo["blockage_model"] = _artifact_status(
        settings.photo_blockage_onnx_path,
        kind="blockage_classifier",
        available=settings.photo_blockage_available,
    )
    risk = _artifact_status(
        settings.risk_model_path,
        kind="risk_model",
        available=settings.risk_model_available,
    )
    photo_available = bool(photo["available"])
    risk_available = bool(risk["available"])
    if photo_available and risk_available:
        status = "available"
    elif photo_available or risk_available:
        status = "partial"
    else:
        status = "unavailable"

    risk["fallback"] = RULES_MODEL_VERSION
    if not risk_available:
        risk["version"] = RULES_MODEL_VERSION
    return {
        "status": status,
        "photo_classifier": photo,
        "risk_model": risk,
        "mode": "manual" if not photo_available else "assisted",
        "confidence_threshold": settings.ai_confidence_threshold,
    }


def build_readiness(settings: Settings) -> tuple[dict[str, Any], bool]:
    database = check_database()
    storage = check_storage(settings)
    ai = model_status(settings)

    critical_ok = database["status"] == "ok" and storage["status"] == "ok"
    payload = {
        "status": "ok" if critical_ok else "error",
        "checks": {
            "database": database,
            "storage": storage,
            "ai": ai,
        },
        "version": settings.app_version,
        "environment": settings.app_env,
    }
    return payload, critical_ok
