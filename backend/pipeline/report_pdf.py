import io
from datetime import datetime
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors as pdf_colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

_PLATFORM_LABEL = {"google_meet": "Google Meet", "zoom": "Zoom", "upload": "Upload"}
_STATUS_LABEL = {"joining": "Bergabung", "recording": "Merekam", "stopping": "Berhenti", "processing": "Diproses", "completed": "Selesai", "failed": "Gagal", "limited": "Belum diproses"}
_MONTHS = "Januari Februari Maret April Mei Juni Juli Agustus September Oktober November Desember".split()
_LOGO = str(Path(__file__).with_name("logo.png"))

_INK = pdf_colors.HexColor("#1B1F2B")
_INK_SOFT = pdf_colors.HexColor("#4A5064")
_BORDER = pdf_colors.HexColor("#ECE8DC")
_SURFACE_SUNKEN = pdf_colors.HexColor("#F1EEE4")
_GOLD_DEEP = pdf_colors.HexColor("#8A6416")
_GOLD = pdf_colors.HexColor("#E3B54A")


def _format_idr(n: int) -> str:
    return f"Rp {n:,.0f}".replace(",", ".")


def _format_mb(bytes_: int | None) -> str:
    if bytes_ is None:
        return "-"
    return f"{bytes_ / (1024 ** 2):.1f} MB"


def _table_style(header: bool = True) -> TableStyle:
    style = [
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.5, _BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), _INK),
            ("TEXTCOLOR", (0, 0), (-1, 0), pdf_colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [pdf_colors.white, _SURFACE_SUNKEN]),
        ]
    return TableStyle(style)


def _tanggal(d: datetime) -> str:
    return f"{d.day} {_MONTHS[d.month - 1]} {d.year}"


def _durasi(minutes) -> str:
    return f"{minutes:.0f} menit" if minutes else "-"


def _styles() -> dict:
    body = ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=15, textColor=_INK, spaceAfter=4)
    return {
        "body": body,
        "cell": ParagraphStyle("cell", parent=body, fontSize=9, leading=12, spaceAfter=0),
        "bullet": ParagraphStyle("bullet", parent=body, leftIndent=18, bulletIndent=4, spaceAfter=3),
        "brand": ParagraphStyle("brand", parent=body, fontName="Helvetica-Bold", fontSize=22, leading=26),
        "stamp": ParagraphStyle("stamp", parent=body, fontSize=8.5, leading=12, textColor=_INK_SOFT, alignment=TA_RIGHT),
        "title": ParagraphStyle("title", parent=body, fontName="Helvetica-Bold", fontSize=17, leading=22, spaceAfter=8),
        "section": ParagraphStyle(
            "section", parent=body, fontName="Helvetica-Bold", fontSize=11.5, textColor=_GOLD_DEEP, spaceBefore=18, spaceAfter=12,
            backColor=_SURFACE_SUNKEN, borderPadding=(5, 8, 5), leftIndent=2, rightIndent=2, keepWithNext=1,
        ),
    }


def _header(s: dict, kind: str, generated_by: str, width=17 * cm) -> list:
    now = datetime.now()
    stamp = f'<font size="12" color="#1B1F2B"><b>{kind}</b></font><br/>Dibuat {_tanggal(now)}, {now:%H:%M} WITA<br/>oleh {escape(generated_by)}'
    return [
        Table(
            [[Image(_LOGO, 1.3 * cm, 1.3 * cm), Paragraph("Notulis", s["brand"]), Paragraph(stamp, s["stamp"])]],
            colWidths=[1.6 * cm, 5 * cm, width - 6.6 * cm],
            style=TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 0),
                ("RIGHTPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
                ("LINEBELOW", (0, 0), (-1, 0), 2, _GOLD),
            ]),
        ),
        Spacer(1, 12),
    ]


def _footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(_INK_SOFT)
    canvas.drawString(doc.leftMargin, 1.1 * cm, "Dokumen ini dibuat otomatis oleh sistem Notulis.")
    canvas.drawRightString(doc.pagesize[0] - doc.rightMargin, 1.1 * cm, f"Halaman {doc.page}")
    canvas.restoreState()


