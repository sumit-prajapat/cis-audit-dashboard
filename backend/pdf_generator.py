"""
PDF report for a single scan.

Designed to be printed and attached to audit evidence: white pages, dark text, and
status shown in words as well as colour.
"""
from datetime import datetime, timezone
from io import BytesIO
from types import SimpleNamespace
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from reportlab.platypus.flowables import Flowable

INK = colors.HexColor("#14232B")
MUTED = colors.HexColor("#55666F")
RULE = colors.HexColor("#D5DDE1")
SHADE = colors.HexColor("#F1F4F6")
ACCENT = colors.HexColor("#0E5E7E")

STATUS = {
    "PASS": ("Pass", colors.HexColor("#1B7A4B")),
    "FAIL": ("Fail", colors.HexColor("#B3261E")),
    "WARN": ("Warning", colors.HexColor("#8A5A00")),
    "SKIP": ("Skipped", MUTED),
}
SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]

MARGIN = 20 * mm
WIDTH = A4[0] - 2 * MARGIN


def _pdf_text(value) -> str:
    """Escape markup and swap characters that the built-in Helvetica font cannot draw."""
    text = str(value or "").replace("→", ">").replace("≤", "<=").replace("≥", ">=")
    return escape(text.strip().encode("cp1252", "replace").decode("cp1252")).replace("\n", "<br/>")


def _style(size=9, color=INK, bold=False, **extra) -> ParagraphStyle:
    return ParagraphStyle(
        "s", fontName="Helvetica-Bold" if bold else "Helvetica", fontSize=size,
        leading=extra.pop("leading", size * 1.4), textColor=color, **extra,
    )


TITLE = _style(22, bold=True)
HEADING = _style(13, bold=True, spaceBefore=16, spaceAfter=6, keepWithNext=True)
BODY = _style(9.5)
SMALL = _style(8)
SMALL_BOLD = _style(8, bold=True)
SMALL_MUTED = _style(8, MUTED)
CHECK_TITLE = _style(10, bold=True)


def _severity_rank(result) -> int:
    severity = result.severity.lower()
    return SEVERITY_ORDER.index(severity) if severity in SEVERITY_ORDER else len(SEVERITY_ORDER)


class ResultBar(Flowable):
    """One horizontal bar split into passed, failed, warning and skipped checks."""

    def __init__(self, counts, height=9):
        super().__init__()
        self.parts = [(STATUS[status][1], count) for status, count in counts.items() if count]
        self.width, self.height = WIDTH, height

    def draw(self):
        total = sum(count for _, count in self.parts)
        gap = 1.5
        usable = self.width - gap * (len(self.parts) - 1)
        x = 0
        for color, count in self.parts:
            part = usable * count / total
            self.canv.setFillColor(color)
            self.canv.rect(x, 0, part, self.height, fill=1, stroke=0)
            x += part + gap


def _summary(scan, results) -> list:
    counts = {status: sum(1 for r in results if r.status == status) for status in STATUS}
    score = f"{round(scan.score)}%" if counts["PASS"] + counts["FAIL"] + counts["WARN"] else "Not scored"

    cells = [
        [Paragraph(score, _style(26, bold=True, leading=30)), Paragraph("Compliance score", SMALL_MUTED)]
    ] + [
        [
            Paragraph(str(count), _style(18, STATUS[status][1], bold=True, leading=30)),
            Paragraph(label, SMALL_MUTED),
        ]
        for (status, count), label in zip(counts.items(), ("Passed", "Failed", "Warnings", "Skipped"))
    ]
    figures = Table([cells], colWidths=[WIDTH * 0.32] + [WIDTH * 0.17] * 4)
    figures.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "BOTTOM"),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    story = [figures]
    if results:
        story.append(ResultBar(counts))
    story += [
        Spacer(1, 6),
        Paragraph(
            "The score is the share of passed checks. Skipped checks are left out because they "
            "could not be assessed on this device.", SMALL_MUTED,
        ),
    ]
    return story


def _device_table(scan, device) -> Table:
    system = " ".join(part for part in ((device.os_type or "").capitalize(), device.os_version) if part)
    rows = [
        ("Device", device.hostname),
        ("Operating system", system),
        ("IP address", device.ip_address),
        ("Scanned", f"{scan.scanned_at:%d %B %Y, %H:%M} UTC" if scan.scanned_at else None),
        ("Scan ID", scan.id),
    ]
    table = Table(
        [[Paragraph(label, SMALL_MUTED), Paragraph(_pdf_text(value) or "Not reported", BODY)] for label, value in rows],
        colWidths=[WIDTH * 0.22, WIDTH * 0.78],
    )
    table.setStyle(TableStyle([
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
        ("LINEABOVE", (0, 0), (-1, 0), 0.5, RULE),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]))
    return table


