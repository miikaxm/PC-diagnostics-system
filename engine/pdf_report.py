
import json
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import (
    getSampleStyleSheet,
    ParagraphStyle
)
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle
)


def format_value(value, max_length=600):
    if value is None:
        text = "-"

    elif isinstance(value, (dict, list, tuple)):
        try:
            text = json.dumps(
                value,
                ensure_ascii=False
            )
        except (TypeError, ValueError):
            text = str(value)

    else:
        text = str(value)

    if len(text) > max_length:
        text = text[:max_length] + "..."

    return escape(text).replace("\n", "<br/>")


def format_timestamp(value):
    if not value:
        return "Ei tiedossa"

    try:
        timestamp = datetime.fromisoformat(value)
        return timestamp.astimezone().strftime(
            "%d.%m.%Y %H:%M:%S"
        )
    except (TypeError, ValueError):
        return str(value)


def get_status_color(status):
    colors_by_status = {
        "PASS": "#16803C",
        "FAIL": "#C62828",
        "WARNING": "#D97706",
        "UNKNOWN": "#64748B"
    }

    return colors_by_status.get(
        str(status).upper(),
        "#64748B"
    )


def status_paragraph(status, style):
    status = str(status or "UNKNOWN").upper()
    color = get_status_color(status)

    return Paragraph(
        f'<font color="{color}"><b>{escape(status)}</b></font>',
        style
    )


def add_info_table(story, rows, styles):
    if not rows:
        return

    table_data = [[
        Paragraph("<b>Tieto</b>", styles["table_cell"]),
        Paragraph("<b>Arvo</b>", styles["table_cell"])
    ]]

    for label, value in rows:
        table_data.append([
            Paragraph(format_value(label), styles["table_cell"]),
            Paragraph(format_value(value), styles["table_cell"])
        ])

    table = Table(
        table_data,
        colWidths=[43 * mm, 131 * mm],
        repeatRows=1
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("BACKGROUND", (0, 1), (-1, -1), colors.HexColor("#F8FAFC")),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5)
    ]))

    story.append(table)
    story.append(Spacer(1, 5 * mm))


def component_list(items, preferred_keys=("model", "name")):
    if not items:
        return "Ei tietoja"

    if not isinstance(items, list):
        return format_value(items)

    values = []

    for item in items:
        if isinstance(item, dict):
            parts = [
                str(item[key])
                for key in preferred_keys
                if item.get(key)
            ]

            values.append(", ".join(parts) or str(item))

        else:
            values.append(str(item))

    return "; ".join(values) if values else "Ei tietoja"


def build_hardware_rows(test_run):
    hardware = test_run.get("hardware") or {}

    basic = hardware.get("basic") or {}
    cpu = hardware.get("cpu") or {}
    memory = hardware.get("memory") or {}
    computer = hardware.get("computer") or {}
    motherboard = hardware.get("motherboard") or {}
    bios = hardware.get("bios") or {}
    battery = hardware.get("battery") or {}

    physical_cores = cpu.get("physical_cores")
    logical_threads = cpu.get("logical_threads")

    if physical_cores is not None or logical_threads is not None:
        cpu_cores = (
            f"Fyysiset ytimet: {physical_cores or '-'}, "
            f"loogiset säikeet: {logical_threads or '-'}"
        )
    else:
        cpu_cores = "Ei tietoja"

    total_memory = memory.get("total_gb")

    if isinstance(total_memory, (int, float)):
        memory_text = f"{total_memory:.2f} GB"
    else:
        memory_text = "Ei tietoja"

    if battery.get("detected") is True:
        battery_text = (
            f"Varaus: {battery.get('percent', 'Ei tietoa')} %, "
            f"tila: {battery.get('plugged', 'Ei tietoa')}"
        )
    else:
        battery_text = "Ei havaittua akkua tai tietoa ei saatavilla"

    return [
        ("Tietokone", basic.get("hostname") or test_run.get("hostname")),
        ("Valmistaja", computer.get("manufacturer")),
        ("Käyttöjärjestelmä", basic.get("running_os")),
        ("Käyttöjärjestelmän versio", basic.get("os_version")),
        ("Arkkitehtuuri", basic.get("architecture")),
        ("Prosessori", cpu.get("model")),
        ("Prosessorin valmistaja", cpu.get("manufacturer")),
        ("Prosessoriytimet", cpu_cores),
        ("RAM-muisti", memory_text),
        ("Emolevy", motherboard),
        ("BIOS", bios),
        (
            "Näytönohjaimet",
            component_list(
                hardware.get("graphics_cards", []),
                ("model", "name")
            )
        ),
        (
            "Tallennuslaitteet",
            component_list(
                hardware.get("storage_devices", []),
                ("name", "model")
            )
        ),
        (
            "Verkkoliitännät",
            component_list(
                hardware.get("network_interfaces", [])
            )
        ),
        ("Akku", battery_text)
    ]


