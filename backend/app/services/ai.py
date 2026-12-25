import logging
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.errors import AppError
from app.ml.classifier import get_classifier

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class AiSuggestion:
    status: str
    label: str | None
    confidence: float | None
    needs_review: bool
    model_version: str | None
    probabilities: dict[str, float] | None = None
    demo: bool = False


def unavailable_suggestion() -> AiSuggestion:
    return AiSuggestion(
        status="unavailable",
        label=None,
        confidence=None,
        needs_review=True,
        model_version=None,
    )


def suggest_status(photo_bytes: bytes | None = None) -> AiSuggestion:
    if photo_bytes is None:
        return unavailable_suggestion()
    classifier = get_classifier()
    if not get_settings().photo_classifier_available:
        return unavailable_suggestion()
    try:
        result = classifier.classify_bytes(photo_bytes)
    except AppError as exc:
        logger.warning("AI suggestion unavailable: %s", exc.message)
        return unavailable_suggestion()
    except Exception:
        logger.exception("Unexpected AI suggestion failure")
        return unavailable_suggestion()
    return AiSuggestion(
        status="ok",
        label=result.label,
        confidence=result.confidence,
        needs_review=result.needs_review,
        model_version=result.model_version,
        probabilities=result.probabilities,
        demo=result.demo,
    )