def _finding(result) -> KeepTogether:
    """A failed or warning check with what was found and how to fix it."""
    label, color = STATUS[result.status]
    parts = [
        Paragraph(result.title, CHECK_TITLE),
        Paragraph(f"{result.check_id}, {result.severity.lower()} severity", SMALL_MUTED),
    ]
    if result.actual_value:
        parts.append(Paragraph(f"<b>Found:</b> {result.actual_value}", BODY))
    if result.expected_value:
        parts.append(Paragraph(f"<b>Expected:</b> {result.expected_value}", BODY))
    if result.remediation:
        parts.append(Paragraph(f"<b>How to fix:</b> {result.remediation}", BODY))

    # One row per paragraph, so that a very long value can continue on the next page.
    status = Paragraph(label, _style(9, color, bold=True, alignment=TA_RIGHT))
    table = Table([[part, status if i == 0 else ""] for i, part in enumerate(parts)], colWidths=[WIDTH * 0.84, WIDTH * 0.16])
    table.setStyle(TableStyle([
        ("LINEABOVE", (0, 0), (-1, 0), 0.5, RULE),
        ("TOPPADDING", (0, 0), (-1, 0), 8),
        ("TOPPADDING", (0, 1), (-1, -1), 1),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
        ("LEFTPADDING", (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (1, 0), (1, -1), 0),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    return KeepTogether([table, Spacer(1, 8)])


def _all_checks_table(results) -> Table:
    rows = [[Paragraph(text, SMALL_BOLD) for text in ("Check", "Title", "Severity", "Result")]]
    for r in results:
        label, color = STATUS.get(r.status, (r.status, MUTED))
        rows.append([
            Paragraph(r.check_id, SMALL),
            Paragraph(r.title, SMALL),
            Paragraph(r.severity.capitalize(), SMALL),
            Paragraph(label, _style(8, color, bold=True)),
        ])
    table = Table(rows, colWidths=[WIDTH * 0.18, WIDTH * 0.56, WIDTH * 0.13, WIDTH * 0.13], repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SHADE),
        ("LINEBELOW", (0, 0), (-1, -1), 0.5, RULE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    return table


def generate_pdf_report(scan, device, results) -> bytes:
    """Build the report from a Scan, its Device and its list of ScanCheck rows."""
    # Paragraph() parses markup, so text such as "chmod o-w <file>" would break the report.
    results = [
        SimpleNamespace(
            status=r.status,
            **{
                field: _pdf_text(getattr(r, field))
                for field in ("check_id", "title", "actual_value", "expected_value", "remediation")
            },
            severity=_pdf_text(r.severity or "info"),
        )
        for r in results
    ]
    failed = sorted((r for r in results if r.status == "FAIL"), key=_severity_rank)
    warnings = sorted((r for r in results if r.status == "WARN"), key=_severity_rank)

    story = [
        Paragraph("Security configuration audit", TITLE),
        Spacer(1, 14),
        _device_table(scan, device),
        Spacer(1, 16),
        *_summary(scan, results),
        Paragraph("Failed checks", HEADING),
    ]
    story += [_finding(r) for r in failed] or [Paragraph("No checks failed in this scan.", BODY)]
    if warnings:
        story.append(Paragraph("Warnings", HEADING))
        story += [_finding(r) for r in warnings]
    if results:
        story += [Paragraph("All checks", HEADING), _all_checks_table(results)]

    generated = f"{datetime.now(timezone.utc):%d %B %Y, %H:%M} UTC"

    def draw_footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(MARGIN, 11 * mm, f"{device.hostname}. Generated {generated} by CIS Audit Dashboard.")
        canvas.drawRightString(A4[0] - MARGIN, 11 * mm, f"Page {doc.page}")
        canvas.setFillColor(ACCENT)
        canvas.rect(0, A4[1] - 4, A4[0], 4, fill=1, stroke=0)
        canvas.restoreState()

    buffer = BytesIO()
    # Page frames add 6 points of padding on each side.
    SimpleDocTemplate(
        buffer, pagesize=A4, leftMargin=MARGIN - 6, rightMargin=MARGIN - 6, topMargin=18 * mm, bottomMargin=20 * mm,
        title=f"Security configuration audit: {device.hostname}", author="CIS Audit Dashboard",
    ).build(story, onFirstPage=draw_footer, onLaterPages=draw_footer)
    return buffer.getvalue()
