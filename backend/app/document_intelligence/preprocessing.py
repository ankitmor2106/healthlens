"""Controlled image preprocessing for OCR (OpenCV).

Only geometry/contrast corrections are applied (orientation, deskew, denoise, contrast). The
original image is never altered on disk, and quality problems are reported as flags rather than
"enhanced away".
"""

from __future__ import annotations

import io
from dataclasses import dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageOps

from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(slots=True)
class PreparedImage:
    image: np.ndarray  # grayscale, corrected geometry
    rotation_applied: int = 0
    deskew_angle: float = 0.0
    quality_flags: list[str] = field(default_factory=list)
    blur_score: float = 0.0


def load_image(data: bytes) -> np.ndarray:
    with Image.open(io.BytesIO(data)) as img:
        img = ImageOps.exif_transpose(img)  # respect camera orientation metadata
        rgb = img.convert("RGB")
        arr = np.array(rgb)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)


def detect_orientation(gray: np.ndarray) -> int:
    """Return clockwise rotation (0/90/180/270) needed, using Tesseract OSD when available."""
    try:
        import pytesseract

        osd = pytesseract.image_to_osd(gray, config="--psm 0 -c min_characters_to_try=10", output_type=pytesseract.Output.DICT)
        angle = int(osd.get("rotate", 0)) % 360
        if float(osd.get("orientation_conf", 0)) < 1.5:
            return 0
        return angle
    except Exception:  # noqa: BLE001 - OSD unavailable or too little text
        return 0


def rotate(img: np.ndarray, angle_cw: int) -> np.ndarray:
    if angle_cw == 90:
        return cv2.rotate(img, cv2.ROTATE_90_CLOCKWISE)
    if angle_cw == 180:
        return cv2.rotate(img, cv2.ROTATE_180)
    if angle_cw == 270:
        return cv2.rotate(img, cv2.ROTATE_90_COUNTERCLOCKWISE)
    return img


def estimate_skew(gray: np.ndarray) -> float:
    """Estimate small skew angle (degrees) from text line structure (Hough on edges)."""
    edges = cv2.Canny(gray, 50, 150, apertureSize=3)
    lines = cv2.HoughLinesP(edges, 1, np.pi / 1800, threshold=200, minLineLength=gray.shape[1] // 4, maxLineGap=20)
    if lines is None:
        return 0.0
    angles = []
    for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
        if x2 == x1:
            continue
        ang = np.degrees(np.arctan2(y2 - y1, x2 - x1))
        if abs(ang) <= 15:
            angles.append(ang)
    if len(angles) < 3:
        return 0.0
    return float(np.median(angles))


def deskew(gray: np.ndarray, angle: float) -> np.ndarray:
    if abs(angle) < 0.3:
        return gray
    h, w = gray.shape[:2]
    m = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    return cv2.warpAffine(gray, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)


def prepare(bgr: np.ndarray, *, detect_rotation: bool = True) -> PreparedImage:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY) if bgr.ndim == 3 else bgr
    flags: list[str] = []
    h, w = gray.shape[:2]
    if max(h, w) < 1200:
        scale = 1600 / max(h, w)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
        flags.append("upscaled_low_resolution")
    blur = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    if blur < 60:
        flags.append("blurry")
    if float(gray.std()) < 30:
        flags.append("low_contrast")
    rotation = detect_orientation(gray) if detect_rotation else 0
    if rotation:
        gray = rotate(gray, rotation)
        flags.append(f"rotated_{rotation}")
    angle = estimate_skew(gray)
    if abs(angle) >= 0.3:
        gray = deskew(gray, angle)
        flags.append("deskewed")
    if "low_contrast" in flags:
        clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
        gray = clahe.apply(gray)
    gray = cv2.fastNlMeansDenoising(gray, None, h=7, templateWindowSize=7, searchWindowSize=21)
    return PreparedImage(
        image=gray, rotation_applied=rotation, deskew_angle=round(angle, 2), quality_flags=flags, blur_score=round(blur, 1)
    )


def binarize(gray: np.ndarray) -> np.ndarray:
    return cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15)
