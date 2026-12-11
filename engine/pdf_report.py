
from datetime import datetime
from io import BytesIO
from xml.sax.saxutils import escape

# ReportLab-kirjaston värit, sivuasetukset ja tekstisuunnittelut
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

# Raportin värit
# Vakioväreillä varmistetaan yhtenäinen ulkoasu kaikilla raporttisivuilla
PRIMARY = colors.HexColor("#1E3A5F")
SECONDARY = colors.HexColor("#334155")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")
TEXT = colors.HexColor("#1E293B")
MUTED = colors.HexColor("#64748B")

STATUS_COLORS = {
    "PASS": "#16803C",
    "NO_FINDINGS": "#16803C",
    "FAIL": "#C62828",
    "WARNING": "#D97706",
    "UNKNOWN": "#64748B"
}


# Testitulosten teknisten kenttien selkokieliset nimet
DETAIL_LABELS = {
    "device": "Tallennuslaite",
    "model": "Malli",
    "serial_number": "Sarjanumero",
    "smart_passed": "SMART-terveystila hyväksytty",
    "smartctl_exit_code": "SMART-ohjelman paluuarvo",
    "ata_reallocated_sectors": "Uudelleensijoitetut sektorit",
    "ata_current_pending_sectors": "Odottavat sektorit",
    "ata_offline_uncorrectable": "Korjaamattomat sektorit",

    "tool": "Testausohjelma",
    "session_type": "Näyttöistunto",
    "window_size": "Ikkunan koko",
    "stress_duration_seconds": "Suunniteltu testiaika (s)",
    "duration_seconds": "Toteutunut testiaika (s)",
    "planned_duration_completed": "Suunniteltu testiaika täyttyi",
    "shutdown_grace_seconds": "Sammutuksen odotusaika (s)",
    "exit_code": "Ohjelman paluuarvo",
    "renderer": "Näytönohjain",
    "opengl_version": "OpenGL-versio",
    "score": "Suorituskykypisteet",

    "memory_mb": "Testattu RAM-muistin määrä",
    "available_memory_mb": "Käytettävissä ollut RAM-muisti",
    "loops": "Testikierrokset",
    "timeout_seconds": "Testin aikaraja",

    "temperature_monitoring_available": "Lämpötilaseuranta käytössä",
    "temperature_monitoring_sample_count": "Lämpötilanäytteitä",
    "temperature_monitoring_interval_seconds": "Näytteenottoväli (s)",

    "health_percent": "Akun kunto",
    "health_source": "Kuntolaskennan tietolähde",
    "charge_percent": "Akun varaustaso",
    "energy_now_wh": "Nykyinen energia",
    "energy_full_wh": "Täyden latauksen kapasiteetti",
    "energy_full_design_wh": "Suunniteltu kapasiteetti",
    "charge_now_ah": "Nykyinen sähkövaraus",
    "charge_full_ah": "Täyden latauksen sähkövaraus",
    "charge_full_design_ah": "Suunniteltu sähkövaraus",
    "cycle_count": "Lataussyklit",
    "voltage_now_v": "Akun jännite",
    "battery_status": "Akun tila",
    "manufacturer": "Akun valmistaja",
    "serial_number": "Akun sarjanumero",
    "technology": "Akun teknologia",

    "health_percent": "Akun kuntoprosentti",
    "capacity_health_percent": "Kapasiteetista laskettu kunto",
    "vendor_state_of_health_percent": "Valmistajan ilmoittama SoH",
    "health_source": "Kuntoarvion tietolähde",
    "health_status": "Valmistajan terveystila",
    "temperature_c": "Akun lämpötila (°C)",
    "temp_alert_max_c": "Lämpötilan yläraja (°C)",
    "temp_alert_min_c": "Lämpötilan alaraja (°C)",
    "internal_resistance_milliohm": "Sisäinen resistanssi (mΩ)",
    "voltage_now_v": "Hetkellinen jännite (V)",
    "voltage_avg_v": "Keskimääräinen jännite (V)",
    "current_now_a": "Hetkellinen virta (A)",
    "current_avg_a": "Keskimääräinen virta (A)",
    "power_w": "Hetkellinen teho (W)",
    "power_direction": "Virran suunta",
    "time_to_empty_minutes": "Arvioitu tyhjenemisaika (min)",
    "time_to_full_minutes": "Arvioitu latautumisaika (min)",
    "capacity_error_margin_percent": "Kapasiteetin virhemarginaali (%)",
    "authentic": "Valmistajan aitoustieto",

    "energy_now_wh": "Nykyinen energia (Wh)",
    "energy_full_wh": "Täyden latauksen kapasiteetti (Wh)",
    "energy_full_design_wh": "Alkuperäinen kapasiteetti (Wh)",
    "charge_now_ah": "Nykyinen sähkövaraus (Ah)",
    "charge_full_ah": "Täyden latauksen sähkövaraus (Ah)",
    "charge_full_design_ah": "Alkuperäinen sähkövaraus (Ah)",
    "lowest_health_battery": "Heikkokuntoisin akku",
    "unassessed_batteries": "Arvioimatta jääneet akut",
    "health_alerts": "Akun terveystilan havainnot",
    "temperature_alerts": "Lämpötilahavainnot",
    "measurement_warnings": "Mittauksen rajoitukset",

    "health_condition": "Akun kuntoluokka",

    "external_power_online": "Verkkovirta kytketty",
    "external_power_sources": "Virtalähteet",
    "charge_behaviour": "Latauksen ohjaustila",
    "charge_control_start_threshold": "Latauksen aloitusraja (%)",
    "charge_control_end_threshold": "Latauksen lopetusraja (%)",
    "charging_progress_detected": "Latauksen eteneminen havaittu",

    "discharge_rate_percent_per_hour": "Purkautumisnopeus (%/h)",
    "charge_change_percent": "Varaustason muutos seurannan aikana (%)",
    "capacity_level": "Akun varaustason luokitus",
    "shutdown_risk_alerts": "Sammumisriskin varoitukset",
    "shutdown_detection_note": "Sammumisen tunnistamisen rajoitukset",

    "monitoring": "Akun toimintaseuranta",
    "monitoring_available": "Seuranta käytettävissä",
    "monitoring_duration_seconds": "Seurannan kesto (s)",
    "monitoring_sample_count": "Seurantanäytteiden määrä",
    "monitoring_warnings": "Seurannan rajoitukset",

    "charging_alerts": "Latauksen poikkeamat",
    "discharge_alerts": "Purkautumisen poikkeamat",

    "voltage_min_design_v": "Suunnittelun vähimmäisjännite (V)",
    "unassessed_batteries": "Arvioimatta jääneet akut",
    "lowest_health_battery": "Heikkokuntoisin akku",
}