def _build(title: str, elements: list, margin=2 * cm) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(
        buf, pagesize=A4, topMargin=1.5 * cm, bottomMargin=2 * cm, leftMargin=margin, rightMargin=margin, title=title
    ).build(elements, onFirstPage=_footer, onLaterPages=_footer)
    return buf.getvalue()


def _volume_table(m: dict) -> Table:
    rows = [["Periode", "Jumlah Rapat"], ["Hari Ini", m["today"]], ["Minggu Ini", m["this_week"]], ["Bulan Ini", m["this_month"]], ["Total", m["total"]]]
    return Table([[a, str(b)] for a, b in rows], colWidths=[9 * cm, 8 * cm], style=_table_style())


def _detail_table(meetings: list[dict]) -> Table:
    cell = ParagraphStyle("cell", fontSize=8.5, textColor=_INK)
    rows = [["Judul", "Platform", "Tanggal", "Durasi", "Status"]]
    for m in meetings:
        status = _STATUS_LABEL.get(m["status"], m["status"])
        rows.append([Paragraph(escape(m["title"]), cell), _PLATFORM_LABEL.get(m["platform"], m["platform"]), f"{datetime.fromisoformat(m['created_at']):%d/%m/%Y}", _durasi(m.get("duration_minutes")), status])
    return Table(rows, colWidths=[6 * cm, 2.8 * cm, 2.8 * cm, 2.4 * cm, 3 * cm], repeatRows=1, style=_table_style())


def generate_report(stats: dict, meetings: list[dict], generated_by: str) -> bytes:
    s = _styles()
    m = stats["meetings"]
    success_rate = round(m["completed"] / max(1, m["total"]) * 100)
    cost = stats["openai_cost"]

    summary = Table(
        [
            ["Total Rapat Sepanjang Waktu", str(m["total"])],
            ["Rapat Bulan Ini", str(m["this_month"])],
            ["Tingkat Keberhasilan Rapat", f"{success_rate}% ({m['failed']} gagal)"],
            ["Total Pengguna Terdaftar", str(stats["users_total"])],
            ["Pendapatan Berjalan (MRR)", _format_idr(stats["mrr_idr"])],
            ["Biaya OpenAI API", f"${cost['total_usd']:.4f} ({cost['call_count']} panggilan)"],
            ["Penyimpanan R2 Terpakai", _format_mb(stats["storage_bytes"])],
        ],
        colWidths=[9 * cm, 8 * cm],
        style=_table_style(header=False),
    )
    return _build("Laporan Sistem Notulis", [
        *_header(s, "LAPORAN SISTEM", generated_by),
        Paragraph("Ringkasan Eksekutif", s["section"]),
        summary,
        Paragraph("Volume Rapat", s["section"]),
        _volume_table(m),
        Paragraph("Detail Rapat", s["section"]),
        _detail_table(meetings),
    ])


def generate_user_report(stats: dict, meetings: list[dict], generated_by: str) -> bytes:
    s = _styles()
    m = stats["meetings"]
    success_rate = round(m["completed"] / max(1, m["total"]) * 100)

    summary = Table(
        [
            ["Total Rapat", str(m["total"])],
            ["Total Durasi", f"{stats['total_duration_minutes'] / 60:.1f} jam"],
            ["Tingkat Keberhasilan", f"{success_rate}% ({m['failed']} gagal)"],
            *[[_PLATFORM_LABEL.get(p, p), str(n)] for p, n in stats["platform_counts"].items()],
        ],
        colWidths=[9 * cm, 8 * cm],
        style=_table_style(header=False),
    )
    return _build("Laporan Rapat Notulis", [
        *_header(s, "LAPORAN RAPAT", generated_by),
        Paragraph("Ringkasan", s["section"]),
        summary,
        Paragraph("Volume Rapat", s["section"]),
        _volume_table(m),
        Paragraph("Detail Rapat", s["section"]),
        _detail_table(meetings),
    ])


