import logging
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.core.config import get_settings
from app.core.errors import AppError
from app.ml.contracts import FEATURE_NAMES, load_artifact_metadata

logger = logging.getLogger(__name__)

RULES_MODEL_VERSION = "rules-v1"


@dataclass(frozen=True)
class RiskPrediction:
    risk: float
    top_factors: dict[str, Any]
    model_version: str
    features: dict[str, float]
    source: str


def _clip(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


def rule_score(features: dict[str, float]) -> RiskPrediction:
    missing = [name for name in FEATURE_NAMES if name not in features]
    if missing:
        raise AppError(
            422,
            "RISK_FEATURES_MISSING",
            "Risk features are incomplete",
            {"missing_features": missing},
        )

    contributions: dict[str, float] = {name: 0.0 for name in FEATURE_NAMES}
    hits: list[str] = []

    risk = 0.05
    days = features["days_since_inspect"]
    if days >= 60:
        contributions["days_since_inspect"] = 0.12
        hits.append("not_inspected_60d")
    elif days >= 30:
        contributions["days_since_inspect"] = 0.08
        hits.append("not_inspected_30d")
    elif days >= 14:
        contributions["days_since_inspect"] = 0.04
        hits.append("not_inspected_14d")

    blocked = features["blocked_count_90d"]
    if blocked >= 3:
        contributions["blocked_count_90d"] = 0.30
        hits.append("blocked_3plus_90d")
    elif blocked >= 2:
        contributions["blocked_count_90d"] = 0.24
        hits.append("blocked_twice_90d")
    elif blocked >= 1:
        contributions["blocked_count_90d"] = 0.12
        hits.append("blocked_90d")

    status = int(features["last_status_code"])
    if status == 3:
        contributions["last_status_code"] = 0.22
        hits.append("last_overflow")
    elif status == 2:
        contributions["last_status_code"] = 0.18
        hits.append("last_blocked")
    elif status == 1:
        contributions["last_status_code"] = 0.06
        hits.append("last_partial")

    rain_3d = features["rain_3d_mm"]
    if rain_3d >= 50:
        contributions["rain_3d_mm"] = 0.18
        hits.append("heavy_rain_3d")
    elif rain_3d >= 20:
        contributions["rain_3d_mm"] = 0.10
        hits.append("rain_3d")

    rain_7d = features["rain_7d_mm"]
    if rain_7d >= 100:
        contributions["rain_7d_mm"] = 0.15
        hits.append("heavy_rain_7d")
    elif rain_7d >= 40:
        contributions["rain_7d_mm"] = 0.08
        hits.append("rain_7d")

    for key in ("asset_type_code",):
        contributions[key] = 0.0

    risk += sum(contributions.values())
    top_factors = {
        **{name: round(float(features[name]), 4) for name in FEATURE_NAMES},
        "rule_hits": hits,
        "contributions": {name: round(value, 4) for name, value in contributions.items()},
        "scoring_mode": "rules",
    }
    return RiskPrediction(
        risk=_clip(risk),
        top_factors=top_factors,
        model_version=RULES_MODEL_VERSION,
        features={name: float(features[name]) for name in FEATURE_NAMES},
        source="rules",
    )


class RiskModelService:
    def __init__(self, path: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = str(path) if path else None
        self._booster = None
        self._metadata: dict[str, Any] | None = None
        self._error: str | None = None
        self._loaded_target: str | None = None

    def _configured_path(self) -> str | None:
        return get_settings().risk_model_path or None

    def _reset(self) -> None:
        self._booster = None
        self._metadata = None
        self._error = None

    def reload(self, path: str | Path | None = None) -> dict[str, Any]:
        target = str(path) if path is not None else (self._path or self._configured_path())
        with self._lock:
            self._path = target
            self._reset()
            if not target:
                return self.status()
            artifact = Path(target)
            if not artifact.is_file():
                self._error = f"Risk model artifact not found: {target}"
                return self.status()
            try:
                import lightgbm
            except ImportError:
                self._error = "LightGBM is not installed"
                logger.warning("LightGBM is not installed; using rules-v1")
                return self.status()
            try:
                metadata = load_artifact_metadata(artifact, expected_kind="risk_model")
                self._booster = lightgbm.Booster(model_file=str(artifact))
                self._metadata = metadata
            except Exception as exc:
                self._error = str(exc)
                logger.warning("Unable to load risk model", exc_info=True)
            return self.status()

    def _ensure_loaded(self) -> None:
        configured = self._configured_path()
        if self._path == configured and (self._booster is not None or self._error is not None):
            return
        self.reload(configured)

    def status(self) -> dict[str, Any]:
        metadata = self._metadata or {}
        return {
            "available": self._booster is not None,
            "fallback": RULES_MODEL_VERSION,
            "version": metadata.get("version") or RULES_MODEL_VERSION,
            "demo": bool(metadata.get("demo", False)),
            "provenance": metadata.get("provenance"),
            "metrics": metadata.get("metrics") or {},
            "feature_names": list(FEATURE_NAMES),
            "error": self._error,
        }

    def score(self, features: dict[str, float]) -> RiskPrediction:
        with self._lock:
            self._ensure_loaded()
            if self._booster is None or self._metadata is None:
                return rule_score(features)

            missing = [name for name in FEATURE_NAMES if name not in features]
            if missing:
                raise AppError(
                    503,
                    "RISK_MODEL_FEATURES_MISSING",
                    "Risk model input is missing required features",
                    {"missing_features": missing, "model_version": self._metadata["version"]},
                )
            try:
                row = np.asarray(
                    [[float(features[name]) for name in FEATURE_NAMES]],
                    dtype=np.float64,
                )
                predictions = self._booster.predict(row)
                risk = _clip(np.asarray(predictions).reshape(-1)[0])
                contributions = self._contributions(row)
                metadata = self._metadata
            except Exception as exc:
                logger.exception("Risk model inference failed")
                raise AppError(
                    503,
                    "RISK_MODEL_INFERENCE_FAILED",
                    "Risk model inference failed; no score was written.",
                ) from exc

        top_factors = {
            **{name: round(float(features[name]), 4) for name in FEATURE_NAMES},
            "contributions": contributions,
            "scoring_mode": "lightgbm",
        }
        return RiskPrediction(
            risk=risk,
            top_factors=top_factors,
            model_version=str(metadata["version"]),
            features={name: float(features[name]) for name in FEATURE_NAMES},
            source="lightgbm",
        )

    def _contributions(self, row: np.ndarray) -> dict[str, float]:
        try:
            values = np.asarray(self._booster.predict(row, pred_contrib=True)).reshape(-1)
        except Exception:
            return {}
        if values.shape[0] < len(FEATURE_NAMES):
            return {}
        return {name: round(float(values[index]), 6) for index, name in enumerate(FEATURE_NAMES)}


risk_model_service = RiskModelService()


def get_risk_model() -> RiskModelService:
    return risk_model_service


def reset_risk_model() -> None:
    risk_model_service.reload()
