"""Upload validation based on actual file content (magic bytes + parsing), never on the
client-supplied extension or MIME type alone."""

from __future__ import annotations

import hashlib
import io
import re
from dataclasses import dataclass, field

import pymupdf
from PIL import Image, UnidentifiedImageError

from app.core.config import get_settings
from app.core.errors import AppError

PDF_MAGIC = b"%PDF-"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"


class UploadRejected(AppError):
    status_code = 422


@dataclass(slots=True)
class ValidatedFile:
    mime_type: str
    extension: str
    size_bytes: int
    sha256: str
    page_count: int
    warnings: list[str] = field(default_factory=list)


def sniff_mime(data: bytes) -> str | None:
    head = data[:1024]
    if head.lstrip()[:5] == PDF_MAGIC or PDF_MAGIC in head[:1024]:
        return "application/pdf"
    if head.startswith(PNG_MAGIC):
        return "image/png"
    if head.startswith(JPEG_MAGIC):
        return "image/jpeg"
    return None


def safe_display_name(filename: str | None, fallback: str) -> str:
    name = (filename or "").rsplit("/", 1)[-1].rsplit("\\", 1)[-1]
    name = re.sub(r"[^\w.\- ()]", "_", name).strip(" .")[:150]
    return name or fallback


def validate_upload(data: bytes, declared_mime: str | None = None) -> ValidatedFile:
    settings = get_settings()
    size = len(data)
    if size == 0:
        raise UploadRejected("The file is empty.", code="empty_file")
    if size > settings.max_upload_bytes:
        raise UploadRejected(
            f"The file is larger than the {settings.max_upload_bytes // (1024 * 1024)} MB limit.",
            code="file_too_large",
            status_code=413,
        )
    mime = sniff_mime(data)
    if mime is None:
        raise UploadRejected("Only PDF, JPG and PNG files are supported.", code="unsupported_file_type", status_code=415)
    warnings: list[str] = []
    if declared_mime and declared_mime not in (mime, "application/octet-stream"):
        warnings.append("declared_type_mismatch")
    sha = hashlib.sha256(data).hexdigest()

    if mime == "application/pdf":
        try:
            doc = pymupdf.open(stream=data, filetype="pdf")
        except Exception as exc:
            raise UploadRejected("The PDF appears to be damaged and could not be opened.", code="corrupted_file") from exc
        try:
            if doc.needs_pass or doc.is_encrypted:
                raise UploadRejected("This PDF is password-protected. Please upload an unprotected copy.", code="password_protected")
            pages = doc.page_count
            if pages == 0:
                raise UploadRejected("The PDF has no pages.", code="empty_file")
            if pages > settings.max_pdf_pages:
                raise UploadRejected(f"The PDF has {pages} pages; the limit is {settings.max_pdf_pages}.", code="too_many_pages")
            # Touch every page to detect structural corruption early.
            for page in doc:
                _ = page.rect
            if doc.is_repaired:
                warnings.append("pdf_repaired")
        finally:
            doc.close()
        return ValidatedFile(mime, "pdf", size, sha, pages, warnings)

    Image.MAX_IMAGE_PIXELS = settings.max_image_pixels
    try:
        with Image.open(io.BytesIO(data)) as img:
            img.verify()
        with Image.open(io.BytesIO(data)) as img:
            width, height = img.size
            img.load()  # decodes fully; raises on truncated data / decompression bombs
    except Image.DecompressionBombError as exc:
        raise UploadRejected("The image resolution is too large.", code="image_too_large") from exc
    except (UnidentifiedImageError, OSError, SyntaxError) as exc:
        raise UploadRejected("The image appears to be damaged and could not be opened.", code="corrupted_file") from exc
    if width < 300 or height < 300:
        raise UploadRejected("The image resolution is too low to read reliably.", code="image_too_small")
    if width * height < 1_000_000:
        warnings.append("low_resolution")
    return ValidatedFile(mime, "png" if mime == "image/png" else "jpg", size, sha, 1, warnings)