def _meeting_cell(meeting: dict) -> list:
    title = ParagraphStyle("cellTitle", fontSize=12, textColor=_INK, fontName="Helvetica-Bold", spaceAfter=2)
    meta = ParagraphStyle("cellMeta", fontSize=8, textColor=_INK_SOFT, spaceAfter=10)
    heading = ParagraphStyle("cellHeading", fontSize=9, textColor=_GOLD_DEEP, fontName="Helvetica-Bold", spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("cellBody", fontSize=8.5, textColor=_INK, leading=12)

    summary = meeting.get("summary") or {}
    platform = _PLATFORM_LABEL.get(meeting["platform"], meeting["platform"])
    date = _tanggal(datetime.fromisoformat(meeting["created_at"]))

    flow = [
        Paragraph(escape(meeting["title"]), title),
        Paragraph(f"{platform} &middot; {date} &middot; {_durasi(meeting.get('duration_minutes'))}", meta),
    ]
    if not summary:
        return flow + [Paragraph("Rapat ini belum punya ringkasan.", body)]

    topics = summary.get("topics_discussed") or []
    flow.append(Paragraph(f"TOPIK DIBAHAS ({len(topics)})", heading))
    flow.append(Paragraph(escape(", ".join(topics)) or "&ndash;", body))

    text = (summary.get("short_summary") or summary.get("executive_summary") or "").strip()
    if len(text) > 500:
        text = text[:500].rsplit(" ", 1)[0] + "..."
    flow.append(Paragraph("RINGKASAN", heading))
    flow.append(Paragraph(escape(text) or "&ndash;", body))

    decisions = summary.get("key_decisions") or []
    flow.append(Paragraph(f"KEPUTUSAN UTAMA ({len(decisions)})", heading))
    flow += [Paragraph(f"&#8226; {escape(d)}", body) for d in decisions]

    items = summary.get("action_items") or []
    done = sum(1 for a in items if a.get("done"))
    flow.append(Paragraph(f"ACTION ITEM ({done}/{len(items)} selesai)", heading))
    for a in items:
        mark = "[x]" if a.get("done") else "[ ]"
        who = " ".join(f"({escape(x)})" for x in (a.get("assignee"), a.get("due")) if x)
        flow.append(Paragraph(f"{mark} {escape(a.get('task') or '')} {who}", body))
    return flow


def _lines(text: str, style) -> list:
    return [Paragraph(escape(line), style) for line in text.split("\n") if line.strip()]


def _points(items: list, style, empty: str, numbered: bool = False) -> list:
    if not items:
        return [Paragraph(empty, style)]
    return [Paragraph(escape(x), style, bulletText=f"{i}." if numbered else "\u2022") for i, x in enumerate(items, 1)]


def _action_table(items: list, cell) -> Table:
    rows = [["No", "Tugas", "Penanggung Jawab", "Tenggat", "Status"]]
    for i, a in enumerate(items, 1):
        values = [a.get("task"), a.get("assignee"), a.get("due")]
        rows.append([str(i), *[Paragraph(escape(v or "-"), cell) for v in values], "Selesai" if a.get("done") else "Belum"])
    return Table(rows, colWidths=[1 * cm, 7.8 * cm, 3.7 * cm, 2.5 * cm, 2 * cm], repeatRows=1, style=_table_style())


def generate_meeting_report(meeting: dict, generated_by: str) -> bytes:
    s = _styles()
    body, section = s["body"], s["section"]
    created = datetime.fromisoformat(meeting["created_at"])
    info = Table(
        [
            ["Platform", "Tanggal", "Waktu", "Durasi"],
            [_PLATFORM_LABEL.get(meeting["platform"], meeting["platform"]), _tanggal(created), f"{created:%H:%M} WITA", _durasi(meeting.get("duration_minutes"))],
        ],
        colWidths=[4.25 * cm] * 4,
        style=TableStyle([
            ("FONTSIZE", (0, 0), (-1, 0), 8),
            ("TEXTCOLOR", (0, 0), (-1, 0), _INK_SOFT),
            ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
            ("TEXTCOLOR", (0, 1), (-1, 1), _INK),
            ("BOX", (0, 0), (-1, -1), 0.8, _BORDER),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, 0), 7),
            ("BOTTOMPADDING", (0, 1), (-1, 1), 8),
        ]),
    )
    flow = [*_header(s, "NOTULEN RAPAT", generated_by), Paragraph(escape(meeting["title"]), s["title"]), info]

    summary = meeting.get("summary") or {}
    if not summary:
        return _build("Notulen Rapat Notulis", flow + [Spacer(1, 12), Paragraph("Rapat ini belum punya ringkasan.", body)])

    long = (summary.get("executive_summary") or "").strip()
    short = (summary.get("short_summary") or long).strip()
    flow += [Paragraph("Ringkasan", section), *_lines(short or "-", body)]
    if long and long != short:
        flow += [Paragraph("Pokok Pembahasan", section), *_lines(long, body)]
    items = summary.get("action_items") or []
    done = sum(1 for a in items if a.get("done"))
    flow += [
        Paragraph("Topik Dibahas", section),
        *_points(summary.get("topics_discussed") or [], s["bullet"], "Tidak ada topik yang tercatat."),
        Paragraph("Keputusan Utama", section),
        *_points(summary.get("key_decisions") or [], s["bullet"], "Tidak ada keputusan yang tercatat.", numbered=True),
        Paragraph(f"Action Item ({done} dari {len(items)} selesai)" if items else "Action Item", section),
        _action_table(items, s["cell"]) if items else Paragraph("Tidak ada action item.", body),
    ]
    return _build("Notulen Rapat Notulis", flow)


