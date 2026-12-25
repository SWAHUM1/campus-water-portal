import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings, get_settings
from app.core.errors import AppError

try:
    import cv2
    import numpy as np
except ImportError:
    cv2 = None
    np = None

FORMAT_TO_CONTENT_TYPE = {
    "JPEG": "image/jpeg",
    "PNG": "image/png",
    "WEBP": "image/webp",
}
FORMAT_TO_EXTENSION = {
    "JPEG": "jpg",
    "PNG": "png",
    "WEBP": "webp",
}


@dataclass(frozen=True)
class PreparedPhoto:
    data: bytes
    content_type: str
    original_filename: str | None
    size_bytes: int
    sha256: str
    phash: str
    width: int
    height: int
    privacy_blurred: bool
    blur_method: str | None
    storage_key: str


def _safe_filename(filename: str | None) -> str | None:
    if not filename:
        return None
    value = filename.replace("\\", "/").split("/")[-1].replace("\x00", "").strip()
    return value[:255] or None


def _to_rgb(image: Image.Image) -> Image.Image:
    if image.mode in {"RGBA", "LA"}:
        background = Image.new("RGB", image.size, (255, 255, 255))
        background.paste(image, mask=image.getchannel("A"))
        return background
    return image.convert("RGB")


def _difference_hash(image: Image.Image) -> str:
    small = image.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(small.tobytes())
    bits = 0
    for row in range(8):
        for column in range(8):
            left = pixels[row * 9 + column]
            right = pixels[row * 9 + column + 1]
            bits = (bits << 1) | (1 if left > right else 0)
    return f"{bits:016x}"


@lru_cache
def _cascade(name: str):
    if cv2 is None:
        return None
    path = Path(cv2.data.haarcascades) / name
    cascade = cv2.CascadeClassifier(str(path))
    return None if cascade.empty() else cascade


def _blur_privacy_regions(image: Image.Image) -> tuple[Image.Image, bool, str | None]:
    if cv2 is None or np is None:
        return image, False, None

    rgb = np.asarray(image)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    regions: list[tuple[int, int, int, int]] = []

    detectors = (
        ("haarcascade_frontalface_default.xml", (30, 30), 5),
        ("haarcascade_russian_plate_number.xml", (40, 15), 4),
    )
    for name, min_size, neighbours in detectors:
        cascade = _cascade(name)
        if cascade is None:
            continue
        found = cascade.detectMultiScale(
            gray,
            scaleFactor=1.1,
            minNeighbors=neighbours,
            minSize=min_size,
        )
        regions.extend(tuple(int(value) for value in rect) for rect in found)

    if not regions:
        return image, False, None

    height, width = gray.shape[:2]
    for x, y, region_width, region_height in regions:
        pad = max(4, int(max(region_width, region_height) * 0.15))
        x0 = max(0, x - pad)
        y0 = max(0, y - pad)
        x1 = min(width, x + region_width + pad)
        y1 = min(height, y + region_height + pad)
        if x1 <= x0 or y1 <= y0:
            continue
        region = bgr[y0:y1, x0:x1]
        sigma = max(8.0, min(region_width, region_height) / 3)
        bgr[y0:y1, x0:x1] = cv2.GaussianBlur(region, (0, 0), sigmaX=sigma, sigmaY=sigma)

    blurred = Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
    return blurred, True, "haar_face_plate_gaussian"


def _encode(image: Image.Image, image_format: str) -> bytes:
    buffer = BytesIO()
    if image_format == "JPEG":
        image.save(buffer, format="JPEG", quality=90, optimize=True)
    elif image_format == "PNG":
        image.save(buffer, format="PNG", optimize=True)
    elif image_format == "WEBP":
        image.save(buffer, format="WEBP", quality=90, method=6)
    else:
        raise AppError(
            415,
            "UNSUPPORTED_FILE_TYPE",
            "Only JPEG, PNG, and WebP images are supported",
        )
    return buffer.getvalue()


async def prepare_photo(
    upload: UploadFile,
    *,
    settings: Settings | None = None,
) -> PreparedPhoto:
    active_settings = settings or get_settings()
    max_bytes = active_settings.max_upload_mb * 1024 * 1024
    Image.MAX_IMAGE_PIXELS = active_settings.max_image_pixels

    raw = await upload.read(max_bytes + 1)
    if not raw:
        raise AppError(422, "INVALID_IMAGE", "Uploaded image is empty")
    if len(raw) > max_bytes:
        raise AppError(
            413,
            "FILE_TOO_LARGE",
            f"Each photo must be at most {active_settings.max_upload_mb} MB",
        )

    try:
        with Image.open(BytesIO(raw)) as probe:
            image_format = probe.format
            probe.verify()
        if image_format not in FORMAT_TO_CONTENT_TYPE:
            raise AppError(
                415,
                "UNSUPPORTED_FILE_TYPE",
                "Only JPEG, PNG, and WebP images are supported",
            )
        with Image.open(BytesIO(raw)) as source:
            image = ImageOps.exif_transpose(source)
            image.load()
    except AppError:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise AppError(415, "UNSUPPORTED_FILE_TYPE", "Uploaded file is not a valid image") from exc

    if image.width * image.height > active_settings.max_image_pixels:
        raise AppError(413, "FILE_TOO_LARGE", "Image dimensions are too large")

    if max(image.size) > active_settings.photo_max_dimension:
        image.thumbnail(
            (active_settings.photo_max_dimension, active_settings.photo_max_dimension),
            Image.Resampling.LANCZOS,
        )

    image = _to_rgb(image)
    privacy_blurred = False
    blur_method = None
    if active_settings.privacy_blur_enabled:
        image, privacy_blurred, blur_method = _blur_privacy_regions(image)

    encoded = _encode(image, image_format)
    now = datetime.now(UTC)
    extension = FORMAT_TO_EXTENSION[image_format]
    return PreparedPhoto(
        data=encoded,
        content_type=FORMAT_TO_CONTENT_TYPE[image_format],
        original_filename=_safe_filename(upload.filename),
        size_bytes=len(encoded),
        sha256=hashlib.sha256(encoded).hexdigest(),
        phash=_difference_hash(image),
        width=image.width,
        height=image.height,
        privacy_blurred=privacy_blurred,
        blur_method=blur_method,
        storage_key=f"photos/{now:%Y/%m}/{uuid4().hex}.{extension}",
    )