def format_value(value, max_length=500):
    # Muutetaan puuttuva arvo selkeäksi tekstiin, jota käyttäjä ymmärtää
    if value is None:
        text = "Ei tietoa"

    # Totuusarvo näytetään suomen kielellä eikä teknisenä True/False-arvona
    elif isinstance(value, bool):
        text = "Kyllä" if value else "Ei"

    # Yksiulotteiset tietorakenteet yhdistetään pilkuilla luettavaan tekstiksi
    elif isinstance(value, (list, tuple)):
        text = ", ".join(str(item) for item in value)

    # Sanakirjat muutetaan avain-arvo-pareiksi PDF-tiedostoa varten
    elif isinstance(value, dict):
        text = ", ".join(
            f"{key}: {item}"
            for key, item in value.items()
        )

    else:
        text = str(value)

    # Rajoitetaan hyvin pitkät arvot, jotta yksittäinen rivi ei leviä sivulta
    if len(text) > max_length:
        text = text[:max_length] + "..."

    # XML-erikoismerkit pakotetaan turvalliseen muotoon ennen ReportLab-muotoilua
    return "<br/>".join(
        escape(line)
        for line in text.splitlines()
    )


def format_timestamp(value):
    # Ilman aikaleimaa näytetään selkeä ei tiedossa -teksti
    if not value:
        return "Ei tiedossa"

    try:
        # ISO-muotoinen aikaleima muunnetaan Pythonin datetime-olioksi
        timestamp = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        # Aika muutetaan paikalliseen aikavyöhykkeeseen ennen näyttämistä
        timestamp = timestamp.astimezone()

        # Näytetään päivämäärä, tunti, minuutti ja sekunti suomalaisessa muodossa
        return timestamp.strftime("%d.%m.%Y %H:%M:%S")

    except (TypeError, ValueError):
        # Virheellisen tai tuntemattoman aikaleiman alkuperäinen arvo säilytetään
        return str(value)


def get_status_color(status):
    # Tuntematon tilanne käyttää harmaata väriä turvallisena oletuksena
    return STATUS_COLORS.get(
        str(status or "UNKNOWN").upper(),
        STATUS_COLORS["UNKNOWN"]
    )


def get_overall_status(test_run):
    # Testiajon oma tila ohittaa yksittäisten testien tilat, jos se on saatavilla
    status = test_run.get("status")

    if status:
        return str(status).upper()

    results = test_run.get("results", [])

    # Ilman testituloksia lopputulos on tuntematon
    if not results:
        return "UNKNOWN"

    # Kerätään kaikki tila-arvot yhdeksi joukkoon, jossa toistoarvot poistuvat
    statuses = {
        str(result.get("status", "UNKNOWN")).upper()
        for result in results
    }

    if "FAIL" in statuses:
        return "FAIL"

    if "WARNING" in statuses:
        return "WARNING"

    if "UNKNOWN" in statuses:
        return "UNKNOWN"

    if statuses == {"PASS"}:
        return "PASS"

    return "UNKNOWN"


def status_paragraph(status, style):
    # Normalisoidaan tila ennen värin ja tekstin muodostamista
    status = str(status or "UNKNOWN").upper()
    color = get_status_color(status)

    # Tilateksti korostetaan lihavoiduksi ja tilaa vastaavalla värillä
    return Paragraph(
        f'<font color="{color}"><b>{escape(status)}</b></font>',
        style
    )