def _analysis_flow(analysis: dict | None) -> list:
    if not analysis:
        return []
    heading = ParagraphStyle("anHeading", fontSize=9, textColor=_GOLD_DEEP, fontName="Helvetica-Bold", spaceBefore=8, spaceAfter=4)
    body = ParagraphStyle("anBody", fontSize=9, textColor=_INK, leading=13)
    title = ParagraphStyle("anTitle", fontSize=12, textColor=_INK, fontName="Helvetica-Bold", spaceAfter=2)

    flow = [Paragraph("PERBANDINGAN AI", title)]
    flow += [Paragraph(escape(analysis[k]), body) for k in ("about_a", "about_b") if analysis.get(k)]
    for name, key in (("KESAMAAN", "similarities"), ("PERBEDAAN", "differences"), ("PERKEMBANGAN", "progress")):
        if analysis.get(key):
            flow.append(Paragraph(name, heading))
            flow += [Paragraph(f"&#8226; {escape(x)}", body) for x in analysis[key]]
    if analysis.get("conclusion"):
        flow.append(Paragraph("KESIMPULAN", heading))
        flow.append(Paragraph(escape(analysis["conclusion"]), body))
    return flow + [Spacer(1, 16)]


def generate_comparison_report(meeting_a: dict, meeting_b: dict, generated_by: str, analysis: dict | None = None) -> bytes:
    s = _styles()
    box = ("BOX", (0, 0), (0, 0), 1, _BORDER), ("BOX", (1, 0), (1, 0), 1, _BORDER)
    pad = [(side, (0, 0), (-1, -1), 10) for side in ("LEFTPADDING", "RIGHTPADDING", "TOPPADDING", "BOTTOMPADDING")]
    side_by_side = Table(
        [[_meeting_cell(meeting_a), _meeting_cell(meeting_b)]],
        colWidths=[8.7 * cm, 8.7 * cm],
        style=TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), *box, *pad]),
        splitInRow=1,
    )
    return _build("Perbandingan Rapat Notulis", [
        *_header(s, "PERBANDINGAN RAPAT", generated_by, width=18 * cm),
        side_by_side,
        Spacer(1, 16),
        *_analysis_flow(analysis),
    ], margin=1.5 * cm)
