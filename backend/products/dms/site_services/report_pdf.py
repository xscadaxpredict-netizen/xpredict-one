"""
THE SERVICE REPORT AS A PDF (the owner, 2026-12-09) -- built IN MEMORY on
each download and never saved: `build_report_pdf()` returns the bytes and
the view sends them. Clicking again builds it again from the report as it
stands (a reopened and re-signed report prints its new version).

THE LAYOUT IS THE OWNER'S TEMPLATE (Zoho FSM's service report, given as a
PDF): one bordered sheet; the organisation and "Service Report <number>" at
the top; then sections, each a grey heading band and "Label : value" rows.
The owner's choices: NO PRICES (a report records work done; prices belong to
the work order and the invoice), and NO EMPTY SECTIONS the report does not
record (customer review, trips, working hours, footer). Ours added: Findings
and remarks, and the two Signatures.

Called only after the caller was allowed to see the report (the view's
checks); it checks nothing itself. Photos and signatures are read from the
PRIVATE store straight into the PDF -- no address is ever involved.

EVERY PIECE OF TEXT FROM A PERSON IS ESCAPED before it reaches a Paragraph,
which reads a small markup language: an unescaped "<b>" in a finding would
be markup, and an unescaped "<" would stop the PDF being built at all.
"""

from __future__ import annotations

import datetime
import io
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Table, TableStyle

from .models import ASSET_ADDRESS_PARTS, AppointmentReport, ReportState, SignedVia

#: Dates and times print in India's time, as every DMS date is worked out.
INDIA = ZoneInfo("Asia/Kolkata")

PAGE_W, PAGE_H = A4
MARGIN = 14 * mm
WIDTH = PAGE_W - 2 * MARGIN
LABEL_W = 48 * mm
COLON_W = 6 * mm

BORDER = colors.HexColor("#c3ccd6")
BAND = colors.HexColor("#e9eef3")
MUTED = colors.HexColor("#5b6675")

BODY = ParagraphStyle("body", fontName="Helvetica", fontSize=8.5, leading=11)
LABEL = ParagraphStyle("label", parent=BODY, textColor=MUTED)
HEADING = ParagraphStyle("heading", parent=BODY, fontName="Helvetica-Bold", fontSize=9.5)
ORG = ParagraphStyle("org", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=16)
TITLE = ParagraphStyle(
    "title", parent=BODY, fontName="Helvetica-Bold", fontSize=13, leading=16, alignment=TA_RIGHT
)
RIGHT = ParagraphStyle("right", parent=BODY, alignment=TA_RIGHT)
SMALL = ParagraphStyle("small", parent=BODY, fontSize=7.5, leading=9.5, textColor=MUTED)
EMPTY = ParagraphStyle("empty", parent=BODY, textColor=MUTED, alignment=1)


def _p(text, style=BODY) -> Paragraph:
    """A paragraph of a person's text: escaped, line breaks kept."""
    return Paragraph(escape(str(text or "")).replace("\n", "<br/>"), style)


def _when(moment: datetime.datetime | None) -> str:
    if moment is None:
        return ""
    return moment.astimezone(INDIA).strftime("%d %b %Y, %I:%M %p")


def _sides(style: list) -> list:
    """The sheet's left and right edges, so stacked tables read as one sheet."""
    return [
        *style,
        ("LINEBEFORE", (0, 0), (0, -1), 0.8, BORDER),
        ("LINEAFTER", (-1, 0), (-1, -1), 0.8, BORDER),
    ]


def _band(title: str) -> Table:
    table = Table([[Paragraph(escape(title), HEADING)]], colWidths=[WIDTH])
    # A heading never sits alone at the foot of a page: it moves with its section.
    table.keepWithNext = 1
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("BACKGROUND", (0, 0), (-1, -1), BAND),
                    ("LINEABOVE", (0, 0), (-1, 0), 0.8, BORDER),
                    ("LINEBELOW", (0, 0), (-1, 0), 0.8, BORDER),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
    )
    return table