def create_styles():
    # Käytetään ReportLab:n perustyyliä lähtökohtana kaikille PDF-teksteille
    styles = getSampleStyleSheet()

    # Raportin pääotsikko asetetaan keskelle ja tummalla päävärillä
    styles.add(ParagraphStyle(
        name="report_title",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=23,
        leading=28,
        alignment=TA_CENTER,
        textColor=PRIMARY,
        spaceAfter=2 * mm
    ))

    styles.add(ParagraphStyle(
        name="report_subtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14,
        alignment=TA_CENTER,
        textColor=MUTED,
        spaceAfter=7 * mm
    ))

    styles.add(ParagraphStyle(
        name="section",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=PRIMARY,
        spaceBefore=5 * mm,
        spaceAfter=3 * mm,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        name="subsection",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=14,
        textColor=SECONDARY,
        spaceBefore=3 * mm,
        spaceAfter=2 * mm,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        name="report_body",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=TEXT,
        spaceAfter=2 * mm
    ))

    styles.add(ParagraphStyle(
        name="table_cell",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=TEXT
    ))

    styles.add(ParagraphStyle(
        name="table_header",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        textColor=colors.white
    ))

    styles.add(ParagraphStyle(
        name="small_note",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=MUTED
    ))

    return styles


def add_info_table(story, rows, styles):
    # Tyhjä tietotaulukko ohitetaan, jotta raporttiin ei lisätä ylimääräisiä tyhjiä osioita
    if not rows:
        return

    # Taulukon ensimmäiselle riville lisätään tieto- ja arvosarakkeiden otsikot
    table_data = [[
        Paragraph("Tieto", styles["table_header"]),
        Paragraph("Arvo", styles["table_header"])
    ]]

    for label, value in rows:
        # Muotoillaan sekä avain että arvo erillisinä kappaleina
        table_data.append([
            Paragraph(format_value(label), styles["table_cell"]),
            Paragraph(format_value(value), styles["table_cell"])
        ])

    table = Table(
        table_data,
        colWidths=[49 * mm, 125 * mm],
        repeatRows=1,
        hAlign="LEFT"
    )

    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
        ("BACKGROUND", (0, 1), (-1, -1), colors.white),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
        ("RIGHTPADDING", (0, 0), (-1, -1), 7),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6)
    ]))

    story.append(table)
    story.append(Spacer(1, 4 * mm))


def component_list(items, preferred_keys=("model", "name")):
    # Puuttuva komponenttilista näytetään selkeällä ei tietoja -tekstillä
    if not items:
        return "Ei tietoja"

    # Jos arvo ei ole odotettu lista, muutetaan se turvalliseksi tekstiksi
    if not isinstance(items, list):
        return format_value(items)

    values = []

    # Käydään jokainen komponentti läpi yksitellen
    for item in items:
        if isinstance(item, dict):
            parts = []

            # Etsitään ensisijaiset nimi- tai mallitiedot määritettyjen avainten järjestyksessä
            for key in preferred_keys:
                value = item.get(key)

                if value:
                    parts.append(str(value))

            # Tallennuslaitteen koko lisätään mallin perään, jos se on saatavilla
            if item.get("size_gb") is not None:
                parts.append(
                    f'{item["size_gb"]} GB'
                )

            if item.get("interface"):
                parts.append(str(item["interface"]))

            values.append(
                " - ".join(parts) if parts else str(item)
            )

        else:
            values.append(str(item))

    return "; ".join(values) if values else "Ei tietoja"


def build_hardware_sections(test_run):
    # Haetaan laitteistodata testiajon sisästä, ja puuttuva arvo muutetaan tyhjäksi
    hardware = test_run.get("hardware") or {}

    basic = hardware.get("basic") or {}
    cpu = hardware.get("cpu") or {}
    memory = hardware.get("memory") or {}
    computer = hardware.get("computer") or {}
    motherboard = hardware.get("motherboard") or {}
    bios = hardware.get("bios") or {}
    battery = hardware.get("battery") or {}

    # Varmistetaan jokaisen laitteistoryhmän tyyppi ennen avainten lukemista
    if not isinstance(basic, dict):
        basic = {}

    if not isinstance(cpu, dict):
        cpu = {}

    if not isinstance(memory, dict):
        memory = {}

    if not isinstance(computer, dict):
        computer = {}

    if not isinstance(motherboard, dict):
        motherboard = {}

    if not isinstance(bios, dict):
        bios = {}

    if not isinstance(battery, dict):
        battery = {}

    physical_cores = cpu.get("physical_cores")
    logical_threads = cpu.get("logical_threads")

    # Muodostetaan prosessoriytimet luettavaan tekstiin, jos tiedot ovat saatavilla
    if physical_cores is not None or logical_threads is not None:
        cpu_cores = (
            f"Fyysiset ytimet: {physical_cores or '-'}, "
            f"loogiset säikeet: {logical_threads or '-'}"
        )
    else:
        cpu_cores = "Ei tietoja"

    total_memory = memory.get("total_gb")

    # RAM-muistin määrä näytetään kahden desimaalin tarkkuudella
    if isinstance(total_memory, (int, float)):
        memory_text = f"{total_memory:.2f} GB"
    else:
        memory_text = "Ei tietoja"

    manufacturer = computer.get("manufacturer")
    computer_model = computer.get("model")

    # Yhdistetään tietokoneen valmistaja ja malli, jos molemmat tunnetaan
    if manufacturer and computer_model:
        computer_name = f"{manufacturer} {computer_model}"
    else:
        computer_name = computer_model or manufacturer or "Ei tietoja"

    motherboard_text = " ".join(
        str(value)
        for value in (
            motherboard.get("manufacturer"),
            motherboard.get("model")
        )
        if value
    ) or "Ei tietoja"

    # BIOS:n valmistaja ja versio yhdistetään samalle tekstiriville
    bios_text = " ".join(
        str(value)
        for value in (
            bios.get("manufacturer"),
            bios.get("version")
        )
        if value
    ) or "Ei tietoja"

    # Akku näytetään vain, kun havaintotieto on varmistunut
    if battery.get("detected") is True:
        battery_parts = []

        # Lisätään varaustaso vain, kun se on mitattu
        if battery.get("percent") is not None:
            battery_parts.append(
                f'Varaus {battery["percent"]} %'
            )

        if battery.get("plugged") is not None:
            battery_parts.append(
                "Latauksessa"
                if battery["plugged"]
                else "Ei latauksessa"
            )

        battery_text = ", ".join(battery_parts) or "Tunnistettu"

    else:
        battery_text = "Ei havaittua akkua tai tietoa ei saatavilla"

    network = hardware.get("network_interfaces", [])

    sections = [
        (
            "Tietokone ja käyttöjärjestelmä",
            [
                ("Tietokone", basic.get("hostname") or test_run.get("hostname")),
                ("Valmistaja ja malli", computer_name),
                ("Käyttöjärjestelmä", basic.get("running_os")),
                ("Käyttöjärjestelmän versio", basic.get("os_version")),
                ("Arkkitehtuuri", basic.get("architecture"))
            ]
        ),
        (
            "Prosessori ja muisti",
            [
                ("Prosessori", cpu.get("model")),
                ("Prosessorin valmistaja", cpu.get("manufacturer")),
                ("Prosessoriytimet", cpu_cores),
                ("RAM-muisti", memory_text)
            ]
        ),
        (
            "Emolevy ja BIOS",
            [
                ("Emolevy", motherboard_text),
                ("BIOS", bios_text)
            ]
        ),
        (
            "Grafiikka ja tallennus",
            [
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
                )
            ]
        ),
        (
            "Verkkoyhteydet ja akku",
            [
                ("Verkkoliitännät", component_list(network)),
                ("Akku", battery_text)
            ]
        )
    ]

    return [
        (title, [
            (label, value)
            for label, value in rows
            if value is not None and value != ""
        ])
        for title, rows in sections
    ]