def add_test_results(story, test_run, styles):
    results = test_run.get("results", [])

    story.append(
        Paragraph("Testitulokset", styles["section"])
    )

    if not results:
        story.append(
            Paragraph("Testituloksia ei löytynyt.", styles["body"])
        )
        return

    summary_rows = [[
        Paragraph("<b>Testi</b>", styles["table_cell"]),
        Paragraph("<b>Tila</b>", styles["table_cell"])
    ]]

    for result in results:
        summary_rows.append([
            Paragraph(
                format_value(result.get("test_name", "Tuntematon testi")),
                styles["table_cell"]
            ),
            status_paragraph(
                result.get("status", "UNKNOWN"),
                styles["table_cell"]
            )
        ])

    summary_table = Table(
        summary_rows,
        colWidths=[140 * mm, 34 * mm],
        repeatRows=1
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5)
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 6 * mm))

    story.append(
        Paragraph("Testien tarkemmat tiedot", styles["section"])
    )

    for index, result in enumerate(results, start=1):
        name = result.get("test_name", "Tuntematon testi")
        status = result.get("status", "UNKNOWN")
        message = result.get("message", "")

        story.append(
            Paragraph(
                f"{index}. {format_value(name)}",
                styles["subsection"]
            )
        )

        story.append(
            Paragraph(
                f"Tila: {format_value(status)}",
                styles["body"]
            )
        )

        if message:
            story.append(
                Paragraph(
                    format_value(message),
                    styles["body"]
                )
            )

        details = result.get("details") or {}

        if isinstance(details, dict):
            detail_rows = [
                (key, value)
                for key, value in details.items()
                if value is not None
                and key.lower() not in ("stdout", "stderr", "raw_output")
            ]

            if detail_rows:
                add_info_table(story, detail_rows, styles)

        elif details:
            story.append(
                Paragraph(
                    format_value(details),
                    styles["body"]
                )
            )

        story.append(Spacer(1, 3 * mm))


def add_diagnosis(story, diagnosis, styles):
    story.append(
        Paragraph("Diagnoosi", styles["section"])
    )

    if not isinstance(diagnosis, dict):
        story.append(
            Paragraph(
                "Diagnoositietoja ei ole saatavilla.",
                styles["body"]
            )
        )
        return

    status = diagnosis.get("status", "UNKNOWN")
    summary = diagnosis.get("summary", "Yhteenvetoa ei saatavilla.")

    story.append(
        Paragraph(
            f"Diagnoosin tila: {format_value(status)}",
            styles["body"]
        )
    )

    story.append(
        Paragraph(
            format_value(summary),
            styles["body"]
        )
    )

    findings = diagnosis.get("findings", [])

    if not findings:
        story.append(
            Paragraph(
                "Diagnoosissa ei havaittu kirjattuja löydöksiä.",
                styles["body"]
            )
        )
        return

    story.append(
        Paragraph("Havaitut löydökset", styles["subsection"])
    )

    for index, finding in enumerate(findings, start=1):
        if not isinstance(finding, dict):
            story.append(
                Paragraph(
                    f"{index}. {format_value(finding)}",
                    styles["body"]
                )
            )
            continue

        title = (
            finding.get("component")
            or finding.get("test_name")
            or finding.get("title")
            or finding.get("name")
            or f"Löydös {index}"
        )

        story.append(
            Paragraph(
                f"{index}. {format_value(title)}",
                styles["subsection"]
            )
        )

        finding_rows = [
            (key.replace("_", " ").capitalize(), value)
            for key, value in finding.items()
            if value is not None
        ]

        add_info_table(story, finding_rows, styles)


