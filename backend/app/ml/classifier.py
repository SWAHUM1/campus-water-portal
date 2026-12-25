import logging
import threading
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.core.errors import AppError
from app.ml.contracts import (
    CLASS_NAMES,
    IMAGE_SIZE,
    IMAGENET_MEAN,
    IMAGENET_STD,
    load_artifact_metadata,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClassificationResult:
    label: str
    confidence: float
    probabilities: dict[str, float]
    model_version: str
    needs_review: bool
    demo: bool


def load_onnxruntime():
    try:
        import onnxruntime
    except ImportError as exc:
        raise AppError(
            503,
            "AI_UNAVAILABLE",
            "ONNX Runtime is not installed; manual labelling is required.",
        ) from exc
    return onnxruntime


def decode_image(data: bytes, settings: Settings) -> Image.Image:
    if not data:
        raise AppError(422, "INVALID_IMAGE", "Uploaded image is empty")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise AppError(
            413,
            "FILE_TOO_LARGE",
            f"Each photo must be at most {settings.max_upload_mb} MB",
        )
    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(BytesIO(data)) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
            image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError(415, "UNSUPPORTED_FILE_TYPE", "Uploaded file is not a valid image") from exc
    if image.width * image.height > settings.max_image_pixels:
        raise AppError(413, "FILE_TOO_LARGE", "Image dimensions are too large")
    if max(image.size) > settings.photo_max_dimension:
        image.thumbnail(
            (settings.photo_max_dimension, settings.photo_max_dimension),
            Image.Resampling.LANCZOS,
        )
    return image


def preprocess_image(image: Image.Image) -> np.ndarray:
    scale = 256 / min(image.width, image.height)
    resized_width = max(IMAGE_SIZE, round(image.width * scale))
    resized_height = max(IMAGE_SIZE, round(image.height * scale))
    resized = image.resize((resized_width, resized_height), Image.Resampling.LANCZOS)
    left = (resized_width - IMAGE_SIZE) // 2
    top = (resized_height - IMAGE_SIZE) // 2
    cropped = resized.crop((left, top, left + IMAGE_SIZE, top + IMAGE_SIZE))
    array = np.asarray(cropped, dtype=np.float32) / 255.0
    array = (array - np.asarray(IMAGENET_MEAN, dtype=np.float32)) / np.asarray(
        IMAGENET_STD, dtype=np.float32
    )
    return np.transpose(array, (2, 0, 1))[None, ...].astype(np.float32)


def _softmax(logits: np.ndarray) -> np.ndarray:
    shifted = logits - np.max(logits)
    exponentiated = np.exp(shifted)
    return exponentiated / np.sum(exponentiated)


class ClassifierService:
    def __init__(self, path: str | Path | None = None) -> None:
        self._lock = threading.RLock()
        self._path = str(path) if path else None
        self._session = None
        self._metadata: dict[str, Any] | None = None
        self._error: str | None = None
        self._loaded_target: str | None = None
        self._binary_session = None
        self._binary_metadata: dict[str, Any] | None = None
        self._binary_error: str | None = None
        self._binary_loaded_target: str | None = None

    @property
    def path(self) -> str | None:
        return self._path

    @property
    def metadata(self) -> dict[str, Any] | None:
        return self._metadata

    def _configured_path(self) -> str | None:
        settings = get_settings()
        return settings.photo_classifier_onnx_path or None

    def _configured_binary_path(self) -> str | None:
        return get_settings().photo_blockage_onnx_path or None

    def _reset(self) -> None:
        self._session = None
        self._metadata = None
        self._error = None
        self._binary_session = None
        self._binary_metadata = None
        self._binary_error = None

    def _desired_path(self) -> str | None:
        return self._path or self._configured_path()

    def _desired_binary_path(self) -> str | None:
        return self._configured_binary_path()

    def _load_locked(self, target: str | None) -> dict[str, Any]:
        self._reset()
        self._loaded_target = target
        binary_target = self._desired_binary_path()
        self._binary_loaded_target = binary_target
        onnxruntime = None
        if target:
            artifact = Path(target)
            if not artifact.is_file():
                self._error = f"Classifier artifact not found: {target}"
            else:
                try:
                    metadata = load_artifact_metadata(artifact, expected_kind="photo_classifier")
                    onnxruntime = load_onnxruntime()
                    session = onnxruntime.InferenceSession(
                        str(artifact),
                        providers=["CPUExecutionProvider"],
                    )
                    self._metadata = metadata
                    self._session = session
                except Exception as exc:
                    self._error = str(exc)
                    logger.warning("Unable to load photo classifier", exc_info=True)
        if binary_target and self._session is not None:
            binary_artifact = Path(binary_target)
            if not binary_artifact.is_file():
                self._binary_error = f"Blockage classifier artifact not found: {binary_target}"
            else:
                try:
                    onnxruntime = onnxruntime or load_onnxruntime()
                    metadata = load_artifact_metadata(
                        binary_artifact, expected_kind="blockage_classifier"
                    )
                    self._binary_session = onnxruntime.InferenceSession(
                        str(binary_artifact),
                        providers=["CPUExecutionProvider"],
                    )
                    self._binary_metadata = metadata
                except Exception as exc:
                    self._binary_error = str(exc)
                    logger.warning("Unable to load blockage classifier", exc_info=True)
        return self.status()

    def reload(self, path: str | Path | None = None) -> dict[str, Any]:
        with self._lock:
            if path is not None:
                self._path = str(path)
            return self._load_locked(self._desired_path())

    def _ensure_loaded(self) -> None:
        target = self._desired_path()
        binary_target = self._desired_binary_path()
        if (
            self._loaded_target == target
            and self._binary_loaded_target == binary_target
            and (self._session is not None or self._error is not None)
            and (
                self._binary_session is not None
                or self._binary_error is not None
                or not binary_target
            )
        ):
            return
        self._load_locked(target)

    def status(self) -> dict[str, Any]:
        metadata = self._metadata or {}
        return {
            "available": self._session is not None,
            "version": metadata.get("version"),
            "demo": bool(metadata.get("demo", False)),
            "provenance": metadata.get("provenance"),
            "metrics": metadata.get("metrics") or {},
            "classes": list(CLASS_NAMES),
            "threshold": get_settings().ai_confidence_threshold,
            "error": self._error,
            "blockage_model": {
                "available": self._binary_session is not None,
                "version": (self._binary_metadata or {}).get("version"),
                "demo": bool((self._binary_metadata or {}).get("demo", False)),
                "provenance": (self._binary_metadata or {}).get("provenance"),
                "metrics": (self._binary_metadata or {}).get("metrics") or {},
                "error": self._binary_error,
            },
        }

    def classify_bytes(self, data: bytes) -> ClassificationResult:
        settings = get_settings()
        image = decode_image(data, settings)
        return self.classify_image(image, settings=settings)

    def classify_image(
        self,
        image: Image.Image,
        *,
        settings: Settings | None = None,
    ) -> ClassificationResult:
        active_settings = settings or get_settings()
        with self._lock:
            self._ensure_loaded()
            if self._session is None or self._metadata is None:
                raise AppError(
                    503,
                    "AI_UNAVAILABLE",
                    "Photo classifier artifact is not installed; manual labelling is required.",
                )
            try:
                input_meta = self._session.get_inputs()[0]
                tensor = preprocess_image(image)
                outputs = self._session.run(None, {input_meta.name: tensor})
                logits = np.asarray(outputs[0], dtype=np.float32).reshape(-1)
                if logits.shape[0] != len(CLASS_NAMES):
                    raise ValueError(
                        f"Classifier returned {logits.shape[0]} scores; expected {len(CLASS_NAMES)}"
                    )
                probabilities = _softmax(logits)
                metadata = self._metadata
                if self._binary_session is not None and self._binary_metadata is not None:
                    binary_input = self._binary_session.get_inputs()[0]
                    binary_outputs = self._binary_session.run(None, {binary_input.name: tensor})
                    binary_scores = np.asarray(binary_outputs[0], dtype=np.float32).reshape(-1)
                    if binary_scores.shape[0] == 1:
                        blocked_probability = float(binary_scores[0])
                    elif binary_scores.shape[0] == 2:
                        blocked_probability = float(_softmax(binary_scores)[1])
                    else:
                        raise ValueError(
                            "Blockage classifier returned "
                            f"{binary_scores.shape[0]} scores; expected 1 or 2"
                        )
                    blocked_probability = min(max(blocked_probability, 0.0), 1.0)
                    other_names = [name for name in CLASS_NAMES if name != "blocked"]
                    other_total = float(
                        sum(probabilities[CLASS_NAMES.index(name)] for name in other_names)
                    )
                    combined = {"blocked": blocked_probability}
                    for name in other_names:
                        share = (
                            float(probabilities[CLASS_NAMES.index(name)]) / other_total
                            if other_total > 0
                            else 1 / len(other_names)
                        )
                        combined[name] = (1.0 - blocked_probability) * share
                    probabilities = np.asarray(
                        [combined[name] for name in CLASS_NAMES], dtype=np.float32
                    )
                    metadata = {
                        **metadata,
                        "version": f"{metadata['version']}+{self._binary_metadata['version']}",
                    }
                label = CLASS_NAMES[int(np.argmax(probabilities))]
                confidence = float(np.max(probabilities))
            except AppError:
                raise
            except Exception as exc:
                logger.exception("Photo classification failed")
                raise AppError(
                    503,
                    "AI_UNAVAILABLE",
                    "Photo classifier failed; manual labelling is required.",
                ) from exc

        return ClassificationResult(
            label=label,
            confidence=confidence,
            probabilities={
                name: float(probabilities[index]) for index, name in enumerate(CLASS_NAMES)
            },
            model_version=str(metadata["version"]),
            needs_review=confidence < active_settings.ai_confidence_threshold,
            demo=bool(metadata.get("demo", False)),
        )


classifier_service = ClassifierService()


def get_classifier() -> ClassifierService:
    return classifier_service


def reset_classifier() -> None:
    classifier_service.reload()
