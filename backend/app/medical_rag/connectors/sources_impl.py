"""Concrete connectors for the approved sources."""

from __future__ import annotations

import html as html_lib
import re
from collections.abc import Iterator
from pathlib import Path

import pymupdf
import yaml
from defusedxml import ElementTree as ET

from app.clinical_engine.catalog import Catalog
from app.core.config import get_settings
from app.core.logging import get_logger
from app.medical_rag.connectors.base import (
    FetchedDocument,
    PoliteFetcher,
    Section,
    clean_text,
    html_sections,
    parse_human_date,
    soup,
)
from app.medical_rag.sources import SourceSpec

log = get_logger(__name__)

CONNECT_URL = "https://connect.medlineplus.gov/service"
WSEARCH_URL = "https://wsearch.nlm.nih.gov/ws/query"
LOINC_OID = "2.16.840.1.113883.6.1"


def _strip_tracking(url: str) -> str:
    return url.split("?")[0].rstrip("/") + ("/" if "/lab-tests/" in url else "")


def medlineplus_lab_tests(spec: SourceSpec, catalog: Catalog, fetcher: PoliteFetcher) -> Iterator[FetchedDocument]:
    """Discover MedlinePlus lab-test pages via MedlinePlus Connect (by LOINC), then fetch them."""
    prefixes = tuple(spec.config.get("allowed_url_prefixes", ["https://medlineplus.gov/lab-tests/"]))
    exclude = set(spec.config.get("exclude_sections", []))
    pages: dict[str, set[str]] = {}
    for analyte in catalog.analytes.values():
        if not analyte.loinc:
            continue
        resp = fetcher.get(
            CONNECT_URL,
            params={
                "mainSearchCriteria.v.cs": LOINC_OID,
                "mainSearchCriteria.v.c": analyte.loinc,
                "knowledgeResponseType": "application/json",
                "informationRecipient.languageCode.c": "en",
            },
        )
        for entry in resp.json().get("feed", {}).get("entry", []) or []:
            href = _strip_tracking(entry["link"][0]["href"])
            if href.startswith(prefixes):
                pages.setdefault(href, set()).add(analyte.code)
    log.info("medlineplus lab test pages discovered", fields={"count": len(pages)})
    for url, codes in sorted(pages.items()):
        resp = fetcher.get(url)
        page = soup(resp.text)
        article = page.find("article") or page
        title_el = page.find("h1")
        title = clean_text(title_el.get_text(" ")) if title_el else url
        content = article.find_all("div", class_="mp-content") or [article]
        sections: list[Section] = []
        for div in content:
            if "mp-refs" in (div.get("class") or []):
                continue
            sections.extend(html_sections(div, exclude))
        sections = [s for s in sections if s.text.strip()]
        if not sections:
            continue
        yield FetchedDocument(
            source_id=spec.id,
            external_id=url,
            title=title,
            url=url,
            sections=sections,
            associated_tests=sorted(codes),
            last_reviewed_date=parse_human_date(resp.text),
            raw_metadata={
                "discovered_via": "medlineplus_connect",
                "loinc_codes": sorted({catalog.analytes[c].loinc or "" for c in codes} - {""}),
            },
        )


def medlineplus_health_topics(spec: SourceSpec, catalog: Catalog, fetcher: PoliteFetcher) -> Iterator[FetchedDocument]:
    """Fetch NLM-authored health-topic summaries via the MedlinePlus Web Service."""
    for topic in spec.config.get("topics", []):
        term = topic["term"]
        resp = fetcher.get(WSEARCH_URL, params={"db": "healthTopics", "term": f'title:"{term}"', "retmax": 3})
        root = ET.fromstring(resp.content)
        best = None
        for doc in root.iter("document"):
            fields = {c.get("name"): (c.text or "") for c in doc.findall("content")}
            title = clean_text(re.sub(r"<[^>]+>", "", html_lib.unescape(fields.get("title", ""))))
            if title.lower() == term.lower():
                best = (doc.get("url"), title, fields)
                break
        if best is None:
            log.warning("health topic not found", fields={"term": term})
            continue
        url, title, fields = best
        summary_html = html_lib.unescape(fields.get("FullSummary", ""))
        summary_html = re.sub(r'<span class="qt\d">|</span>', "", summary_html)
        body = soup(f"<div>{summary_html}</div>")
        # Summaries use inline questions as headings ("What is anemia?" ...).
        sections: list[Section] = []
        heading: str | None = None
        buf: list[str] = []
        for node in body.div.children if body.div else []:
            text = clean_text(node.get_text(" ") if hasattr(node, "get_text") else str(node))
            if not text:
                continue
            if (getattr(node, "name", None) in (None,) and text.endswith("?")) or getattr(node, "name", None) in ("h3", "h4"):
                if buf:
                    sections.append(Section(heading, "\n".join(buf)))
                heading, buf = text, []
            elif getattr(node, "name", None) == "ul":
                buf.extend("• " + clean_text(li.get_text(" ")) for li in node.find_all("li"))
            else:
                buf.append(text)
        if buf:
            sections.append(Section(heading, "\n".join(buf)))
        if not sections:
            continue
        yield FetchedDocument(
            source_id=spec.id,
            external_id=url,
            title=title,
            url=url,
            sections=sections,
            associated_tests=list(topic.get("tests", [])),
            raw_metadata={"organization_name": fields.get("organizationName"), "query_term": term},
        )


