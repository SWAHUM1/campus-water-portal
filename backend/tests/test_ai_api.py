from io import BytesIO

import pytest
from PIL import Image

from app.ml.classifier import ClassificationResult

PASSWORD = "correct-horse-battery-staple"


def _jpeg(color=(50, 120, 80)) -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (120, 90), color).save(buffer, format="JPEG")
    return buffer.getvalue()


def test_ai_status_and_unavailable_classification(
    client,
    user_factory,
    login_headers,
):
    user_factory("AiField", password=PASSWORD, role_name="field_user")
    user_factory("AiViewer", password=PASSWORD)
    user_factory("AiAdmin", password=PASSWORD, role_name="admin")
    field_headers = login_headers("AiField", PASSWORD)
    viewer_headers = login_headers("AiViewer", PASSWORD)
    admin_headers = login_headers("AiAdmin", PASSWORD)

    models = client.get("/api/v1/ai/models", headers=viewer_headers)
    assert models.status_code == 200, models.text
    payload = models.json()
    assert payload["status"] == "unavailable"
    assert payload["classes"] == ["blocked", "clear", "overflow", "partial"]
    assert payload["photo_classifier"]["available"] is False
    assert payload["risk_model"]["available"] is False

    classify = client.post(
        "/api/v1/ai/classify",
        headers=field_headers,
        files={"file": ("drain.jpg", _jpeg(), "image/jpeg")},
    )
    assert classify.status_code == 503
    assert classify.json()["error"]["code"] == "AI_UNAVAILABLE"

    reload_without_config = client.post("/api/v1/ai/reload", headers=admin_headers)
    assert reload_without_config.status_code == 503
    forbidden = client.post("/api/v1/ai/reload", headers=field_headers)
    assert forbidden.status_code == 403


def test_health_log_uses_available_classifier_suggestion(
    client,
    user_factory,
    login_headers,
    asset_factory,
    fake_storage,
    monkeypatch,
):
    from app.core.config import Settings
    from app.services import ai as ai_service

    field = user_factory("AiLogField", password=PASSWORD, role_name="field_user")
    headers = login_headers("AiLogField", PASSWORD)
    asset = asset_factory(created_by=field.id)

    class FakeClassifier:
        def classify_bytes(self, _data: bytes) -> ClassificationResult:
            return ClassificationResult(
                label="clear",
                confidence=0.91,
                probabilities={
                    "blocked": 0.02,
                    "clear": 0.91,
                    "overflow": 0.02,
                    "partial": 0.05,
                },
                model_version="demo-v1",
                needs_review=False,
                demo=True,
            )

    monkeypatch.setattr(Settings, "photo_classifier_available", property(lambda self: True))
    monkeypatch.setattr(ai_service, "get_classifier", lambda: FakeClassifier())

    response = client.post(
        "/api/v1/health-logs",
        headers=headers,
        data={"asset_id": str(asset.id), "notes": "Camera capture"},
        files=[("photos", ("clear.jpg", _jpeg(), "image/jpeg"))],
    )
    assert response.status_code == 201, response.text
    suggestion = response.json()["ai"]
    assert suggestion["status"] == "ok"
    assert suggestion["label"] == "clear"
    assert suggestion["confidence"] == pytest.approx(0.91)
    assert suggestion["needs_review"] is False
    assert suggestion["model_version"] == "demo-v1"
