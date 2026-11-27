from __future__ import annotations

import io
import re
from datetime import UTC, datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_MD_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")


def _escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _format_line(text: str) -> str:
    escaped = _escape_xml(text)
    return _MD_BOLD_RE.sub(r"<b>\1</b>", escaped)


def build_checklist_pdf(
    *,
    case_id: str,
    intent: str,
    query: str,
    answer: str,
    citations: list[dict[str, object]],
    applicant_fields: dict[str, str] | None = None,
    helplines: dict[str, str] | None = None,
) -> bytes:
    """Builds an in-memory citizen action checklist PDF without touching disk."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"CivicBridge Checklist - {case_id}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CivicTitle",
        parent=styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=15,
        textColor=colors.HexColor("#0A0A0B"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "CivicMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        textColor=colors.HexColor("#52525B"),
        spaceAfter=10,
    )
    h2_style = ParagraphStyle(
        "CivicH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        textColor=colors.HexColor("#065F46"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "CivicBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#18181B"),
        spaceAfter=4,
    )

    story: list[object] = []
    timestamp = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    story.append(Paragraph("CivicBridge — Citizen Aid Action Checklist", title_style))
    story.append(
        Paragraph(
            f"Case Ref: {case_id} | Track: {_escape_xml(intent.upper())} | "
            f"Generated: {timestamp} | Ephemeral In-Memory Document (No Server Storage)",
            meta_style,
        )
    )

    fields = applicant_fields or {}
    profile_rows = [
        ["Field", "Value (Rehydrated Locally)"],
        ["Applicant / Patient", _escape_xml(fields.get("name") or "Not provided")],
        ["CNIC / ID", _escape_xml(fields.get("cnic") or "Not provided")],
        ["Contact Phone", _escape_xml(fields.get("phone") or "Not provided")],
        ["Query Summary", _escape_xml(query[:140])],
    ]
    table = Table(profile_rows, colWidths=[45 * mm, 127 * mm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#18181B")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#D4D4D8")),
                ("BACKGROUND", (0, 1), (0, -1), colors.HexColor("#F4F4F5")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 6))

    story.append(Paragraph("Verified Action Steps & Requirements", h2_style))
    for line in answer.splitlines():
        stripped = line.strip()
        if not stripped:
            story.append(Spacer(1, 3))
            continue
        story.append(Paragraph(_format_line(stripped), body_style))

    if citations:
        story.append(Paragraph("Grounded Civic Pack Citations", h2_style))
        for cit in citations:
            cid = _escape_xml(str(cit.get("citation_id", "")))
            title = _escape_xml(str(cit.get("title", "")))
            doc_title = _escape_xml(str(cit.get("doc_title", "")))
            story.append(Paragraph(f"<b>[{cid}]</b> {doc_title} — {title}", body_style))

    if helplines:
        story.append(Paragraph("Official Helplines", h2_style))
        for key, value in helplines.items():
            label = _escape_xml(key.replace("_", " ").title())
            story.append(Paragraph(f"• <b>{label}:</b> {_escape_xml(value)}", body_style))

    doc.build(story)
    return buf.getvalue()