def _rows(rows: list[tuple[str, object]]) -> Table:
    """`Label : value` rows, a thin line under each, as the template."""
    data = [
        [
            Paragraph(escape(label), LABEL),
            Paragraph(":", LABEL),
            value if isinstance(value, Paragraph) else _p(value),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[LABEL_W, COLON_W, WIDTH - LABEL_W - COLON_W])
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDER),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
    )
    return table


def _empty(text: str) -> Table:
    table = Table([[Paragraph(escape(text), EMPTY)]], colWidths=[WIDTH])
    table.setStyle(
        TableStyle(
            _sides([("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10)])
        )
    )
    return table


def _lines(report: AppointmentReport) -> Table:
    """Service & Part | Type | Quantity | Note -- no prices (the owner)."""
    widths = [WIDTH * 0.42, WIDTH * 0.12, WIDTH * 0.12, WIDTH * 0.34]
    data = [
        [
            Paragraph("Service &amp; Part", HEADING),
            Paragraph("Type", HEADING),
            Paragraph("Quantity", ParagraphStyle("qh", parent=HEADING, alignment=TA_RIGHT)),
            Paragraph("Note", HEADING),
        ]
    ]
    for line in report.items.all():
        data.append(
            [
                _p(line.item_name),
                _p("Part" if line.line_type == "PART" else "Service"),
                _p(line.quantity, RIGHT),
                _p(line.description),
            ]
        )
    table = Table(data, colWidths=widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), BAND),
                    ("LINEABOVE", (0, 0), (-1, 0), 0.8, BORDER),
                    ("LINEBELOW", (0, 0), (-1, -1), 0.4, BORDER),
                    ("LINEAFTER", (0, 0), (-2, -1), 0.4, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
    )
    if len(data) == 1:
        return Table(
            [[table], [_empty("No services or parts recorded")]],
            colWidths=[WIDTH],
            style=[
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ],
        )
    return table


def _picture(field_file, max_w: float, max_h: float) -> Image | None:
    """A photo or signature from the private store, fitted into a box; None if it cannot be read."""
    try:
        with field_file.open("rb") as handle:
            data = handle.read()
        reader = ImageReader(io.BytesIO(data))
        w, h = reader.getSize()
    except Exception:  # a file gone missing must not stop the whole report
        return None
    scale = min(max_w / w, max_h / h)
    return Image(io.BytesIO(data), width=w * scale, height=h * scale)


def _photos(report: AppointmentReport) -> Table:
    cell_w = WIDTH / 2
    cells = []
    for photo in report.photos.all():
        picture = _picture(photo.file, cell_w - 16, 70 * mm)
        cells.append([picture or _p("(picture unavailable)", SMALL), _p(photo.caption, SMALL)])
    rows = []
    for index in range(0, len(cells), 2):
        pair = cells[index : index + 2]
        row = [Table([[c[0]], [c[1]]], colWidths=[cell_w - 12]) for c in pair]
        while len(row) < 2:
            row.append("")
        rows.append(row)
    table = Table(rows, colWidths=[cell_w, cell_w])
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
    )
    return table


def _signatures(report: AppointmentReport, names: dict[str, str]) -> Table:
    def block(title: str, field_file, lines: list[str]) -> Table:
        picture = _picture(field_file, 60 * mm, 22 * mm) if field_file else None
        rows = [[Paragraph(escape(title), LABEL)], [picture or _p("Not signed", SMALL)]]
        rows += [[_p(text, SMALL)] for text in lines if text]
        return Table(rows, colWidths=[WIDTH / 2 - 12])

    tech_by = names.get(str(report.technician_signed_by_user_id or ""), "")
    via = {SignedVia.DEVICE: "on the device", SignedVia.LINK: "by sign link"}.get(
        report.customer_signed_via, ""
    )
    technician = block(
        "Technician",
        report.technician_signature,
        [tech_by, _when(report.technician_signed_at)],
    )
    customer = block(
        "Customer",
        report.customer_signature,
        [
            report.customer_name,
            " · ".join(p for p in (_when(report.customer_signed_at), via) if p),
        ],
    )
    table = Table([[technician, customer]], colWidths=[WIDTH / 2, WIDTH / 2])
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LINEAFTER", (0, 0), (0, 0), 0.4, BORDER),
                    ("TOPPADDING", (0, 0), (-1, -1), 6),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
    )
    return table


