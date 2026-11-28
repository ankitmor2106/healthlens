"""OCR engines (PaddleOCR primary, Tesseract secondary) behind a common interface.

The secondary engine is used to independently re-read safety-relevant values from the cropped
value region; agreement between two different engines is required before an OCR value is
marked as verified.
"""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.core.config import get_settings
from app.core.logging import get_logger
from app.document_intelligence.layout import Word
from app.document_intelligence.preprocessing import binarize

log = get_logger(__name__)


class OCREngine(Protocol):
    name: str

    def recognize(self, gray: np.ndarray) -> list[Word]: ...
    def read_region(self, gray: np.ndarray, numeric: bool = True) -> tuple[str, float]: ...
    def read_candidates(self, gray: np.ndarray, numeric: bool = True) -> list[tuple[str, float]]: ...


class TesseractEngine:
    name = "tesseract"

    def __init__(self) -> None:
        import pytesseract

        pytesseract.get_tesseract_version()  # raises if the binary is missing
        self._pt = pytesseract

    def recognize(self, gray: np.ndarray) -> list[Word]:
        data = self._pt.image_to_data(gray, config="--oem 1 --psm 6", output_type=self._pt.Output.DICT)
        words: list[Word] = []
        for i, text in enumerate(data["text"]):
            text = (text or "").strip()
            conf = float(data["conf"][i])
            if not text or conf < 0:
                continue
            x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
            words.append(Word(text=text, x0=x, y0=y, x1=x + w, y1=y + h, conf=max(0.0, min(1.0, conf / 100))))
        return words

    def read_candidates(self, gray: np.ndarray, numeric: bool = True) -> list[tuple[str, float]]:
        import cv2

        # Tesseract reads small crops poorly: normalise height and add a white border.
        h = max(gray.shape[0], 1)
        scale = max(1.0, 64.0 / h)
        img0 = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC) if scale > 1 else gray
        img0 = cv2.copyMakeBorder(img0, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=255)
        candidates: list[tuple[str, float]] = []
        configs = [f"--oem 1 --psm {psm}" for psm in ("7", "8")]
        if numeric:
            configs = [c + " -c tessedit_char_whitelist=0123456789.,<>" for c in configs] + configs
        for cfg in configs:
            for img in (img0, binarize(img0)):
                data = self._pt.image_to_data(img, config=cfg, output_type=self._pt.Output.DICT)
                toks = [
                    (t.strip(), float(c)) for t, c in zip(data["text"], data["conf"], strict=False) if t and t.strip() and float(c) >= 0
                ]
                if toks:
                    text = "".join(t for t, _ in toks) if numeric else " ".join(t for t, _ in toks)
                    candidates.append((text, min(c for _, c in toks) / 100))
        return candidates

    def read_region(self, gray: np.ndarray, numeric: bool = True) -> tuple[str, float]:
        cands = self.read_candidates(gray, numeric)
        return max(cands, key=lambda x: x[1]) if cands else ("", 0.0)


class PaddleEngine:
    name = "paddle"
    _lock = threading.Lock()

    def __init__(self) -> None:
        from paddleocr import PaddleOCR  # optional dependency

        try:  # PaddleOCR 2.x API
            self._ocr = PaddleOCR(use_angle_cls=True, lang="en", show_log=False)
            self._v3 = False
        except TypeError:  # PaddleOCR 3.x API
            self._ocr = PaddleOCR(lang="en", use_textline_orientation=True, use_doc_orientation_classify=False, use_doc_unwarping=False)
            self._v3 = True

    def _run(self, img: np.ndarray) -> list[tuple[list[list[float]], str, float]]:
        rgb = np.stack([img] * 3, axis=-1) if img.ndim == 2 else img
        with self._lock:  # PaddleOCR predictors are not thread-safe
            if self._v3:
                out = []
                for res in self._ocr.predict(rgb):
                    data = res.json.get("res", res.json) if hasattr(res, "json") else res
                    for poly, text, score in zip(data["rec_polys"], data["rec_texts"], data["rec_scores"], strict=False):
                        out.append((np.asarray(poly).tolist(), text, float(score)))
                return out
            raw = self._ocr.ocr(rgb, cls=True) or []
        out = []
        for page in raw:
            for box, (text, score) in page or []:
                out.append((box, text, float(score)))
        return out

    def recognize(self, gray: np.ndarray) -> list[Word]:
        words: list[Word] = []
        for box, text, score in self._run(gray):
            xs = [p[0] for p in box]
            ys = [p[1] for p in box]
            # Paddle returns line-level boxes; split into words with proportional x positions.
            tokens = text.split()
            if not tokens:
                continue
            x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
            total = sum(len(t) for t in tokens) + len(tokens) - 1
            cursor = x0
            for tok in tokens:
                width = (x1 - x0) * len(tok) / max(total, 1)
                words.append(Word(text=tok, x0=cursor, y0=y0, x1=cursor + width, y1=y1, conf=score))
                cursor += width + (x1 - x0) / max(total, 1)
        return words

    def detect_skew(self, gray: np.ndarray) -> float | None:
        """Median text-box angle (degrees) from text detection only; robust to blur."""
        rgb = np.stack([gray] * 3, axis=-1) if gray.ndim == 2 else gray
        try:
            with self._lock:
                if self._v3:
                    return None
                raw = self._ocr.ocr(rgb, det=True, rec=False, cls=False) or []
        except Exception:  # noqa: BLE001
            return None
        angles = []
        for page in raw:
            for box in page or []:
                (x0, y0), (x1, y1) = box[0], box[1]
                if x1 - x0 > 40:
                    angles.append(float(np.degrees(np.arctan2(y1 - y0, x1 - x0))))
        if len(angles) < 5:
            return None
        return float(np.median(angles))

    def read_region(self, gray: np.ndarray, numeric: bool = True) -> tuple[str, float]:
        res = self._run(gray)
        if not res:
            return "", 0.0
        text = " ".join(t for _, t, _ in res)
        return text, min(s for _, _, s in res)

    def read_candidates(self, gray: np.ndarray, numeric: bool = True) -> list[tuple[str, float]]:
        text, conf = self.read_region(gray, numeric)
        return [(text, conf)] if text else []


@lru_cache(maxsize=4)
def _build(name: str) -> OCREngine | None:
    try:
        engine: OCREngine = PaddleEngine() if name == "paddle" else TesseractEngine()
        return engine
    except Exception as exc:  # noqa: BLE001 - optional engines may be unavailable
        log.warning("ocr engine unavailable", fields={"engine": name, "error": type(exc).__name__})
        return None


def primary_engine() -> OCREngine | None:
    choice = get_settings().ocr_primary_engine
    if choice == "auto":
        return _build("paddle") or _build("tesseract")
    return _build(choice)


def secondary_engine(primary: OCREngine | None) -> OCREngine | None:
    choice = get_settings().ocr_secondary_engine
    if choice == "none":
        return None
    engine = _build(choice)
    if engine is None or (primary is not None and engine.name == primary.name):
        # Fall back to the other engine so verification stays independent.
        other = "tesseract" if primary is not None and primary.name == "paddle" else "paddle"
        engine = _build(other)
        if engine is not None and primary is not None and engine.name == primary.name:
            return None
    return engine