def add_hardware_info(story, test_run, styles):
    # Lisätään laitteistotietojen otsikko raportin sivuille
    story.append(
        Paragraph("Laitteistotiedot", styles["section"])
    )

    sections = build_hardware_sections(test_run)

    hardware = test_run.get("hardware") or {}

    has_hardware = any(
        rows for title, rows in sections
    )

    if not hardware or not has_hardware:
        story.append(
            Paragraph(
                "Laitteistotietoja ei ollut saatavilla.",
                styles["report_body"]
            )
        )
        return

    for title, rows in sections:
        if not rows:
            continue

        story.append(
            Paragraph(title, styles["subsection"])
        )

        add_info_table(
            story,
            rows,
            styles
        )


def get_test_display_name(result):
    # Haetaan testitunniste ja lisätiedot selkokielisen nimen muodostamista varten
    test_id = result.get("test_id")
    details = result.get("details") or {}

    # SMART-testiin lisätään levyn nimi, jos testituloksesta löytyy laitetunniste
    if test_id == "smart":
        device = details.get("device")

        if device:
            return f"SMART-tarkistus - {device}"

        return "SMART-levytarkistus"

    names = {
        "cpu_stress": "CPU-kuormitustesti",
        "memory_stress": "RAM-muistitesti",
        "gpu_stress": "GPU-kuormitustesti",
        "temperature": "Lämpötilojen tarkistus",
        "battery": "Akun kuntotesti"
    }

    return names.get(
        test_id,
        result.get("test_name", "Tuntematon testi")
    )


def format_detail_value(key, value):
    # Puuttuva mittausarvo muutetaan selkeäksi tekstitiedoksi
    if value is None:
        return "Ei tietoa"

    # Muutetaan totuusarvot suomenkielisiksi vastausmuodoiksi
    if isinstance(value, bool):
        return "Kyllä" if value else "Ei"

    # Muistin MB-arvo näytetään sekä GiB-arvona että alkuperäisenä megatavuna
    if key == "memory_mb" and isinstance(value, (int, float)):
        return f"{value / 1024:.2f} GiB ({value} MB)"

    if key == "available_memory_mb" and isinstance(value, (int, float)):
        return f"{value / 1024:.2f} GiB ({value} MB)"

    if key == "temperature":
        return f"{value} °C"

    return value


def build_temperature_rows(sensors):
    # Ei kelvolliset lämpötila-anturit ohitetaan ilman virheellistä taulukkoa
    rows = []

    if not isinstance(sensors, dict):
        return rows

    for sensor_id, sensor in sensors.items():
        if not isinstance(sensor, dict):
            continue

        # Anturin oma nimi käytetään tunnisteen sijaan, jos se on saatavilla
        sensor_name = sensor.get("sensor") or sensor_id

        parts = []

        latest = sensor.get("latest_c")
        average = sensor.get("average_c")
        minimum = sensor.get("min_c")
        maximum = sensor.get("max_c")
        samples = sensor.get("samples")

        # Lisätään vain mittaukset, jotka ovat todellisuudessa saatavilla
        if latest is not None:
            parts.append(f"Viimeisin {latest} °C")

        if average is not None:
            parts.append(f"Keskiarvo {average} °C")

        if minimum is not None and maximum is not None:
            parts.append(f"Vaihteluväli {minimum}-{maximum} °C")

        elif maximum is not None:
            parts.append(f"Huippu {maximum} °C")

        if samples is not None:
            parts.append(f"{samples} näytettä")

        limit = (
            sensor.get("critical_limit_c")
            or sensor.get("max_limit_c")
        )

        if limit is not None:
            parts.append(f"Raja-arvo {limit} °C")

        else:
            parts.append("Raja-arvoa ei ilmoitettu")

        if parts:
            rows.append((
                f"Lämpötila - {sensor_name}",
                ", ".join(parts)
            ))

    return rows

