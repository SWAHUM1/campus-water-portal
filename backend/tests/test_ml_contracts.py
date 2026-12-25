import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.core.config import Settings
from app.core.errors import AppError
from app.ml.classifier import ClassifierService, preprocess_image
from app.ml.contracts import (
    CLASS_NAMES,
    FEATURE_NAMES,
    NO_INSPECTION_SENTINEL_DAYS,
    STATUS_TO_CODE,
    asset_type_code,
    load_artifact_metadata,
    metadata_path,
    status_code,
)
from app.ml.risk import RULES_MODEL_VERSION, RiskModelService, rule_score


class _Input:
    name = "images"


class _Session:
    def __init__(self, logits):
        self.logits = logits

    def get_inputs(self):
        return [_Input()]

    def run(self, _outputs, feed):
        assert feed["images"].shape == (1, 3, 224, 224)
        assert feed["images"].dtype == np.float32
        return [np.asarray([self.logits], dtype=np.float32)]


def test_serving_contract_is_canonical():
    assert CLASS_NAMES == ("blocked", "clear", "overflow", "partial")
    assert STATUS_TO_CODE == {"clear": 0, "partial": 1, "blocked": 2, "overflow": 3}
    assert NO_INSPECTION_SENTINEL_DAYS == 365
    assert tuple(FEATURE_NAMES) == (
        "days_since_inspect",
        "blocked_count_90d",
        "last_status_code",
        "rain_3d_mm",
        "rain_7d_mm",
        "asset_type_code",
    )
    assert status_code(None) == 0
    assert status_code("blocked") == 2
    assert asset_type_code("stormwater_drain") == 4
    assert asset_type_code("custom_type") >= 1000


def test_artifact_metadata_validates_kind_and_sidecar(tmp_path: Path):
    artifact = tmp_path / "classifier.onnx"
    artifact.write_bytes(b"fake")
    metadata = load_artifact_metadata(artifact, expected_kind="photo_classifier")
    assert metadata["version"].startswith("artifact-")
    assert metadata["demo"] is False
    assert metadata["classes"] == list(CLASS_NAMES)
    assert metadata_path(artifact).name == "classifier.onnx.json"

    path = metadata_path(artifact)
    path.write_text(
        json.dumps(
            {
                "kind": "photo_classifier",
                "version": "v1",
                "classes": ["clear", "blocked", "partial", "overflow"],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="classes must be exactly"):
        load_artifact_metadata(artifact, expected_kind="photo_classifier")


def test_preprocess_and_fake_classifier_softmax():
    service = ClassifierService()
    service._session = _Session([0.1, 4.0, -1.0, 0.2])
    service._metadata = {"version": "demo-v1", "demo": True}
    service._error = None

    image = Image.new("RGB", (640, 480), (20, 80, 140))
    tensor = preprocess_image(image)
    assert tensor.shape == (1, 3, 224, 224)
    assert tensor.dtype == np.float32

    result = service.classify_image(image, settings=Settings(database_url="sqlite://"))
    assert result.label == "clear"
    assert 0.9 < result.confidence <= 1.0
    assert result.model_version == "demo-v1"
    assert result.demo is True
    assert abs(sum(result.probabilities.values()) - 1.0) < 1e-6


def test_classifier_unavailable_when_no_artifact():
    service = ClassifierService()
    service.reload()
    with pytest.raises(AppError) as exc:
        service.classify_image(Image.new("RGB", (32, 32)))
    assert exc.value.code == "AI_UNAVAILABLE"


def test_rules_risk_contract():
    base = {
        "days_since_inspect": 70,
        "blocked_count_90d": 2,
        "last_status_code": 2,
        "rain_3d_mm": 30,
        "rain_7d_mm": 60,
        "asset_type_code": 4,
    }
    prediction = rule_score(base)
    assert prediction.model_version == RULES_MODEL_VERSION
    assert prediction.source == "rules"
    assert 0 < prediction.risk <= 1
    assert prediction.top_factors["scoring_mode"] == "rules"
    assert "blocked_3plus_90d" not in prediction.top_factors["rule_hits"]
    assert "blocked_twice_90d" in prediction.top_factors["rule_hits"]

    with pytest.raises(AppError) as exc:
        rule_score({"days_since_inspect": 1})
    assert exc.value.code == "RISK_FEATURES_MISSING"


def test_risk_model_falls_back_to_rules():
    service = RiskModelService()
    service.reload()
    prediction = service.score(
        {
            "days_since_inspect": 1,
            "blocked_count_90d": 0,
            "last_status_code": 0,
            "rain_3d_mm": 0,
            "rain_7d_mm": 0,
            "asset_type_code": 4,
        }
    )
    assert prediction.source == "rules"