def draw_footer(canvas, document):
    canvas.saveState()

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#64748B"))

    canvas.drawString(
        18 * mm,
        12 * mm,
        "PC Diagnostics - testiraportti"
    )

    canvas.drawRightString(
        A4[0] - 18 * mm,
        12 * mm,
        f"Sivu {document.page}"
    )

    canvas.restoreState()


def create_pdf_report(test_run, diagnosis=None):
    output = BytesIO()

    styles = getSampleStyleSheet()

    styles.add(ParagraphStyle(
      name="ReportTitle",
      parent=styles["Title"],
      fontName="Helvetica-Bold",
      fontSize=20,
      leading=25,
      alignment=TA_CENTER,
      textColor=colors.HexColor("#1E293B"),
      spaceAfter=8 * mm
    ))

    styles.add(ParagraphStyle(
      name="section",
      parent=styles["Heading2"],
      fontName="Helvetica-Bold",
      fontSize=14,
      leading=18,
      textColor=colors.HexColor("#1E3A5F"),
      spaceBefore=5 * mm,
      spaceAfter=3 * mm
    ))

    styles.add(ParagraphStyle(
      name="subsection",
      parent=styles["Heading3"],
      fontName="Helvetica-Bold",
      fontSize=10,
      leading=14,
      textColor=colors.HexColor("#334155"),
      spaceBefore=3 * mm,
      spaceAfter=2 * mm
    ))

    styles.add(ParagraphStyle(
      name="body",
      parent=styles["BodyText"],
      fontName="Helvetica",
      fontSize=9,
      leading=13,
      spaceAfter=2 * mm
    ))

    styles.add(ParagraphStyle(
      name="table_cell",
      parent=styles["BodyText"],
      fontName="Helvetica",
      fontSize=8,
      leading=11
    ))

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title="PC Diagnostics - testiraportti"
    )

    story = []

    story.append(
        Paragraph(
            "PC Diagnostics - testiraportti",
            styles["ReportTitle"]
        )
    )

    story.append(
        Paragraph(
            f"Testiajon tunniste: {format_value(test_run.get('run_id'))}",
            styles["body"]
        )
    )

    story.append(
        Paragraph(
            f"Aloitettu: {format_timestamp(test_run.get('timestamp'))}",
            styles["body"]
        )
    )

    story.append(
        Paragraph(
            f"Päättynyt: {format_timestamp(test_run.get('finished_at'))}",
            styles["body"]
        )
    )

    overall_status = test_run.get("status", "UNKNOWN")

    story.append(
        Paragraph(
            f"Testiajon lopputulos: {format_value(overall_status)}",
            styles["body"]
        )
    )

    story.append(Spacer(1, 4 * mm))

    story.append(
        Paragraph("Laitteistotiedot", styles["section"])
    )

    add_info_table(
        story,
        build_hardware_rows(test_run),
        styles
    )

    add_test_results(story, test_run, styles)

    add_diagnosis(story, diagnosis, styles)

    document.build(
        story,
        onFirstPage=draw_footer,
        onLaterPages=draw_footer
    )

    output.seek(0)
    return output