def format_alert_list(value):
    # Jos hälytyslista ei ole odotettu tyyppi, käytetään yleistä arvomuotoilua
    if not isinstance(value, list):
        return format_value(value)

    return "; ".join(
        str(item)
        for item in value
    )


def format_external_power_sources(sources):
    # Puuttuva tai tyhjä virtalähdelista näytetään selkeästi
    if not isinstance(sources, list) or not sources:
        return "Ei tietoja"

    values = []

    for source in sources:
        if not isinstance(source, dict):
            continue

        name = source.get("name", "Tuntematon")
        source_type = source.get("type", "Tuntematon")

        online = source.get("online")

        if online is True:
            status = "Kytketty"
        elif online is False:
            status = "Ei kytketty"
        else:
            status = "Ei tietoa"

        values.append(
            f"{name} ({source_type}): {status}"
        )

    return "; ".join(values) if values else "Ei tietoja"


def build_monitoring_rows(monitoring, prefix="Akun seuranta"):
    # Ajallisen seurannan tiedot muotoillaan vain, jos ne ovat sanakirja
    if not isinstance(monitoring, dict):
        return []

    rows = []

    for key, value in monitoring.items():

        if value is None or value == []:
            continue

        label = DETAIL_LABELS.get(
            key,
            key.replace("_", " ").capitalize()
        )

        if isinstance(value, list):
            value = format_alert_list(value)

        elif isinstance(value, dict):
            continue

        value = format_detail_value(key, value)

        rows.append((
            f"{prefix} - {label}",
            value
        ))

    return rows


def build_battery_rows(battery):
    # Virheellistä akun tietomuotoa ei lisätä raporttiin
    if not isinstance(battery, dict):
        return []

    battery_name = battery.get("name", "Tuntematon akku")

    rows = []

    # Jos akkua ei tunnisteta, lisätään vain tunnistustieto
    if battery.get("battery_present") is False:
        return [
            (f"{battery_name} - Akun tunnistus", "Akkua ei havaittu")
        ]

    rows.append((
        f"{battery_name} - Akun tunnistus",
        "Akku tunnistettu"
    ))

    alert_keys = {
        "health_alerts",
        "temperature_alerts",
        "charging_alerts",
        "discharge_alerts",
        "shutdown_risk_alerts",
        "measurement_warnings",
        "monitoring_warnings"
    }

    ignored_keys = {
        "name",
        "battery_present",
        "monitoring",
        "fatal_health_issue"
    }

    for key, value in battery.items():

        if key in ignored_keys:
            continue

        if value is None or value == []:
            continue

        label = DETAIL_LABELS.get(
            key,
            key.replace("_", " ").capitalize()
        )

        if key in alert_keys:
            value = format_alert_list(value)

        elif isinstance(value, dict):
            continue

        elif isinstance(value, list):
            value = format_alert_list(value)

        value = format_detail_value(key, value)

        rows.append((
            f"{battery_name} - {label}",
            value
        ))

    # Ajallisen seurannan tiedot omaksi kokonaisuudekseen.
    monitoring = battery.get("monitoring")

    if isinstance(monitoring, dict):
        rows.extend(
            build_monitoring_rows(
                monitoring,
                prefix=f"{battery_name} - Seuranta"
            )
        )

    return rows

