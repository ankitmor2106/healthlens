"""Downloadable analysis summary (PDF, English) rendered with PyMuPDF Story."""

from __future__ import annotations

import html
import io
from datetime import UTC, datetime
from typing import Any

import pymupdf

URGENCY_COLORS = {
    "lower_apparent_urgency": "#16A34A",
    "non_emergency_review": "#D97706",
    "urgent_review": "#EA580C",
    "potential_emergency": "#DC2626",
    "unable_to_assess": "#475569",
}

CSS = """
body { font-family: sans-serif; font-size: 10pt; color: #0F172A; }
h1 { font-size: 16pt; color: #0F766E; margin-bottom: 2pt; }
h2 { font-size: 12pt; color: #0F766E; margin-top: 10pt; border-bottom: 1px solid #E2E8F0; }
.small { font-size: 8pt; color: #64748B; }
.banner { padding: 6pt; color: #FFFFFF; font-weight: bold; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 1px solid #E2E8F0; padding: 3pt; font-size: 8.5pt; text-align: left; }
th { background-color: #F0FDFA; }
"""


def _e(x: Any) -> str:
    return html.escape("" if x is None else str(x))


def render_summary_pdf(analysis: dict[str, Any], safety: dict[str, Any], report_name: str) -> bytes:
    view = analysis
    urgency = safety.get("urgency", "unable_to_assess")
    parts = [
        "<h1>HealthLens AI — Report explanation</h1>",
        f"<p class='small'>Research prototype · not a medical device · generated {datetime.now(UTC).strftime('%d %b %Y %H:%M UTC')}</p>",
        f"<p><b>Report:</b> {_e(report_name)} &nbsp; <b>Type:</b> {_e((view.get('report') or {}).get('report_type'))} "
        f"&nbsp; <b>Report date:</b> {_e((view.get('report') or {}).get('report_date') or 'not found')}</p>",
        f"<p class='banner' style='background-color:{URGENCY_COLORS.get(urgency, '#475569')}'>{_e(safety.get('headline'))}</p>",
        f"<p><b>Recommended next step:</b> {_e(safety.get('recommended_action'))}</p>",
    ]
    if safety.get("emergency_instructions"):
        parts.append("<ul>" + "".join(f"<li>{_e(s)}</li>" for s in safety["emergency_instructions"]) + "</ul>")
    if safety.get("reasons"):
        parts.append("<h2>Why</h2><ul>" + "".join(f"<li>{_e(r.get('message'))}</li>" for r in safety["reasons"]) + "</ul>")
    summary = view.get("summary") or {}
    parts.append(f"<h2>Summary</h2><p>{_e(summary.get('overall'))}</p><p>{_e(summary.get('plain_language'))}</p>")
    rows = view.get("results") or []
    if rows:
        parts.append(
            "<h2>Results</h2><table><tr><th>Test</th><th>Result</th><th>Unit</th><th>Reference interval</th><th>Comparison</th><th>Verification</th></tr>"
        )
        for r in rows:
            parts.append(
                f"<tr><td>{_e(r.get('name'))}{' (calculated)' if r.get('is_calculated') else ''}</td><td>{_e(r.get('value'))}</td>"
                f"<td>{_e(r.get('unit'))}</td><td>{_e(r.get('reference_interval'))}</td><td>{_e(r.get('comparison_label'))}</td>"
                f"<td>{_e(r.get('verification_status'))}</td></tr>"
            )
        parts.append("</table>")
    findings = view.get("important_findings") or []
    if findings:
        parts.append(
            "<h2>Important findings</h2><ul>"
            + "".join(f"<li><b>{_e(f.get('title'))}</b> {_e(f.get('explanation') or '')}</li>" for f in findings)
            + "</ul>"
        )
    if view.get("questions_for_clinician"):
        parts.append(
            "<h2>Questions to ask your doctor</h2><ul>" + "".join(f"<li>{_e(q)}</li>" for q in view["questions_for_clinician"]) + "</ul>"
        )
    if view.get("citations"):
        parts.append(
            "<h2>Sources</h2><ol>"
            + "".join(
                f"<li>[{_e(c['key'])}] {_e(c['title'])} — {_e(c['organization'])}. {_e(c['url'])} (<i>{_e(c['review_status'])}</i>)</li>"
                for c in view["citations"]
            )
            + "</ol>"
        )
    if view.get("limitations"):
        parts.append("<h2>Limitations</h2><ul>" + "".join(f"<li>{_e(x)}</li>" for x in view["limitations"]) + "</ul>")
    parts.append(
        "<p class='small'>This summary explains laboratory results for education only. It is not a diagnosis and does not replace "
        "advice from a qualified healthcare professional. In an emergency in India call 112.</p>"
    )
    story = pymupdf.Story(html="".join(parts), user_css=CSS)
    buf = io.BytesIO()
    writer = pymupdf.DocumentWriter(buf)
    mediabox = pymupdf.paper_rect("a4")
    where = mediabox + (40, 40, -40, -40)
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return buf.getvalue()
