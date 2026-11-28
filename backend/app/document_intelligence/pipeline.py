"""Document intelligence pipeline: native PDF text extraction or OCR → candidate test rows,
followed by an independent verification pass against the original document."""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

import numpy as np
import pymupdf
from rapidfuzz import fuzz

from app.clinical_engine.catalog import Catalog
from app.clinical_engine.units import canonical_unit
from app.clinical_engine.values import parse_number
from app.core.config import get_settings
from app.core.errors import PermanentProcessingError
from app.core.logging import get_logger
from app.document_intelligence.lab_parser import FLAG_TOKEN, ReportMetadata, extract_metadata, parse_lines, redact_identifiers
from app.document_intelligence.layout import Word, build_lines
from app.document_intelligence.ocr import OCREngine, primary_engine, secondary_engine
from app.document_intelligence.preprocessing import PreparedImage, deskew, load_image, prepare
from app.schemas.domain import RawResult

log = get_logger(__name__)

MIN_NATIVE_CHARS = 40


@dataclass(slots=True)
class PageExtraction:
    page_number: int
    method: str  # native_pdf | ocr
    ocr_engine: str | None
    width: float
    height: float
    rotation_applied: int = 0
    deskew_angle: float | None = None
    mean_confidence: float | None = None
    char_count: int = 0
    quality_flags: list[str] = field(default_factory=list)
    text: str = ""


@dataclass(slots=True)
class ExtractionResult:
    pages: list[PageExtraction]
    raw_results: list[RawResult]
    metadata: ReportMetadata
    extraction_method: str
    quality_flags: list[str] = field(default_factory=list)


def _pdf_words(page: pymupdf.Page) -> list[Word]:
    words = []
    mat = page.rotation_matrix
    for x0, y0, x1, y1, text, *_ in page.get_text("words"):
        r = pymupdf.Rect(x0, y0, x1, y1) * mat
        words.append(Word(text=text, x0=r.x0, y0=r.y0, x1=r.x1, y1=r.y1, conf=1.0))
    return words


def _render_gray(page: pymupdf.Page, dpi: int) -> np.ndarray:
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY, alpha=False)
    return np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width).copy()


def prepare_page(img: np.ndarray, engine: OCREngine | None) -> PreparedImage:
    """Deterministic page preparation shared by extraction and verification."""
    prepared = prepare(img)
    detect = getattr(engine, "detect_skew", None)
    if detect is not None:
        angle = detect(prepared.image)
        if angle is not None and 0.25 <= abs(angle) <= 15:
            prepared.image = deskew(prepared.image, angle)
            prepared.deskew_angle = round((prepared.deskew_angle or 0) + angle, 2)
            if "deskewed" not in prepared.quality_flags:
                prepared.quality_flags.append("deskewed")
    return prepared


def _ocr_page(gray_or_bgr: np.ndarray, engine: OCREngine | None, page_number: int) -> tuple[list[Word], PageExtraction, np.ndarray]:
    if engine is None:
        raise PermanentProcessingError(
            "ocr_unavailable", "This report needs text recognition (OCR), which is not available on this server."
        )
    prepared = prepare_page(gray_or_bgr, engine)
    words = engine.recognize(prepared.image)
    confs = [w.conf for w in words]
    page = PageExtraction(
        page_number=page_number,
        method="ocr",
        ocr_engine=engine.name,
        width=float(prepared.image.shape[1]),
        height=float(prepared.image.shape[0]),
        rotation_applied=prepared.rotation_applied,
        deskew_angle=prepared.deskew_angle,
        mean_confidence=round(statistics.fmean(confs), 3) if confs else 0.0,
        char_count=sum(len(w.text) for w in words),
        quality_flags=list(prepared.quality_flags),
    )
    if confs and statistics.fmean(confs) < 0.75:
        page.quality_flags.append("low_ocr_confidence")
    return words, page, prepared.image


