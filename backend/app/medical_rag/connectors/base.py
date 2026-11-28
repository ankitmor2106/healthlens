"""Connector base types and a polite, robots-aware HTTP fetcher."""

from __future__ import annotations

import re
import threading
import time
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup, Tag

from app.core.config import get_settings
from app.core.logging import get_logger

log = get_logger(__name__)


@dataclass(slots=True)
class Section:
    heading: str | None
    text: str


@dataclass(slots=True)
class FetchedDocument:
    source_id: str
    external_id: str
    title: str
    url: str
    sections: list[Section]
    associated_tests: list[str] = field(default_factory=list)
    publication_date: date | None = None
    last_reviewed_date: date | None = None
    language: str = "en"
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    raw_metadata: dict[str, Any] = field(default_factory=dict)

    def to_snapshot(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "external_id": self.external_id,
            "title": self.title,
            "url": self.url,
            "sections": [{"heading": s.heading, "text": s.text} for s in self.sections],
            "associated_tests": self.associated_tests,
            "publication_date": self.publication_date.isoformat() if self.publication_date else None,
            "last_reviewed_date": self.last_reviewed_date.isoformat() if self.last_reviewed_date else None,
            "language": self.language,
            "retrieved_at": self.retrieved_at.isoformat(),
            "raw_metadata": self.raw_metadata,
        }

    @classmethod
    def from_snapshot(cls, d: dict[str, Any]) -> FetchedDocument:
        return cls(
            source_id=d["source_id"],
            external_id=d["external_id"],
            title=d["title"],
            url=d["url"],
            sections=[Section(s.get("heading"), s["text"]) for s in d["sections"]],
            associated_tests=list(d.get("associated_tests", [])),
            publication_date=date.fromisoformat(d["publication_date"]) if d.get("publication_date") else None,
            last_reviewed_date=date.fromisoformat(d["last_reviewed_date"]) if d.get("last_reviewed_date") else None,
            language=d.get("language", "en"),
            retrieved_at=datetime.fromisoformat(d["retrieved_at"]),
            raw_metadata=d.get("raw_metadata", {}),
        )


class PoliteFetcher:
    """HTTP client that honours robots.txt and a per-host request rate."""

    def __init__(self, requests_per_minute: int = 20) -> None:
        settings = get_settings()
        self.user_agent = settings.knowledge_fetch_user_agent
        self.client = httpx.Client(timeout=30.0, headers={"User-Agent": self.user_agent}, follow_redirects=True)
        self.min_interval = 60.0 / max(requests_per_minute, 1)
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser] = {}
        self._lock = threading.Lock()

    def _allowed(self, url: str) -> bool:
        parsed = urlparse(url)
        base = f"{parsed.scheme}://{parsed.netloc}"
        if base not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                resp = self.client.get(f"{base}/robots.txt")
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except httpx.HTTPError:
                rp.parse([])
            self._robots[base] = rp
        return self._robots[base].can_fetch(self.user_agent, url)

    def get(self, url: str, **kwargs: Any) -> httpx.Response:
        if not self._allowed(url):
            raise PermissionError(f"robots.txt disallows fetching {url}")
        host = urlparse(url).netloc
        with self._lock:
            wait = self.min_interval - (time.monotonic() - self._last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            self._last[host] = time.monotonic()
        for attempt in range(3):
            try:
                resp = self.client.get(url, **kwargs)
            except httpx.HTTPError:
                if attempt == 2:
                    raise
                time.sleep(2**attempt)
                continue
            if resp.status_code in (429, 502, 503, 504) and attempt < 2:
                time.sleep(2 ** (attempt + 1))
                continue
            resp.raise_for_status()
            return resp
        raise RuntimeError("unreachable")


_WS = re.compile(r"\s+")
_DATE_RE = re.compile(r"(?:Last updated|Updated|Reviewed|Page last reviewed)[:\s]+([A-Z][a-z]+ \d{1,2}, \d{4}|\d{1,2} [A-Z][a-z]+ \d{4})")


def clean_text(text: str) -> str:
    text = _WS.sub(" ", text).strip()
    return re.sub(r" ([.,;:!?)])", r"\1", text).replace("( ", "(")


def parse_human_date(html: str) -> date | None:
    m = _DATE_RE.search(html)
    if not m:
        return None
    for fmt in ("%B %d, %Y", "%d %B %Y"):
        try:
            return datetime.strptime(m.group(1), fmt).date()
        except ValueError:
            continue
    return None


def html_sections(container: Tag, exclude: set[str]) -> list[Section]:
    """Split an HTML container into heading-delimited sections of plain text."""
    sections: list[Section] = []
    heading: str | None = None
    buf: list[str] = []
    for el in container.find_all(["h2", "h3", "p", "li", "td"], recursive=True):
        if el.name in ("h2", "h3"):
            if buf:
                sections.append(Section(heading, "\n".join(buf)))
            heading = clean_text(el.get_text(" "))
            buf = []
            continue
        if heading and heading in exclude:
            continue
        if el.name == "p" and el.find_parent("li"):
            continue
        text = clean_text(el.get_text(" "))
        if len(text) < 3:
            continue
        buf.append(("• " + text) if el.name == "li" else text)
    if buf:
        sections.append(Section(heading, "\n".join(buf)))
    return [s for s in sections if not (s.heading and s.heading in exclude)]


def soup(html: str) -> BeautifulSoup:
    return BeautifulSoup(html, "html.parser")