def web_pages(spec: SourceSpec, catalog: Catalog, fetcher: PoliteFetcher) -> Iterator[FetchedDocument]:
    """Fetch an explicit, curated list of pages from an approved web source."""
    exclude = {"References", "Related", "Related links", "Fact sheets", "Multimedia", "Related health topics"}
    for item in spec.config.get("urls", []):
        url = item["url"]
        resp = fetcher.get(url)
        page = soup(resp.text)
        title_el = page.find("h1")
        title = clean_text(title_el.get_text(" ")) if title_el else url
        main = page.find("article") or page.find("main") or page.find("div", class_="sf-detail-body-wrapper") or page
        for tag in main.find_all(["nav", "footer", "script", "style", "aside", "form"]):
            tag.decompose()
        sections = [s for s in html_sections(main, exclude) if len(s.text) > 40]
        if not sections:
            continue
        yield FetchedDocument(
            source_id=spec.id,
            external_id=url,
            title=title,
            url=url,
            sections=sections,
            associated_tests=list(item.get("tests", [])),
            last_reviewed_date=parse_human_date(resp.text),
        )


def pdf_documents(spec: SourceSpec, catalog: Catalog, fetcher: PoliteFetcher) -> Iterator[FetchedDocument]:
    """Fetch a curated list of official PDFs and preserve their page boundaries for chunking."""
    max_bytes = int(spec.config.get("max_bytes", 25_000_000))
    for item in spec.config.get("urls", []):
        url = item["url"]
        prefixes = tuple(spec.config.get("allowed_url_prefixes", []))
        if prefixes and not url.startswith(prefixes):
            raise ValueError(f"PDF URL outside approved prefixes: {url}")
        resp = fetcher.get(url)
        if len(resp.content) > max_bytes:
            log.warning("official guideline PDF exceeds configured size limit", fields={"url": url, "bytes": len(resp.content)})
            continue
        try:
            doc = pymupdf.open(stream=resp.content, filetype="pdf")
            try:
                sections = [
                    Section(f"Page {index}", page.get_text("text", sort=True).strip())
                    for index, page in enumerate(doc, start=1)
                    if page.get_text("text", sort=True).strip()
                ]
            finally:
                doc.close()
        except Exception as exc:
            log.warning("official guideline PDF could not be extracted", fields={"url": url, "error": type(exc).__name__})
            continue
        if not sections:
            log.warning("official guideline PDF had no extractable text", fields={"url": url})
            continue
        yield FetchedDocument(
            source_id=spec.id,
            external_id=url,
            title=item["title"],
            url=url,
            sections=sections,
            raw_metadata={"document_type": "ICMR Standard Treatment Workflow", "reproduction_policy": "ICMR copyright policy"},
        )


def local_documents(spec: SourceSpec, catalog: Catalog, fetcher: PoliteFetcher | None = None) -> Iterator[FetchedDocument]:
    """Documents placed in the knowledge base with a ``.meta.yaml`` sidecar declaring provenance."""
    base = get_settings().knowledge_base_dir
    for directory in spec.config.get("directories", []):
        for path in sorted((base / directory).glob("*")):
            if path.suffix not in (".md", ".txt", ".pdf") or path.name.lower() == "readme.md":
                continue
            meta_path = path.with_name(path.name + ".meta.yaml")
            if not meta_path.exists():
                log.warning("skipping document without metadata sidecar", fields={"file": path.name})
                continue
            meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
            for required in ("title", "source_url", "license", "organization"):
                if not meta.get(required):
                    raise ValueError(f"{meta_path.name} is missing {required}")
            sections = _file_sections(path)
            yield FetchedDocument(
                source_id=spec.id,
                external_id=f"local:{directory}/{path.name}",
                title=meta["title"],
                url=meta["source_url"],
                sections=sections,
                associated_tests=list(meta.get("tests", [])),
                raw_metadata={k: v for k, v in meta.items() if k not in ("title", "source_url")},
            )


def _file_sections(path: Path) -> list[Section]:
    if path.suffix == ".pdf":
        doc = pymupdf.open(path)
        try:
            return [Section(f"Page {i}", clean_text(p.get_text())) for i, p in enumerate(doc, 1) if p.get_text().strip()]
        finally:
            doc.close()
    sections: list[Section] = []
    heading: str | None = None
    buf: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("#"):
            if buf:
                sections.append(Section(heading, "\n".join(buf).strip()))
            heading, buf = line.lstrip("#").strip(), []
        elif line.strip():
            buf.append(line.strip())
    if buf:
        sections.append(Section(heading, "\n".join(buf).strip()))
    return sections


CONNECTORS = {
    "medlineplus_lab_tests": medlineplus_lab_tests,
    "medlineplus_health_topics": medlineplus_health_topics,
    "who_fact_sheets": web_pages,
    "icmr_standard_treatment_workflows": pdf_documents,
    "indian_official_guidelines": local_documents,
    "local_reviewed_documents": local_documents,
}