def build_result_detail_rows(details):
    # Testin lisätiedot muotoillaan vasta, kun ne ovat sanakirja
    if not isinstance(details, dict):
        return []

    rows = []

    hidden_keys = {
        "output",
        "stdout",
        "stderr",
        "raw_output",
        "available_devices",
        "device_index",
        "stop_signal"
    }

    batteries = details.get("batteries")

    # Usean tai yhden akun lista käsitellään omana erityistapauksena
    has_battery_list = (
        isinstance(batteries, list)
        and len(batteries) > 0
    )

    # Näytetään jokaisen akun tiedot erikseen.
    if has_battery_list:
        for battery in batteries:
            rows.extend(
                build_battery_rows(battery)
            )

    # Yhden akun mittaustiedot näkyvät jo akun omassa osiossa.
    single_battery_keys = {
        "health_percent",
        "health_condition",
        "health_source",
        "capacity_health_percent",
        "vendor_state_of_health_percent",
        "charge_percent",
        "energy_now_wh",
        "energy_full_wh",
        "energy_full_design_wh",
        "charge_now_ah",
        "charge_full_ah",
        "charge_full_design_ah",
        "capacity_error_margin_percent",
        "cycle_count",
        "temperature_c",
        "temp_alert_max_c",
        "temp_alert_min_c",
        "temp_max_c",
        "temp_min_c",
        "internal_resistance_milliohm",
        "voltage_now_v",
        "voltage_avg_v",
        "voltage_min_design_v",
        "current_now_a",
        "current_avg_a",
        "power_w",
        "power_direction",
        "time_to_empty_minutes",
        "time_to_full_minutes",
        "authentic",
        "capacity_level",
        "charge_behaviour",
        "charge_control_start_threshold",
        "charge_control_end_threshold",
        "discharge_rate_percent_per_hour",
        "charge_change_percent",
        "charging_progress_detected",
        "battery_status",
        "health_status",
        "manufacturer",
        "model",
        "serial_number",
        "technology",
        "monitoring"
    }

    for key, value in details.items():

        if key.lower() in hidden_keys:
            continue

        if key == "batteries":
            continue

        # Yhden akun tiedot esitetään akun omassa osiossa.
        if has_battery_list and len(batteries) == 1:
            if key in single_battery_keys:
                continue

        if value is None or value == "":
            continue

        # Seurannan sisäkkäiset tiedot.
        if key == "monitoring":
            rows.extend(
                build_monitoring_rows(value)
            )
            continue

        # Virtalähteiden tiedot.
        if key == "external_power_sources":
            rows.append((
                DETAIL_LABELS.get(key, "Virtalähteet"),
                format_external_power_sources(value)
            ))
            continue

        # GPU-muistitestin tulos käsitellään erikseen.
        if key == "gpu_memory_test":
            if isinstance(value, dict):
                memory_status = value.get(
                    "status",
                    "UNKNOWN"
                )
                memory_message = value.get(
                    "message",
                    ""
                )

                text = str(memory_status)

                if memory_message:
                    text += f" - {memory_message}"

                rows.append((
                    "GPU-muistitestin tulos",
                    text
                ))

            continue

        # Lämpötila-anturit käsitellään erikseen.
        if key == "temperature_sensors":
            rows.extend(
                build_temperature_rows(value)
            )
            continue

        # Muut sisäkkäiset sanakirjat jätetään pois.
        if isinstance(value, dict):
            continue

        # Listat käsitellään niiden sisällön mukaan.
        if isinstance(value, (list, tuple)):

            if not value:
                continue

            if all(
                isinstance(item, (str, int, float, bool))
                for item in value
            ):
                value = ", ".join(
                    str(item)
                    for item in value
                )

            elif key == "external_power_sources":
                value = format_external_power_sources(value)

            else:
                continue

        label = DETAIL_LABELS.get(
            key,
            key.replace("_", " ").capitalize()
        )

        value = format_detail_value(key, value)

        rows.append((label, value))

    return rows

def add_test_results(story, test_run, styles):
    # Testitulokset haetaan testiajon sisäisestä tuloslistasta
    results = test_run.get("results", [])

    story.append(
        Paragraph("Testitulokset", styles["section"])
    )

    if not results:
        # Tyhjä tuloslista näytetään käyttäjälle selkeänä ilmoituksena
        story.append(
            Paragraph(
                "Testituloksia ei löytynyt.",
                styles["report_body"]
            )
        )
        return

    # Testitulosten yhteenvetotaulukko.
    summary_rows = [[
        Paragraph("Testi", styles["table_header"]),
        Paragraph("Tila", styles["table_header"]),
        Paragraph("Yhteenveto", styles["table_header"])
    ]]

    for result in results:
        summary_rows.append([
            Paragraph(
                format_value(get_test_display_name(result)),
                styles["table_cell"]
            ),
            status_paragraph(
                result.get("status", "UNKNOWN"),
                styles["table_cell"]
            ),
            Paragraph(
                format_value(result.get("message", "")),
                styles["table_cell"]
            )
        ])

    summary_table = Table(
        summary_rows,
        colWidths=[65 * mm, 23 * mm, 86 * mm],
        repeatRows=1,
        hAlign="LEFT"
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7)
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 6 * mm))

    # Yksittäisten testien tarkemmat tiedot.
    story.append(
        Paragraph(
            "Testien mittaustiedot",
            styles["section"]
        )
    )

    for index, result in enumerate(results, start=1):
        details = result.get("details") or {}

        title = get_test_display_name(result)

        story.append(
            Paragraph(
                f"{index}. {format_value(title)}",
                styles["subsection"]
            )
        )

        story.append(
            status_paragraph(
                result.get("status", "UNKNOWN"),
                styles["report_body"]
            )
        )

        message = result.get("message")

        if message:
            story.append(
                Paragraph(
                    format_value(message),
                    styles["report_body"]
                )
            )

        detail_rows = build_result_detail_rows(details)

        if detail_rows:
            story.append(
                Paragraph(
                    "Keskeiset mittaustiedot",
                    styles["small_note"]
                )
            )

            add_info_table(
                story,
                detail_rows,
                styles
            )

        story.append(Spacer(1, 3 * mm))


def add_bullet_list(story, title, items, styles):
    # Tyhjä tai virheellinen luettelo ohitetaan kokonaan
    if not isinstance(items, list) or not items:
        return

    story.append(
        Paragraph(
            f"<b>{escape(title)}</b>",
            styles["report_body"]
        )
    )

    for item in items:
        story.append(
            Paragraph(
                f"&bull; {format_value(item)}",
                styles["report_body"]
            )
        )

    story.append(Spacer(1, 2 * mm))