def extract_document(data: bytes, mime: str, catalog: Catalog) -> ExtractionResult:
    settings = get_settings()
    pages: list[PageExtraction] = []
    results: list[RawResult] = []
    page_texts: list[str] = []
    engine = None

    def handle(words: list[Word], page: PageExtraction, source: str) -> None:
        lines = build_lines(words)
        text = "\n".join(ln.text for ln in lines)
        page.text = redact_identifiers(text)
        page_texts.append(text)
        rows = parse_lines(
            lines,
            page_number=page.page_number,
            catalog=catalog,
            extraction_source=source,
            page_width=page.width,
            page_height=page.height,
            row_offset=len(results),
        )
        results.extend(rows)
        pages.append(page)

    if mime == "application/pdf":
        doc = pymupdf.open(stream=data, filetype="pdf")
        try:
            for i, pdf_page in enumerate(doc, start=1):
                words = _pdf_words(pdf_page)
                char_count = sum(len(w.text) for w in words)
                alpha = sum(ch.isalpha() for w in words for ch in w.text)
                if char_count >= MIN_NATIVE_CHARS and alpha >= 20:
                    rect = pdf_page.rect * pdf_page.rotation_matrix
                    handle(
                        words,
                        PageExtraction(
                            page_number=i,
                            method="native_pdf",
                            ocr_engine=None,
                            width=abs(rect.width),
                            height=abs(rect.height),
                            char_count=char_count,
                        ),
                        "native_text",
                    )
                else:
                    engine = engine or primary_engine()
                    gray = _render_gray(pdf_page, settings.ocr_render_dpi)
                    ocr_words, page, _ = _ocr_page(gray, engine, i)
                    handle(ocr_words, page, f"ocr_{engine.name}" if engine else "ocr_tesseract")
        finally:
            doc.close()
    else:
        engine = primary_engine()
        bgr = load_image(data)
        ocr_words, page, _ = _ocr_page(bgr, engine, 1)
        handle(ocr_words, page, f"ocr_{engine.name}" if engine else "ocr_tesseract")

    methods = {p.method for p in pages}
    method = "native_pdf" if methods == {"native_pdf"} else "ocr" if methods == {"ocr"} else "mixed"
    metadata = extract_metadata(page_texts)
    flags = sorted({f for p in pages for f in p.quality_flags} | set(metadata.injection_flags))
    if sum(p.char_count for p in pages) < 20:
        flags.append("no_readable_text")
    return ExtractionResult(pages=pages, raw_results=results, metadata=metadata, extraction_method=method, quality_flags=flags)


# ---------------------------------------------------------------------------------------
# Verification
# ---------------------------------------------------------------------------------------
def _norm_value(text: str) -> str:
    return re.sub(r"\s+", "", text).strip("*").lower()


def _numbers_agree(a: str, b: str) -> bool:
    a_clean = re.sub(r"^[<>≤≥=]+", "", _norm_value(a))
    b_clean = re.sub(r"^[<>≤≥=]+", "", _norm_value(b))
    va, _ = parse_number(a_clean)
    vb, _ = parse_number(b_clean)
    if va is None or vb is None:
        return a_clean == b_clean and bool(a_clean)
    # Exact numeric agreement is required: a one-digit or decimal-point difference matters.
    return va == vb


def verify_native(doc: pymupdf.Document, r: RawResult) -> RawResult:
    notes = list(r.verification_notes)
    if r.bbox is None or r.value_bbox is None:
        notes.append({"type": "no_geometry", "detail": "position of the value could not be confirmed"})
        return r.model_copy(update={"verification_status": "unverified", "verification_notes": notes})
    page = doc[r.page_number - 1]
    inv = ~page.rotation_matrix
    vb = pymupdf.Rect(r.value_bbox.x0 - 1, r.value_bbox.y0 - 1, r.value_bbox.x1 + 1, r.value_bbox.y1 + 1) * inv
    clip_text = page.get_text("text", clip=vb)
    value_ok = _norm_value(r.raw_value_text) in _norm_value(clip_text)
    # Association check: name and value share the same visual row.
    name_h = r.bbox.y1 - r.bbox.y0
    overlap = min(r.bbox.y1, r.value_bbox.y1) - max(r.bbox.y0, r.value_bbox.y0)
    same_row = overlap >= 0.4 * min(name_h, r.value_bbox.y1 - r.value_bbox.y0)
    band = pymupdf.Rect(r.bbox.x0, r.value_bbox.y0, r.value_bbox.x1, r.value_bbox.y1) * inv
    band_text = page.get_text("text", clip=band)
    name_head = _norm_value(r.original_name.split()[0]) if r.original_name.split() else ""
    name_ok = bool(name_head) and name_head[:4] in _norm_value(band_text)
    if value_ok and same_row and name_ok:
        notes.append({"type": "native_position_check", "detail": "value text and row position confirmed in the PDF"})
        return r.model_copy(update={"verification_status": "verified", "verification_notes": notes})
    notes.append({"type": "native_position_check_failed", "detail": f"value_ok={value_ok} same_row={same_row} name_ok={name_ok}"})
    return r.model_copy(update={"verification_status": "conflict", "verification_notes": notes})


def _value_token(text: str) -> str:
    tok = text.split()[0] if text.split() else ""
    return re.sub(r"\(?(HH|LL|H|L)\)?\*?$", "", tok)


def _row_agreement(lines: list, r: RawResult) -> list[str] | None:
    """Independent engine's full-page reading contains the test name and the same value on one
    row. Returns the tokens following the value on that row (used to recover an unreadable unit)."""
    target = _value_token(r.raw_value_text)
    name = r.original_name.lower()
    for line in lines:
        text = line.text.lower()
        if fuzz.partial_ratio(name, text) < 85:
            continue
        tokens = line.text.split()
        for i, tok in enumerate(tokens):
            if _numbers_agree(target, _value_token(tok)):
                return tokens[i + 1:]
    return None


def _unit_from_tokens(tokens: list[str]) -> str | None:
    for span in (3, 2, 1):
        for start in range(min(3, len(tokens))):
            cand = " ".join(tokens[start:start + span])
            if canonical_unit(cand) is not None:
                return cand
    return None