def _header(report: AppointmentReport, organisation_name: str) -> Table:
    status = (
        "Signed" if report.status == ReportState.SIGNED else "Draft -- not signed by the customer"
    )
    table = Table(
        [
            [
                Paragraph(escape(organisation_name), ORG),
                [
                    Paragraph("Service Report", TITLE),
                    Paragraph(escape(report.sr_no), RIGHT),
                    Paragraph(
                        escape(status), ParagraphStyle("st", parent=SMALL, alignment=TA_RIGHT)
                    ),
                ],
            ]
        ],
        colWidths=[WIDTH * 0.55, WIDTH * 0.45],
    )
    table.setStyle(
        TableStyle(
            _sides(
                [
                    ("LINEABOVE", (0, 0), (-1, 0), 0.8, BORDER),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 10),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
                    ("LEFTPADDING", (0, 0), (-1, -1), 8),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                ]
            )
        )
    )
    return table


def _closing() -> Table:
    """The sheet's bottom edge."""
    table = Table([[""]], colWidths=[WIDTH], rowHeights=[1])
    table.setStyle(TableStyle([("LINEABOVE", (0, 0), (-1, 0), 0.8, BORDER)]))
    return table


def build_report_pdf(
    report: AppointmentReport, *, organisation_name: str, names: dict[str, str]
) -> bytes:
    """
    The report as PDF bytes, in memory. `names` maps user ids (as text) to the
    people's names -- the technician and who signed as technician.
    """
    appointment = report.appointment
    work_order = appointment.work_order
    contact = work_order.contact
    request = work_order.request
    address = [getattr(work_order, part) for part in ASSET_ADDRESS_PARTS]
    assets = [link.asset for link in work_order.work_order_assets.all()]
    technician = names.get(str(appointment.technician_user_id or ""), "")
    visit = " · ".join(
        p
        for p in (
            appointment.sa_no,
            appointment.scheduled_date.strftime("%d %b %Y") if appointment.scheduled_date else "",
            " to ".join(
                t.strftime("%I:%M %p") for t in (appointment.start_time, appointment.end_time) if t
            ),
        )
        if p
    )
    problem = (
        "\n".join(p for p in (request.summary, request.description) if p)
        if request is not None
        else work_order.description
    )

    story = [
        _header(report, organisation_name),
        _band("Contact Details"),
        _rows(
            [
                ("Company", work_order.customer.name),
                ("Contact", contact.name if contact else ""),
                ("Phone", contact.phone if contact else ""),
                ("Service Address", "\n".join(p for p in address if p)),
            ]
        ),
        _band("Request Details"),
        _rows([("Problem Statement", problem)]),
        _band("Service Details"),
        _rows(
            [
                ("Service Summary", work_order.summary),
                ("Technician Involved", technician),
                ("Visit", visit),
            ]
        ),
        _band("Asset Details"),
        _rows(
            [
                ("Asset", ", ".join(a.name for a in assets)),
                ("Asset Number", ", ".join(a.serial_number for a in assets if a.serial_number)),
            ]
        ),
        _lines(report),
        _band("Work Order Details"),
        _rows([("Work Order", work_order.wo_no), ("Appointment", appointment.sa_no)]),
        _band("Findings and Remarks"),
        _rows([("Findings", report.findings), ("Remarks", report.remarks)]),
        _band("Attachments"),
        _photos(report) if report.photos.exists() else _empty("No photos"),
        _band("Signatures"),
        _signatures(report, names),
        _closing(),
    ]

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(PAGE_W - MARGIN, 8 * mm, f"{report.sr_no} · Page {doc.page}")
        canvas.restoreState()

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=MARGIN,
        bottomMargin=MARGIN,
        title=f"Service Report {report.sr_no}",
        author=organisation_name,
    )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()