def build_evidence_rows(evidence):
    # Diagnoosin evidenssi näytetään vain kelvollisena sanakirjana
    if not isinstance(evidence, dict):
        return []

    rows = []

    for key, value in evidence.items():

        if value is None or value == []:
            continue

        label = DETAIL_LABELS.get(
            key,
            key.replace("_", " ").capitalize()
        )

        # Ajallinen akkujen seuranta.
        if key == "monitoring" and isinstance(value, dict):
            rows.extend(
                build_monitoring_rows(
                    value,
                    prefix="Akun seuranta"
                )
            )
            continue

        # Virtalähteet.
        if key == "external_power_sources":
            rows.append((
                label,
                format_external_power_sources(value)
            ))
            continue

        # Listat, kuten lataus- ja purkautumisvaroitukset.
        if isinstance(value, (list, tuple)):
            if not value:
                continue

            if all(
                isinstance(item, (str, int, float, bool))
                for item in value
            ):
                formatted = "; ".join(
                    str(item)
                    for item in value
                )

            else:
                continue

            rows.append((
                label,
                format_value(formatted)
            ))
            continue

        # Muut sisäkkäiset tiedot jätetään tästä taulukosta pois.
        if isinstance(value, dict):
            continue

        rows.append((
            label,
            format_detail_value(key, value)
        ))

    return rows

def add_diagnosis(story, diagnosis, styles):
    # Lisätään diagnoosion otsikko raportin loogiseen järjestykseen
    story.append(
        Paragraph(
            "Diagnoosi ja havainnot",
            styles["section"]
        )
    )

    # Diagnoosin puuttuminen ei saa estää raportin muuten muodostumista
    if not isinstance(diagnosis, dict):
        story.append(
            Paragraph(
                "Diagnoositietoja ei ole saatavilla.",
                styles["report_body"]
            )
        )
        return

    status = diagnosis.get("status", "UNKNOWN")

    summary = diagnosis.get(
        "summary",
        "Yhteenvetoa ei saatavilla."
    )

    display_status = (
        "Ei havaintoja"
        if status == "NO_FINDINGS"
        else status
    )

    # Tilan väri haetaan raportille yhteisestä tilavärikartasta
    color = get_status_color(status)

    diagnosis_table = Table(
        [[
            Paragraph(
                "<b>Diagnoosin tila</b>",
                styles["table_cell"]
            ),
            Paragraph(
                f'<font color="{color}">'
                f'<b>{escape(str(display_status))}</b>'
                f'</font>',
                styles["table_cell"]
            )
        ]],
        colWidths=[49 * mm, 125 * mm]
    )

    diagnosis_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 8),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 8)
    ]))

    story.append(diagnosis_table)
    story.append(Spacer(1, 3 * mm))

    story.append(
        Paragraph(
            format_value(summary),
            styles["report_body"]
        )
    )

    findings = diagnosis.get("findings", [])

    # Jos havaintoja ei ole, raporttiin lisätään vain diagnoosin yhteenveto
    if not findings:
        story.append(
            Paragraph(
                "Diagnoosissa ei havaittu kirjattuja löydöksiä.",
                styles["report_body"]
            )
        )
        return

    story.append(
        Paragraph(
            "Havaitut löydökset",
            styles["subsection"]
        )
    )

    for index, finding in enumerate(findings, start=1):

        # Virheelliset tai muun tyyppiset havainnot ohitetaan
        if not isinstance(finding, dict):
            continue

        title = (
            finding.get("title")
            or finding.get("component")
            or finding.get("name")
            or f"Löydös {index}"
        )

        severity = finding.get("severity", "UNKNOWN")

        observation = finding.get("observation", "")

        story.append(
            Paragraph(
                f"{index}. {format_value(title)}",
                styles["subsection"]
            )
        )

        severity_color = get_status_color(severity)

        story.append(
            Paragraph(
                f'<b>Vakavuus:</b> '
                f'<font color="{severity_color}">'
                f'<b>{format_value(severity)}</b></font>',
                styles["report_body"]
            )
        )

        if observation:
            story.append(
                Paragraph(
                    f"<b>Havainto:</b> {format_value(observation)}",
                    styles["report_body"]
                )
            )

        # Mahdolliset syyt.
        add_bullet_list(
            story,
            "Mahdolliset syyt",
            finding.get("possible_causes"),
            styles
        )

        # Suositellut jatkotoimenpiteet.
        add_bullet_list(
            story,
            "Suositellut toimenpiteet",
            finding.get("recommendations"),
            styles
        )

        # Keskeiset todisteet.
        evidence_rows = build_evidence_rows(
            finding.get("evidence")
        )

        if evidence_rows:
            story.append(
                Paragraph(
                    "<b>Keskeiset mittaustiedot</b>",
                    styles["report_body"]
                )
            )

            add_info_table(
                story,
                evidence_rows,
                styles
            )

        story.append(Spacer(1, 4 * mm))


