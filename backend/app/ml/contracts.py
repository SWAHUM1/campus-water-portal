import hashlib
import json
from pathlib import Path
from typing import Any

CLASS_NAMES = ("blocked", "clear", "overflow", "partial")
BINARY_CLASS_NAMES = ("clear", "blocked")
CLASS_TO_INDEX = {name: index for index, name in enumerate(CLASS_NAMES)}
STATUS_TO_CODE = {
    "clear": 0,
    "partial": 1,
    "blocked": 2,
    "overflow": 3,
}
FEATURE_NAMES = (
    "days_since_inspect",
    "blocked_count_90d",
    "last_status_code",
    "rain_3d_mm",
    "rain_7d_mm",
    "asset_type_code",
)
NO_INSPECTION_SENTINEL_DAYS = 365
ASSET_TYPE_CODES = {
    "culvert": 0,
    "inlet": 1,
    "lake": 2,
    "pond": 3,
    "stormwater_drain": 4,
    "tank": 5,
}
IMAGE_SIZE = 224
IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def asset_type_code(code: str) -> int:
    if code in ASSET_TYPE_CODES:
        return ASSET_TYPE_CODES[code]
    digest = hashlib.sha256(code.encode("utf-8")).digest()
    return 1000 + int.from_bytes(digest[:2], "big") % 9000


def status_code(status: str | None) -> int:
    if status is None:
        return STATUS_TO_CODE["clear"]
    if status not in STATUS_TO_CODE:
        raise ValueError(f"Unknown health status: {status}")
    return STATUS_TO_CODE[status]


def metadata_path(artifact_path: str | Path) -> Path:
    path = Path(artifact_path)
    return path.with_suffix(path.suffix + ".json")


def _artifact_fingerprint(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()[:12]


def load_artifact_metadata(
    artifact_path: str | Path,
    *,
    expected_kind: str,
) -> dict[str, Any]:
    path = Path(artifact_path)
    sidecar = metadata_path(path)
    metadata: dict[str, Any] = {}
    if sidecar.is_file():
        try:
            metadata = json.loads(sidecar.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise ValueError(f"Invalid model metadata file: {sidecar}") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"Model metadata must be a JSON object: {sidecar}")

    metadata.setdefault("kind", expected_kind)
    metadata.setdefault("version", f"artifact-{_artifact_fingerprint(path)}")
    metadata.setdefault("provenance", "unknown")
    metadata.setdefault("demo", False)
    metadata.setdefault("metrics", {})
    metadata["artifact_path"] = str(path)
    metadata["metadata_path"] = str(sidecar) if sidecar.is_file() else None

    if metadata["kind"] != expected_kind:
        raise ValueError(
            f"Model metadata kind {metadata['kind']!r} does not match {expected_kind!r}"
        )

    if expected_kind == "photo_classifier":
        classes = metadata.get("classes")
        if classes is None:
            metadata["classes"] = list(CLASS_NAMES)
        elif tuple(classes) != CLASS_NAMES:
            raise ValueError(
                f"Photo classifier classes must be exactly {list(CLASS_NAMES)}, got {classes!r}"
            )
    elif expected_kind == "blockage_classifier":
        classes = metadata.get("classes")
        if classes is None:
            metadata["classes"] = list(BINARY_CLASS_NAMES)
        elif tuple(classes) != BINARY_CLASS_NAMES:
            raise ValueError(
                "Blockage classifier classes must be exactly "
                f"{list(BINARY_CLASS_NAMES)}, got {classes!r}"
            )
    elif expected_kind == "risk_model":
        features = metadata.get("feature_names")
        if features is None:
            metadata["feature_names"] = list(FEATURE_NAMES)
        elif tuple(features) != FEATURE_NAMES:
            raise ValueError(
                f"Risk model features must be exactly {list(FEATURE_NAMES)}, got {features!r}"
            )
    return metadata
