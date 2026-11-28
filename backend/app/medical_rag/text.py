"""Text normalisation, boilerplate removal and heading-aware chunking."""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass

from app.clinical_engine.catalog import Catalog, normalise_test_name
from app.medical_rag.connectors.base import FetchedDocument, Section

_BOILERPLATE = re.compile(
    r"^(share|print|email|tweet|facebook|subscribe|sign up|skip to|cookie|we use cookies|back to top|"
    r"related information|on this page|español|learn more|related content)\b",
    re.I,
)
_TOKEN_RE = re.compile(r"\w+|[^\w\s]")


def approx_tokens(text: str) -> int:
    """Approximate subword token count (BERT-style tokenisers ≈ 1.2–1.3 tokens per word)."""
    return math.ceil(len(_TOKEN_RE.findall(text)) * 1.15)


def clean_section(section: Section) -> Section | None:
    lines = []
    for ln in section.text.splitlines():
        ln = ln.strip()
        if not ln or _BOILERPLATE.match(ln):
            continue
        lines.append(ln)
    text = "\n".join(lines).strip()
    text = re.sub(r"[ \t]+([.,;:!?)])", r"\1", text)  # artefacts from joining inline links
    text = re.sub(r"\([ \t]+", "(", text)
    if len(text) < 30:
        return None
    return Section(section.heading, text)


def document_hash(doc: FetchedDocument) -> str:
    payload = doc.title + "\n" + "\n".join(f"{s.heading or ''}\n{s.text}" for s in doc.sections)
    return hashlib.sha256(re.sub(r"\s+", " ", payload).strip().encode()).hexdigest()


@dataclass(slots=True)
class Chunk:
    index: int
    heading: str | None
    content: str
    token_count: int
    associated_tests: list[str]
    content_hash: str

    def embedding_text(self, title: str) -> str:
        head = f"{title} — {self.heading}" if self.heading else title
        return f"{head}\n{self.content}"


def detect_tests(text: str, catalog: Catalog) -> set[str]:
    """Analytes mentioned in a passage (whole-word alias match)."""
    found: set[str] = set()
    lowered = " " + normalise_test_name(text) + " "
    upper_tokens = set(re.findall(r"\b[A-Z][A-Z0-9]{1,5}\b", text))
    for code, analyte in catalog.analytes.items():
        for alias in analyte.aliases:
            key = normalise_test_name(alias)
            if len(key) >= 5 and f" {key} " in lowered:
                found.add(code)
                break
            if len(key) < 5 and key.upper() in upper_tokens and key not in ("k", "na", "cl", "tc", "tg"):
                found.add(code)
                break
    return found


def chunk_document(doc: FetchedDocument, catalog: Catalog, chunk_tokens: int, overlap_tokens: int) -> list[Chunk]:
    sections = [s for s in (clean_section(s) for s in doc.sections) if s is not None]
    # Merge very small sections into the following one to keep context.
    merged: list[Section] = []
    for s in sections:
        if merged and approx_tokens(merged[-1].text) < 80:
            prev = merged.pop()
            heading = " / ".join(h for h in (prev.heading, s.heading) if h)
            merged.append(Section(heading or None, prev.text + "\n" + s.text))
        else:
            merged.append(s)
    chunks: list[Chunk] = []
    for section in merged:
        paragraphs = [p for p in section.text.split("\n") if p.strip()]
        current: list[str] = []
        current_tokens = 0
        for para in paragraphs:
            ptoks = approx_tokens(para)
            if current and current_tokens + ptoks > chunk_tokens:
                chunks.append(_make_chunk(len(chunks), section.heading, current, doc, catalog))
                # Overlap: carry trailing paragraphs worth ~overlap_tokens.
                carry: list[str] = []
                carried = 0
                for prev in reversed(current):
                    if carried >= overlap_tokens:
                        break
                    carry.insert(0, prev)
                    carried += approx_tokens(prev)
                current, current_tokens = carry, carried
            if ptoks > chunk_tokens:  # very long paragraph: split by sentences
                for sent in re.split(r"(?<=[.!?])\s+", para):
                    st = approx_tokens(sent)
                    if current and current_tokens + st > chunk_tokens:
                        chunks.append(_make_chunk(len(chunks), section.heading, current, doc, catalog))
                        current, current_tokens = [], 0
                    current.append(sent)
                    current_tokens += st
                continue
            current.append(para)
            current_tokens += ptoks
        if current:
            chunks.append(_make_chunk(len(chunks), section.heading, current, doc, catalog))
    return chunks


def _make_chunk(index: int, heading: str | None, paras: list[str], doc: FetchedDocument, catalog: Catalog) -> Chunk:
    content = "\n".join(paras).strip()
    tests = sorted(set(doc.associated_tests) & set(catalog.analytes) | detect_tests(content, catalog))
    return Chunk(
        index=index,
        heading=heading,
        content=content,
        token_count=approx_tokens(content),
        associated_tests=tests,
        content_hash=hashlib.sha256(content.encode()).hexdigest(),
    )