def verify_ocr(gray: np.ndarray, r: RawResult, secondary: OCREngine | None, page_lines: list | None, safety_relevant: bool) -> RawResult:
    notes = list(r.verification_notes)
    if secondary is None:
        notes.append({"type": "secondary_ocr_unavailable", "detail": "no independent OCR engine available"})
        return r.model_copy(update={"verification_status": "unverified", "verification_notes": notes})
    row_tail = _row_agreement(page_lines or [], r) if page_lines else None
    row_ok = row_tail is not None
    if row_ok and canonical_unit(r.unit_text) is None:
        # Primary engine's unit is unreadable; use the independent engine's reading of the same row.
        recovered = _unit_from_tokens([t for t in row_tail if not FLAG_TOKEN.match(t)])  # type: ignore[arg-type]
        if recovered:
            notes.append({"type": "unit_from_secondary_engine",
                          "detail": f"unit '{r.unit_text}' was unreadable; '{recovered}' read by the independent OCR engine"})
            r = r.model_copy(update={"unit_text": recovered})
    crop_ok = False
    secondary_token = ""
    if r.value_bbox is not None:
        h, w = gray.shape[:2]
        bw = r.value_bbox.x1 - r.value_bbox.x0
        bh = r.value_bbox.y1 - r.value_bbox.y0
        x0 = int(max(0, r.value_bbox.x0 - 0.25 * bw - 4))
        x1 = int(min(w, r.value_bbox.x1 + 0.25 * bw + 4))
        y0 = int(max(0, r.value_bbox.y0 - 0.3 * bh - 3))
        y1 = int(min(h, r.value_bbox.y1 + 0.3 * bh + 3))
        crop = gray[y0:y1, x0:x1]
        if crop.size:
            numeric = bool(re.search(r"\d", r.raw_value_text))
            target = _value_token(r.raw_value_text)
            for text, _conf in secondary.read_candidates(crop, numeric=numeric):
                tok = _value_token(text)
                secondary_token = secondary_token or tok
                if tok and _numbers_agree(target, tok):
                    crop_ok = True
                    break
    # Safety-relevant values need the row check (value AND row association confirmed).
    if row_ok or (crop_ok and not safety_relevant):
        detail = (
            "independent engine read the same value on the same row"
            if row_ok
            else "independent engine read the same value in the value region"
        )
        notes.append({"type": "dual_ocr_agreement", "engine": secondary.name, "detail": detail})
        return r.model_copy(update={"verification_status": "verified", "verification_notes": notes})
    suspicions = list(r.ocr_suspicions)
    if crop_ok:
        notes.append({"type": "row_association_unconfirmed", "detail": "value confirmed but its row could not be independently confirmed"})
        return r.model_copy(update={"verification_status": "unverified", "verification_notes": notes})
    sv, _ = parse_number(re.sub(r"^[<>]+", "", secondary_token)) if secondary_token else (None, [])
    suspicions.append(
        {
            "type": "dual_ocr_disagreement",
            "detail": f"{secondary.name} read '{secondary_token or '(nothing)'}'",
            **({"candidate": str(sv)} if sv is not None else {}),
        }
    )
    notes.append({"type": "dual_ocr_disagreement", "detail": "OCR engines disagree on this value"})
    return r.model_copy(update={"verification_status": "conflict", "verification_notes": notes, "ocr_suspicions": suspicions})


def verify_extraction(data: bytes, mime: str, raw_results: list[RawResult], catalog: Catalog) -> list[RawResult]:
    """Independently re-check each extracted value against the original document."""
    settings = get_settings()
    if not raw_results:
        return []

    def is_safety(r: RawResult) -> bool:
        m = catalog.match(r.original_name)
        return bool(m and m.analyte.safety_relevant)

    verified: list[RawResult] = []
    primary = primary_engine() if any(r.extraction_source.startswith("ocr") for r in raw_results) else None
    secondary = secondary_engine(primary) if primary is not None else None
    pages: dict[int, tuple[np.ndarray, list]] = {}

    def page_data(img: np.ndarray) -> tuple[np.ndarray, list]:
        gray = prepare_page(img, primary).image
        lines = build_lines(secondary.recognize(gray)) if secondary is not None else []
        return gray, lines

    if mime == "application/pdf":
        doc = pymupdf.open(stream=data, filetype="pdf")
        try:
            for r in raw_results:
                if r.extraction_source.startswith("native"):
                    verified.append(verify_native(doc, r))
                    continue
                if r.page_number not in pages:
                    pages[r.page_number] = page_data(_render_gray(doc[r.page_number - 1], settings.ocr_render_dpi))
                gray, lines = pages[r.page_number]
                verified.append(verify_ocr(gray, r, secondary, lines, is_safety(r)))
        finally:
            doc.close()
    else:
        gray, lines = page_data(load_image(data))
        verified = [verify_ocr(gray, r, secondary, lines, is_safety(r)) for r in raw_results]
    return verified