def add_summary_cards(story, results, styles):
    # Lasketaan aluksi jokaisen testitilan määrä
    counts = {
        "PASS": 0,
        "WARNING": 0,
        "FAIL": 0,
        "UNKNOWN": 0
    }

    for result in results:
        # Tuntematon tilanne käsitellään UNKNOWN-luokassa
        status = str(
            result.get("status", "UNKNOWN")
        ).upper()

        if status in counts:
            counts[status] += 1
        else:
            counts["UNKNOWN"] += 1

    cards = []

    for status in ("PASS", "WARNING", "FAIL", "UNKNOWN"):
        color = get_status_color(status)

        cards.append([
            Paragraph(
                f'<font color="{color}">'
                f'<b>{counts[status]}</b></font>',
                styles["report_title"]
            ),
            Paragraph(
                escape(status),
                styles["small_note"]
            )
        ])

    summary_table = Table(
        [cards],
        colWidths=[43.5 * mm] * 4
    )

    summary_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7)
    ]))

    story.append(summary_table)
    story.append(Spacer(1, 5 * mm))


def add_report_header(story, test_run, styles):
    # Raportin otsikko ja alikuvateksti muodostavat ensimmäisen sivun yläosan
    story.append(
        Paragraph(
            "PC Diagnostics",
            styles["report_title"]
        )
    )

    story.append(
        Paragraph(
            "TIETOKONEEN TESTIRAPORTTI",
            styles["report_subtitle"]
        )
    )

    overall_status = get_overall_status(test_run)

    status_color = get_status_color(overall_status)

    status_table = Table(
        [[
            Paragraph(
                "<b>TESTAUKSEN LOPPUTULOS</b>",
                styles["table_cell"]
            ),
            Paragraph(
                f'<font color="{status_color}">'
                f'<b>{escape(overall_status)}</b></font>',
                styles["table_cell"]
            )
        ]],
        colWidths=[115 * mm, 59 * mm]
    )

    status_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("BOX", (0, 0), (-1, -1), 0.8, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("TOPPADDING", (0, 0), (-1, -1), 9),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 9)
    ]))

    story.append(status_table)
    story.append(Spacer(1, 5 * mm))

    metadata_rows = [
        ("Tietokone", test_run.get("hostname") or
         (test_run.get("hardware") or {}).get("basic", {}).get("hostname")),
        ("Testauksen aloitus", format_timestamp(test_run.get("timestamp"))),
        ("Testauksen päättyminen", format_timestamp(test_run.get("finished_at"))),
        ("Testiajon tunniste", test_run.get("run_id"))
    ]

    metadata_rows = [
        (label, value)
        for label, value in metadata_rows
        if value is not None and value != ""
    ]

    add_info_table(
        story,
        metadata_rows,
        styles
    )


def draw_page_decorations(canvas, document):
    # Tallennetaan canvasin nykyinen tila, jotta piirrettävät arvot eivät vuoda seuraaville sivuille
    canvas.saveState()

    # A4-sivun mitat haetaan ReportLab:n sivukokoasetuksesta
    page_width, page_height = A4

    # Ylätunniste.
    canvas.setFont("Helvetica-Bold", 8)
    canvas.setFillColor(PRIMARY)

    canvas.drawString(
        18 * mm,
        page_height - 11 * mm,
        "PC DIAGNOSTICS"
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)

    canvas.drawRightString(
        page_width - 18 * mm,
        page_height - 11 * mm,
        "Tietokoneen testiraportti"
    )

    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.5)

    canvas.line(
        18 * mm,
        page_height - 14 * mm,
        page_width - 18 * mm,
        page_height - 14 * mm
    )

    # Alatunniste.
    canvas.line(
        18 * mm,
        16 * mm,
        page_width - 18 * mm,
        16 * mm
    )

    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(MUTED)

    canvas.drawString(
        18 * mm,
        10 * mm,
        "PC Diagnostics - testiraportti"
    )

    canvas.drawRightString(
        page_width - 18 * mm,
        10 * mm,
        f"Sivu {document.page}"
    )

    canvas.restoreState()


def create_pdf_report(test_run, diagnosis=None):
    # Estetään raportin muodostus, jos testiajon päädata ei ole sanakirja
    if not isinstance(test_run, dict):
        raise ValueError("Testiajon tiedot ovat virheelliset")

    # PDF tallennetaan ensin muistivirtaan, jotta palautettava tiedosto voidaan lukita myöhemmin
    output = BytesIO()

    # Tekstityylit luodaan kerran koko raportille
    styles = create_styles()

    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title="PC Diagnostics - testiraportti",
        author="PC Diagnostics",
        subject="Tietokoneen laitteiston testitulokset"
    )

    # Story-listaan kerätään PDF:n kappaleet, taulukot ja välit oikeassa järjestyksessä
    story = []

    results = test_run.get("results", [])

    # Tuloksena ei kelvollinen lista muutetaan tyhjäksi raporttia varten
    if not isinstance(results, list):
        results = []

    # Raportin perustiedot.
    add_report_header(
        story,
        test_run,
        styles
    )

    # Testitulosten yhteenveto.
    story.append(
        Paragraph(
            "Testien yhteenveto",
            styles["section"]
        )
    )

    add_summary_cards(
        story,
        results,
        styles
    )

    # Laitteiston tiedot.
    add_hardware_info(
        story,
        test_run,
        styles
    )

    # Testitulokset ja mittaustiedot.
    add_test_results(
        story,
        test_run,
        styles
    )

    # Diagnoosit.
    if diagnosis is None:
        diagnosis = test_run.get("diagnosis")

    add_diagnosis(
        story,
        diagnosis,
        styles
    )

    # PDF-tiedoston muodostaminen.
    document.build(
        story,
        onFirstPage=draw_page_decorations,
        onLaterPages=draw_page_decorations
    )

    output.seek(0)

    return output