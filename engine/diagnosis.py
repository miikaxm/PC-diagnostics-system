import math

# Diagnostiikkamoottori muuttaa testiohjelmien raakatulokset
# käyttäjälle ymmärrettäviksi havaintolistaksi.

# Testitulosten analysointi
def analyze_test_run(test_run):
    # Haetaan testikerran tulokset
    results = test_run.get("results", [])

    # Estetään analysointi, jos testikerran tulosmuoto on virheellinen
    if not isinstance(results, list):
        raise ValueError("Testitulokset eivät ole lista")

    # Lista havaituista ongelmista ja toimenpiteistä
    findings = []

    # Seurataan erikseen, kuinka monta diagnoosimoottorin tuntemaa testiä löydettiin
    analyzed_tests = 0

    # Käydään testikerran kaikki tulokset läpi yksitellen
    for result in results:
        if not isinstance(result, dict):
            continue

        # Poimitaan testitunniste, tila ja mahdollinen ohjelman ilmoittama viesti
        test_id = result.get("test_id")
        status = result.get("status", "UNKNOWN")
        message = result.get("message", "")

        # Muutetaan tila yhtenäiseen muotoon ennen testikohtaista analysointia
        if isinstance(status, str):
            status = status.strip().upper()
        else:
            status = "UNKNOWN"

        # Tuntematon tilakoodi muutetaan UNKNOWN-tilaksi
        if status not in {"PASS", "WARNING", "FAIL", "UNKNOWN"}:
            status = "UNKNOWN"

            if not message:
                message = "Testi palautti tuntemattoman tilakoodin."

        # Testikohtaiset lisätiedot jätetään tyhjänä sanakirjana puuttuvien tietojen sijaan
        details = result.get("details") or {}

        if not isinstance(details, dict):
            details = {}

        # Jos testi on CPU-rasitustesti, analysoidaan sen tulos erillään
        if test_id == "cpu_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_cpu_stress(status, message, details)
            )

        # Jos testi on muistin rasitustesti, käytetään RAM-kohtaista analysointia
        elif test_id == "memory_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_memory_stress(status, message, details)
            )

        # Akun kuntotestin tulokset analysoidaan erikseen
        elif test_id == "battery":
            analyzed_tests += 1
            findings.extend(
                analyze_battery_test(status, message, details)
            )

        # Jos testi on lämpötilatesti, tarkistetaan anturien ja raja-arvojen tulokset
        elif test_id == "temperature":
            analyzed_tests += 1
            findings.extend(
                analyze_temperature(status, message, details)
            )

        # GPU-testiä ja sen lämpötila- sekä muistiseurannan tuloksia analysoidaan yhdessä
        elif test_id == "gpu_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_gpu_stress(status, message, details)
            )

        # SMART- ja tallennuslevyn terveystestin tulos tunnistetaan molemmilla nimillä
        elif test_id in ("smart", "storage_smart"):
            analyzed_tests += 1
            smart_findings = analyze_smart(
                status, message, details
            )

            # Lisätään levyn nimi havaintojen otsikkoon, jos laitetiedot ovat saatavilla
            device = details.get("device")

            for finding in smart_findings:
                if device:
                    finding["title"] = (
                        f'{finding["title"]} ({device})'
                    )

            findings.extend(smart_findings)

    # Jos testikerrassa ei ollut yhtään tuettua testiä, palautetaan UNKNOWN-yhteenveto
    if analyzed_tests == 0:
        return {
            "run_id": test_run.get("run_id"),
            "status": "UNKNOWN",
            "summary": (
                "Testikerta ei sisältänyt diagnoosimoottorin "
                "tukemia testejä."
            ),
            "findings": []
        }

    # Muodostetaan kokonaistila tulosten vakavuuden perusteella
    if any(item["severity"] == "FAIL" for item in findings):
        diagnosis_status = "FAIL"

    elif any(item["severity"] == "WARNING" for item in findings):
        diagnosis_status = "WARNING"

    elif any(item["severity"] == "UNKNOWN" for item in findings):
        diagnosis_status = "UNKNOWN"

    else:
        diagnosis_status = "NO_FINDINGS"

    # Palautetaan koko testikerran yhteenveto ilman yksittäisten testien raakadataa
    return {
        "run_id": test_run.get("run_id"),
        "status": diagnosis_status,
        "summary": (
            "Analysoiduissa testeissä ei havaittu "
            "raportoitavia ongelmia"
            if diagnosis_status == "NO_FINDINGS"
            else f"Diagnostiikassa muodostettiin {len(findings)} havaintoa."
        ),
        "findings": findings
    }

# cpu rasitustestin tulosten tarkistus
def analyze_cpu_stress(status, message, details):
    findings = []

    # Haetaan mittaustiedot
    exit_code = details.get("exit_code")
    cpu_average = details.get("cpu_average_percent")

    # Haetaan lämpötila-antureiden arvot ja mittauksen virheilmoitukset
    temperature_sensors = details.get("temperature_sensors") or {}
    monitoring_errors = details.get("monitoring_errors") or []

    # Merkitään, oliko lämpötilaseuranta ylipäätään käytettävissä
    temperature_monitoring_available = details.get(
        "temperature_monitoring_available",
        False
    )

    # Haetaan cpu:n kellotaajuuden mittaustiedot
    cpu_frequency_summary = details.get("cpu_frequency_summary_mhz") or {}

    # Merkitään erikseen, voitiinko kellotaajuusluvunmittaus suorittaa
    cpu_frequency_monitoring_available = details.get("cpu_frequency_monitoring_available") is True

    # Haetaan lämpökuristuksen mittaustiedot
    thermal_throttling_counters_available = details.get("thermal_throttling_counters_available") is True

    # Merkitään, havaittiinko testin aikana todellista lämpökuristusta
    thermal_throttling_detected = details.get("thermal_throttling_detected_during_test") is True

    # Säilytetään lämpökuristuksen laskuriarvojen muutos diagnoosin evidenssinä
    thermal_throttling_changes = details.get("thermal_throttling_changes") or {}

    # Tarkistetaan suoritettiinko varsinainen rasitustesti
    test_was_run = details.get("duration_seconds") is not None

    # Varmistetaan että mittaustiedot ovat oikean tyyppisiä
    if not isinstance(cpu_frequency_summary, dict):
        cpu_frequency_summary = {}

    if not isinstance(thermal_throttling_changes, dict):
        thermal_throttling_changes = {}

    # Muodostetaan testituloksen perusteella havainto vakavimmasta tilasta
    # Jos stress-ng ilmoitti kuormitustyöprosessin epäonnistumisesta
    if status == "FAIL":
        # Lisätään vakava havainto prosessorin epäonnistuneesta rasitustestistä
        findings.append({
            "component": "CPU",
            "severity": "FAIL",
            "title": "CPU-rasitustesti epäonnistui",
            "observation": message,
            "possible_causes": [
                "Prosessorin tai muistijärjestelmän epävakaus",
                "Ylikellotus tai virheelliset BIOS-asetukset",
                "Mahdollinen jäähdytys. tai virransyöttöongelma",
                "Testiohjelman tai käyttöjärjestelmän ongelma"
            ],
            "recommendations": [
                "Toista CPU-rasitustesti",
                "Tarkista prosessorin lämpötilat",
                "Palauta mahdoolliset ylikellotusasetukset oletuksiin",
                "Tarkista järjestelmälokit ja testiohjelman tuloste"
            ],
            "evidence": {
                "stress_ng_exit_code": exit_code,
                "cpu_average_percent": cpu_average
            }
        })

    # Jos testi valmistui poikkeavasti tai aikakatkaistiin
    elif status == "WARNING":
        findings.append({
            "component": "CPU",
            "severity": "WARNING",
            "title": "CPU-rasitustesti poikkesi normaalista",
            "observation": message,
            "possible_causes": [
                "Testin keskeytyminen",
                "Resurssipula tai järjestelmän kuormitus",
                "Mahdollinen ohjelmisto- tai laitteisto-ongelma"
            ],
            "recommendations": [
                "Tarkista stress-ng:n tuloste",
                "Toista testi ja seuraa järjestelmän toimintaa"
            ],
            "evidence": {
                "stress_ng_exit_code": exit_code,
            }
        })

    # Testistä ei saatu luotettavaa lopputulosta
    elif status == "UNKNOWN":
        findings.append({
            "component": "CPU",
            "severity": "UNKNOWN",
            "title": "CPU-testin tulosta ei voitu määrittää",
            "observation": message,
            "possible_causes": [
                "Testiohjelma puuttuu tai testiä ei voitu suorittaa",
                "Testin käynnistys tai tulosten lukeminen epäonnistui"
            ],
            "recommendations": [
                "Tarkista stress-ng:n asennus ja suoritusvirheet"
            ],
            "evidence": {
                "stress_ng_exit_code": exit_code,
            }
        })

    # Tarkistetaan havaittiinko lämpökuristusta testin aikana
    if test_was_run and thermal_throttling_detected:
        findings.append({
            "component": "Cooling",
            "severity": "WARNING",
            "title": "CPU:n lämpökuristusta havaittiin kuormituksen aikana",
            "observation": (
                "Lämpökuristuksen laskurit kasvoivat CPU-testin aikana. "
                "Prosessorin lämpötilaan liittyvä suojatoiminto aktivoitui."
            ),
            "possible_causes": [
                "Prosessori saavutti lämpötilaan liittyvän suojarajan",
                "Jäähdytyksen kapasiteetti ei riittänyt kuormituksessa",
                "Tuulettimien toiminnassa tai ilmanvaihdossa voi olla ongelma"
            ],
            "recommendations": [
                "Tarkista prosessorin lämpötilat testituloksista",
                "Tarkista tuulettimien ja jäähdytyksen toiminta",
                "Tarkista jäähdytysrivaston puhtaus ja ilmanvaihto",
                "Toista CPU-rasitustesti ja vertaa tuloksia"
            ],
            "evidence": {
                "thermal_throttling_changes": thermal_throttling_changes,
                "temperature_sensors": temperature_sensors,
                "cpu_frequency_summary_mhz": cpu_frequency_summary
            }
        })

    # Jos lämpökuristuksen laskureita ei ole saatavilla
    if test_was_run and not thermal_throttling_counters_available:
        findings.append({
            "component": "Cooling",
            "severity": "UNKNOWN",
            "title": "CPU:n lämpökuristusta ei voitu seurata",
            "observation": (
                "Linux ei tarjonnut tarvittavia lämpökuristuksen "
                "laskureita. Lämpökuristusta ei siksi voida "
                "vahvistaa eikä sulkea pois."
            ),
            "possible_causes": [
                "Prosessori ei tue käytettyä mittausrajapintaa",
                "Kernel tai laitteisto ei tarjoa thermal_throttle-laskureita"
            ],
            "recommendations": [
                "Tarkista prosessorin ja kernelin mittaustuki",
                "Huomioi mittauksen puuttuminen tuloksia arvioitaessa"
            ],
            "evidence": {
                "thermal_throttling_counters_available": False
            }
        })

    # Jos cpu:n kellotaajuutta ei voitu mitata
    if test_was_run and not cpu_frequency_monitoring_available:
        findings.append({
            "component": "CPU",
            "severity": "UNKNOWN",
            "title": "CPU:n kellotaajuuden seuranta ei ollut käytettävissä",
            "observation": (
                "Prosessorin kellotaajuuksia ei saatu luettua "
                "Linuxin CPUFreq-rajapinnasta. Tämä ei yksin "
                "tarkoita prosessorin toimintahäiriötä."
            ),
            "possible_causes": [
                "CPUFreq-ajuri ei ole käytössä",
                "Laitteisto tai kernel ei tarjoa kyseisiä taajuustietoja"
            ],
            "recommendations": [
                "Tarkista Linuxin CPUFreq-tuki",
                "Tarkista löytyykö CPUFreq-hakemistosta taajuustietoja"
            ],
            "evidence": {
                "cpu_frequency_monitoring_available": False
            }
        })

    # Jos mittausvirheitä on tai lämpötila-antureita ei ollut saatavilla,
    # seurannan puutteellisuus merkitään erilliseksi havaintoksi
    if test_was_run and (
        monitoring_errors or not temperature_monitoring_available
    ):
        findings.append({
            "component": "Cooling",
            "severity": "UNKNOWN",
            "title": "CPU-testin aikainen mittaus oli puutteellinen",
            "observation": "CPU-testin lämpötilaseuranta ei ollut käytettävissä tai kaikkia mittauksia ei saatu luettua",
            "possible_causes": [
                "Lämpötila-anturin tai sensors-ohjelamn lukuvirhe"
            ],
            "recommendations": [
                "Tarkista lm-sensors ja käytettävissä olevat anturit"
            ],
            "evidence": {
                "monitoring_errors": monitoring_errors
            }
        })

    # Tallennetaan CPU:n mittaustiedot havaintojen taustatiedoiksi
    for finding in findings:
        # Lisää lämpö- ja kellotaajuustiedot vain CPU-komponentille
        if finding["component"] == "CPU":
            # Säilytetään lämpötila-antureiden mittausarvot havainnon evidenssinä
            finding["evidence"]["temperature_sensors"] = (
                temperature_sensors
            )

            # Säilytetään CPU:n kellotaajuusyhteenveto havainnon evidenssinä
            finding["evidence"]["cpu_frequency_summary_mhz"] = (
                cpu_frequency_summary
            )

            # Merkitään, havaittiinko lämpökuristus rasitustestin aikana
            finding["evidence"]["thermal_throttling_detected"] = (
                thermal_throttling_detected
            )

            # Säilytetään lämpökuristuksen laskureiden muutokset
            finding["evidence"]["thermal_throttling_changes"] = (
                thermal_throttling_changes
            )

    return findings

# Akun kuntotestin tulosten analysointi
def analyze_battery_test(status, message, details):
    findings = []

    # Akun puuttuminen ei tarkoita laitteistovikaa.
    if details.get("battery_present") is not True:
        # Jos akku ei ole asennettu, akun analyysia ei tehdä
        return findings

    # Haetaan akun kunnon prosentti erillisenä, jotta se voidaan käyttää suoraan arvioinnissa
    health_percent = details.get("health_percent")

    # Varmistetaan hälytyslistojen oikea tyyppi.
    def get_alert_list(key):
        value = details.get(key, [])
        return value if isinstance(value, list) else []

    health_alerts = get_alert_list("health_alerts")
    temperature_alerts = get_alert_list("temperature_alerts")
    charging_alerts = get_alert_list("charging_alerts")
    discharge_alerts = get_alert_list("discharge_alerts")
    shutdown_risk_alerts = get_alert_list("shutdown_risk_alerts")
    measurement_warnings = get_alert_list("measurement_warnings")
    monitoring_warnings = get_alert_list("monitoring_warnings")

    # Varmistetaan, että ulkoisten virtalähteiden tiedot ovat listamuotoisia
    external_power_sources = details.get("external_power_sources")
    if not isinstance(external_power_sources, list):
        external_power_sources = []

    # Varmistetaan, että seurantatiedot ovat sanakirjan muotoisia
    monitoring = details.get("monitoring")
    if not isinstance(monitoring, dict):
        monitoring = {}

    evidence = {
        # Akun kunto
        "health_percent": health_percent,
        "health_condition": details.get("health_condition"),
        "capacity_health_percent": details.get(
            "capacity_health_percent"
        ),
        "vendor_state_of_health_percent": details.get(
            "vendor_state_of_health_percent"
        ),
        "health_source": details.get("health_source"),

        # Varaus ja kapasiteetti
        "charge_percent": details.get("charge_percent"),
        "energy_now_wh": details.get("energy_now_wh"),
        "energy_full_wh": details.get("energy_full_wh"),
        "energy_full_design_wh": details.get(
            "energy_full_design_wh"
        ),
        "charge_now_ah": details.get("charge_now_ah"),
        "charge_full_ah": details.get("charge_full_ah"),
        "charge_full_design_ah": details.get(
            "charge_full_design_ah"
        ),
        "capacity_error_margin_percent": details.get(
            "capacity_error_margin_percent"
        ),
        "cycle_count": details.get("cycle_count"),

        # Akun sähköiset tiedot
        "battery_status": details.get("battery_status"),
        "health_status": details.get("health_status"),
        "temperature_c": details.get("temperature_c"),
        "internal_resistance_milliohm": details.get(
            "internal_resistance_milliohm"
        ),
        "voltage_now_v": details.get("voltage_now_v"),
        "voltage_min_design_v": details.get(
            "voltage_min_design_v"
        ),
        "current_now_a": details.get("current_now_a"),
        "power_w": details.get("power_w"),
        "power_direction": details.get("power_direction"),
        "time_to_empty_minutes": details.get(
            "time_to_empty_minutes"
        ),
        "time_to_full_minutes": details.get(
            "time_to_full_minutes"
        ),

        # Lataus- ja purkautumisseuranta
        "external_power_online": details.get(
            "external_power_online"
        ),
        "external_power_sources": external_power_sources,
        "discharge_rate_percent_per_hour": details.get(
            "discharge_rate_percent_per_hour"
        ),
        "charge_change_percent": details.get(
            "charge_change_percent"
        ),
        "charging_progress_detected": details.get(
            "charging_progress_detected"
        ),
        "charge_behaviour": details.get("charge_behaviour"),
        "charge_control_start_threshold": details.get(
            "charge_control_start_threshold"
        ),
        "charge_control_end_threshold": details.get(
            "charge_control_end_threshold"
        ),
        "capacity_level": details.get("capacity_level"),

        # Seurannan tiedot
        "monitoring": monitoring,
        "monitoring_warnings": monitoring_warnings,

        # Havaitut poikkeamat
        "health_alerts": health_alerts,
        "temperature_alerts": temperature_alerts,
        "charging_alerts": charging_alerts,
        "discharge_alerts": discharge_alerts,
        "shutdown_risk_alerts": shutdown_risk_alerts,
        "measurement_warnings": measurement_warnings,

        "shutdown_detection_note": details.get(
            "shutdown_detection_note"
        )
    }

    # Tarkistetaan myös, ettei PASS-tila ole ristiriidassa
    # testin palauttamien varsinaisten hälytysten kanssa.
    has_alerts = any((
        health_alerts,
        temperature_alerts,
        charging_alerts,
        discharge_alerts,
        shutdown_risk_alerts
    ))

    # Jos testi ilmoittaa PASS-tilan mutta sisältää hälytyksiä,
    # testiä ei pidetä täysin normaalina
    if status == "PASS" and has_alerts:
        status = "WARNING"

    # Kaikki akun tarkistukset onnistuivat.
    if status == "PASS":
        # Palautetaan tyhjä havaintolista, koska virheitä ei löytynyt
        return findings

    # Mahdolliset syyt ja suositukset muodostetaan havaintojen mukaan.
    possible_causes = [
        "Akun luonnollinen ikääntyminen",
        "Akun kapasiteetin heikentyminen"
    ]

    recommendations = [
        "Seuraa akun kapasiteetin ja kunnon kehittymistä",
        "Tarkista akun lämpötila ja terveystila"
    ]

    # Akun kapasiteetin heikkeneminen.
    if health_percent is not None and health_percent < 90:
        # Alhainen kunto lisää kapasiteetin heikkenemiseen liittyviä mahdollisia syitä
        possible_causes.append(
            "Akun täysi kapasiteetti on pienentynyt alkuperäisestä."
        )
        # Alhaisen kunnon yhteydessä suositellaan akun vaihtamista vain tarpeen mukaan
        recommendations.append(
            "Harkitse akun vaihtamista, jos käyttöaika on selvästi lyhentynyt."
        )

    # Nopea purkautuminen.
    if discharge_alerts:
        possible_causes.append(
            "Akun varaustaso laski seurannan aikana tavallista nopeammin."
        )
        possible_causes.append(
            "Suuri järjestelmäkuormitus tai taustaprosessit voivat "
            "lisätä akun kulutusta."
        )
        recommendations.extend([
            "Toista purkautumisen seuranta vastaavissa olosuhteissa.",
            "Tarkista prosessorin, näytönohjaimen ja muiden laitteiden kuormitus.",
            "Vertaa akun kulutusta kevyessä ja normaalissa käytössä."
        ])

    # Latausongelmat.
    if charging_alerts:
        possible_causes.append(
            "Akun latauskäyttäytymisessä havaittiin poikkeama."
        )
        possible_causes.append(
            "Laturi, latausliitin, virtalähde tai akun ohjain "
            "voi aiheuttaa latausongelman."
        )
        recommendations.extend([
            "Tarkista laturin ja latausliittimen toiminta.",
            "Kokeile valmistajan mukaista yhteensopivaa virtalähdettä.",
            "Toista latauksen seuranta pidemmällä mittausjaksolla."
        ])

    # Sammumisriski.
    if shutdown_risk_alerts:
        possible_causes.append(
            "Akun varaustaso tai jännite on saavuttanut kriittisen tason."
        )
        recommendations.extend([
            "Kytke verkkovirta mahdollisimman pian.",
            "Tallenna avoimet työt ja varmuuskopioi tärkeät tiedot.",
            "Tarkista akun ja latausjärjestelmän toiminta."
        ])

    # Lämpötilapoikkeamat.
    if temperature_alerts:
        possible_causes.append(
            "Akun lämpötila on saavuttanut laitteen ilmoittaman hälytysrajan."
        )
        recommendations.extend([
            "Tarkista akun lämpötila ja jäähdytysolosuhteet.",
            "Vältä akun voimakasta kuormittamista lämpötilapoikkeaman aikana."
        ])

    # Vakava akun terveystilan ongelma.
    if status == "FAIL":
        # Vakava akun tila muodostetaan omaksi erilliseksi FAIL-havainnoksi
        findings.append({
            "component": "Battery",
            "severity": "FAIL",
            "title": "Akun terveystilassa havaittiin vakava ongelma",
            "observation": message,
            "possible_causes": [
                "Akun ohjain ilmoittaa vakavasta terveystilan ongelmasta",
                "Akun sisäinen suojapiiri on havainnut poikkeaman",
                "Akussa voi olla sähköinen tai lämpötilaan liittyvä ongelma"
            ],
            "recommendations": [
                "Vältä akun tarpeetonta kuormittamista",
                "Tarkista akun valmistajan ilmoittama terveystila",
                "Tarkista akun ja latausjärjestelmän toiminta",
                "Selvitä akun vaihtamisen tarve"
            ],
            "evidence": evidence
        })

        return findings

    # Akun kapasiteetissa, lämpötilassa, latauksessa tai purkautumisessa
    # havaittiin poikkeama.
    if status == "WARNING":
        # Kaikki akun poikkeavat hälytykset yhdistetään WARNING-havaintoon
        findings.append({
            "component": "Battery",
            "severity": "WARNING",
            "title": "Akun kunnossa tai toiminnassa havaittiin poikkeama",
            "observation": message,
            "possible_causes": possible_causes,
            "recommendations": recommendations,
            "evidence": evidence
        })

        return findings

    # Akun kuntotietoja ei saatu riittävästi.
    if status == "UNKNOWN":
        # Riittämättömät mittausarvot muodostavat akun UNKNOWN-havainnon
        findings.append({
            "component": "Battery",
            "severity": "UNKNOWN",
            "title": "Akun kuntoa tai toimintaa ei voitu määrittää",
            "observation": message,
            "possible_causes": [
                "Linux ei tarjoa akun kapasiteettitietoja",
                "Akun valmistaja ei ilmoita terveystietoja",
                "Akun mittausarvot ovat puutteellisia",
                "Akun ominaisuuksia ei tueta käytetyssä ajurissa",
                "Akun ajalliseen seurantaan ei saatu riittävästi näytteitä"
            ],
            "recommendations": [
                "Tarkista akun tiedot Linuxin power_supply-rajapinnasta",
                "Tarkista löytyvätkö akun kapasiteettiarvot",
                "Toista akkutesti, jos tarvittavat tiedot ovat saatavilla",
                "Tarkista akun seurantaan liittyvät mittausvaroitukset"
            ],
            "evidence": evidence
        })

    return findings

# GPU-testin tulosten analysointi
def analyze_gpu_stress(status, message, details):
    findings = []

    # Haetaan 3D-rasitustestin alkuperäinen tulos
    gpu_stress_status = details.get(
        "gpu_stress_status",
        status
    )

    gpu_stress_message = details.get(
        "gpu_stress_message",
        message
    )

    renderer = details.get("renderer")
    opengl_version = details.get("opengl_version")
    score = details.get("score")
    exit_code = details.get("exit_code")
    duration = details.get("duration_seconds")
    tool = details.get("tool")

    # Tarkistetaan että lämpötila-arvot ovat kelvollisia
    def valid_number(value):
        # Bool-arvot jätetään pois, vaikka ne periytyisivät kokonaisluvuista
        return (
            isinstance(value, (int, float))
            and not isinstance(value, bool)
            and math.isfinite(value)
        )

    # Muutetaan epäkelpo tai puuttuva renderöijätieto arvoon None
    if not isinstance(renderer, str):
        renderer = None

    # Ohjelmistopohjaisen renderöinnin tunnistus
    software_renderers = (
        "llvmpipe",
        "lavapipe",
        "softpipe",
        "software rasterizer",
        "swrast",
        "swiftshader",
        "software"
    )

    # Ohjelmistopohjainen renderöinti tunnistetaan renderer-nimen avainsanoilla
    is_software_renderer = (
        renderer is not None
        and any(
            name in renderer.lower()
            for name in software_renderers
        )
    )

    evidence = {
        "renderer": renderer,
        "opengl_version": opengl_version,
        "score": score,
        "exit_code": exit_code,
        "duration_seconds": duration,
        "tool": tool
    }

    # Varsinaisen GPU-testin tuloksen analysointi
    if gpu_stress_status == "FAIL":
        # Lisää GPU-testin epäonnistumisesta vakavan laitteistohavainnon
        findings.append({
            "component": "GPU",
            "severity": "FAIL",
            "title": "GPU-testi epäonnistui",
            "observation": gpu_stress_message,
            "possible_causes": [
                "Näytönohjaimen toiminnassa voi olla ongelma",
                "Grafiikka-ajurissa voi olla virhe",
                "GPU:n laitteistokiihdytys ei välttämättä toimi oikein"
            ],
            "recommendations": [
                "Tarkista näytönohjaimen ja ajurin toiminta",
                "Tarkista järjestelmän virheilmoitukset",
                "Toista GPU-testi ongelman selvittämisen jälkeen"
            ],
            "evidence": evidence
        })

    elif is_software_renderer:
        # Ohjelmistopohjaisen renderöinnin tulosta ei pidetä laitteistokiihdytettynä
        findings.append({
            "component": "GPU",
            "severity": "UNKNOWN",
            "title": "GPU-laitteistokiihdytystä ei käytetty",
            "observation": (
                "Grafiikka renderöitiin ohjelmistopohjaisesti. "
                "GPU:n varsinaista suorituskykyä ei voitu arvioida."
            ),
            "possible_causes": [
                "Näytönohjaimen ajuri ei ole käytössä",
                "Grafiikka renderöidään ohjelmistolla",
                "GPU:n laitteistokiihdytys ei ole käytettävissä"
            ],
            "recommendations": [
                "Tarkista näytönohjaimen ajurin asennus",
                "Tarkista OpenGL-laitteistokiihdytyksen toiminta",
                "Suorita GPU-testi uudelleen"
            ],
            "evidence": evidence
        })

    elif gpu_stress_status == "WARNING":
        # Testin keskeytyminen tai poikkeava lopetus merkitään WARNING-tasolle
        findings.append({
            "component": "GPU",
            "severity": "WARNING",
            "title": "GPU-rasitustesti poikkesi normaalista",
            "observation": gpu_stress_message,
            "possible_causes": [
                "GPU-testin suorittaminen keskeytyi poikkeavasti",
                "GPU-testin pysäyttäminen ei onnistunut normaalisti",
                "Grafiikka-ajurin tai näyttöistunnon toiminnassa voi olla ongelma"
            ],
            "recommendations": [
                "Tarkista GPU-testin alkuperäinen tuloste",
                "Tarkista grafiikka-ajurin toiminta",
                "Toista GPU-testi"
            ],
            "evidence": evidence
        })

    elif gpu_stress_status == "UNKNOWN":
        # Testin käynnistys- tai tulosongelma merkitään tuntemattomaksi
        findings.append({
            "component": "GPU",
            "severity": "UNKNOWN",
            "title": "GPU-testin tulosta ei voitu määrittää",
            "observation": gpu_stress_message,
            "possible_causes": [
                "GPU-testin käynnistäminen epäonnistui",
                "Grafiikka-ajuria tai näyttöistuntoa ei voitu käyttää",
                "Testistä ei saatu riittävästi tuloksia"
            ],
            "recommendations": [
                "Tarkista glmark2-ohjelman asennus",
                "Tarkista grafiikka-ajurin toiminta",
                "Tarkista GPU-testin virheilmoitukset"
            ],
            "evidence": evidence
        })

    # Tuntematon testitila käsitellään UNKNOWN-tilana
    elif gpu_stress_status != "PASS":
        # Tuntematon tilakoodi muotoillaan myös UNKNOWN-havainnoksi
        findings.append({
            "component": "GPU",
            "severity": "UNKNOWN",
            "title": "GPU-testin tilaa ei tunnistettu",
            "observation": gpu_stress_message,
            "possible_causes": [
                "Testin palauttama tila ei ole tunnettu"
            ],
            "recommendations": [
                "Tarkista GPU-testin tulokset ja alkuperäinen tuloste"
            ],
            "evidence": evidence
        })

    # GPU-muistitestin tulosten analysointi
    gpu_memory_test = details.get("gpu_memory_test")

    if isinstance(gpu_memory_test, dict):
        findings.extend(
            analyze_gpu_memory_test(gpu_memory_test)
        )

    # Lämpötiloja analysoidaan vain jos GPU-testi käynnistyi
    test_was_run = duration is not None

    if not test_was_run:
        # Jos testiä ei käynnistetty, lämpötilaseurantaa ei arvioida
        return findings

    # Haetaan GPU:n lämpötilaseurannan tulokset
    temperature_sensors = details.get(
        "temperature_sensors"
    ) or {}

    temperature_errors = details.get(
        "temperature_monitoring_errors"
    ) or []

    monitoring_available = (
        details.get("temperature_monitoring_available") is True
    )

    sample_count = details.get(
        "temperature_monitoring_sample_count"
    )

    # Varmistetaan tietojen oikeat tyypit
    if not isinstance(temperature_sensors, dict):
        temperature_sensors = {}

    if not isinstance(temperature_errors, list):
        temperature_errors = [str(temperature_errors)]

    critical_sensors = {}
    warning_sensors = {}
    sensors_without_limits = []
    invalid_sensors = []

    # Käydään kaikki GPU:n lämpötila-anturit läpi
    for sensor_id, sensor in temperature_sensors.items():
        # Jos anturin tieto ei ole sanakirja, se merkitään virheelliseksi
        if not isinstance(sensor, dict):
            invalid_sensors.append(sensor_id)
            continue

        # Haetaan huipputila ja anturilta ilmoitetut raja-arvot
        peak = sensor.get("max_c")
        max_limit = sensor.get("max_limit_c")
        critical_limit = sensor.get("critical_limit_c")
        emergency_limit = sensor.get("emergency_limit_c")

        # Virheellistä lämpötilalukemaa ei arvioida
        if not valid_number(peak):
            invalid_sensors.append(sensor_id)
            continue

        has_max_limit = valid_number(max_limit)
        has_critical_limit = valid_number(critical_limit)
        has_emergency_limit = valid_number(emergency_limit)

        # Tarkistetaan kriittiset ja hätälämpötilarajat
        critical_limits = [
            value
            for value in (critical_limit, emergency_limit)
            if valid_number(value)
        ]

        if (
            critical_limits
            and peak >= min(critical_limits)
        ):
            critical_sensors[sensor_id] = sensor
            continue

        # Tarkistetaan varoitusraja
        if has_max_limit and peak >= max_limit:
            warning_sensors[sensor_id] = sensor
            continue

        # Jos anturi ei ilmoita raja-arvoja,
        # lämpötilan terveystilaa ei voida arvioida
        if not (
            has_max_limit
            or has_critical_limit
            or has_emergency_limit
        ):
            sensors_without_limits.append(sensor_id)

    temperature_evidence = {
        "temperature_sensors": temperature_sensors,
        "temperature_monitoring_available": monitoring_available,
        "temperature_monitoring_sample_count": sample_count,
        "temperature_monitoring_errors": temperature_errors
    }

    # Kriittisen lämpötilarajan ylitys
    if critical_sensors:
        # Kriittisen rajan ylittäneet anturit muodostavat FAIL-havainnot
        findings.append({
            "component": "GPU",
            "severity": "FAIL",
            "title": "GPU:n kriittinen lämpötilaraja ylittyi",
            "observation": (
                "Yhden tai useamman GPU:n lämpötila-anturin "
                "ilmoittama kriittinen lämpötilaraja ylittyi."
            ),
            "possible_causes": [
                "Näytönohjaimen jäähdytyksen kapasiteetti ei riitä",
                "GPU:n tuulettimen toiminnassa voi olla ongelma",
                "Jäähdytysrivastossa voi olla pölyä",
                "Näytönohjaimen ilmanvaihto voi olla puutteellinen"
            ],
            "recommendations": [
                "Tarkista kriittisen lämpötilan ilmoittanut anturi",
                "Tarkista näytönohjaimen tuulettimien toiminta",
                "Tarkista jäähdytysrivaston puhtaus ja ilmanvaihto",
                "Vältä GPU:n voimakasta kuormittamista ennen ongelman selvittämistä"
            ],
            "evidence": {
                "critical_sensors": critical_sensors,
                **temperature_evidence
            }
        })

    # Anturin ilmoittaman varoitusrajan ylitys
    if warning_sensors:
        # Varoitusrajan ylittäneet anturit muodostavat WARNING-havainnot
        findings.append({
            "component": "GPU",
            "severity": "WARNING",
            "title": "GPU:n lämpötilan varoitusraja ylittyi",
            "observation": (
                "Yhden tai useamman GPU:n lämpötila-anturin "
                "ilmoittama varoitusraja ylittyi."
            ),
            "possible_causes": [
                "Näytönohjaimen lämpötila on noussut korkeaksi",
                "GPU:n jäähdytyksen toiminnassa voi olla puutteita",
                "GPU:n kuormitus voi olla suuri"
            ],
            "recommendations": [
                "Tarkista varoituksen ilmoittaneet lämpötila-anturit",
                "Tarkista tuulettimien ja jäähdytyksen toiminta",
                "Seuraa näytönohjaimen lämpötilojen kehittymistä"
            ],
            "evidence": {
                "warning_sensors": warning_sensors,
                **temperature_evidence
            }
        })

    # Tarkistetaan lämpötilaseurannan kattavuus
    coverage_problems = []

    if not monitoring_available or not temperature_sensors:
        coverage_problems.append(
            "GPU:n lämpötilatietoja ei saatu luettua."
        )

    if temperature_errors:
        coverage_problems.append(
            "Osa GPU:n lämpötilamittauksista epäonnistui."
        )

    if sensors_without_limits:
        coverage_problems.append(
            "Kaikille lämpötila-antureille ei ollut saatavilla "
            "arviointiin tarvittavia raja-arvoja."
        )

    if invalid_sensors:
        coverage_problems.append(
            "Osasta lämpötila-antureita saatiin virheellisiä mittausarvoja."
        )

    if coverage_problems:
        # Mittauksen puutteet yhdistetään yhdeksi UNKNOWN-havainnoksi
        findings.append({
            "component": "GPU",
            "severity": "UNKNOWN",
            "title": "GPU-lämpötilaseuranta oli puutteellinen",
            "observation": " ".join(coverage_problems),
            "possible_causes": [
                "Grafiikka-ajuri ei tarjoa kaikkia lämpötilatietoja",
                "Näytönohjaimen lämpötila-antureita ei tueta",
                "Lämpötila-anturin lukeminen epäonnistui",
                "Anturi ei ilmoittanut lämpötilan arviointiin tarvittavia raja-arvoja"
            ],
            "recommendations": [
                "Tarkista näytönohjaimen ajurin lämpötilaseurantatuki",
                "Tarkista käytettävissä olevat GPU-lämpötila-anturit",
                "Tarkista lämpötilaseurannan virheilmoitukset"
            ],
            "evidence": {
                "sensors_without_limits": sensors_without_limits,
                "invalid_sensors": invalid_sensors,
                **temperature_evidence
            }
        })

    return findings

# GPU-muistitestin tulosten analysointi
def analyze_gpu_memory_test(test_result):
    findings = []

    # GPU-muistitestin päätiedot haetaan testituloksen yläosasta
    status = test_result.get("status", "UNKNOWN")
    message = test_result.get("message", "")
    details = test_result.get("details") or {}

    # Muistitestin lisätiedot jätetään tyhjänä sanakirjana, jos ne puuttuvat
    if not isinstance(details, dict):
        details = {}

    # Kootaan mittaus- ja suoritusarvot yhdeksi havaintoihin liitettäväksi evidenssiksi
    evidence = {
        "device": details.get("device"),
        "device_index": details.get("device_index"),
        "duration_seconds": details.get("duration_seconds"),
        "error_detected": details.get("error_detected"),
        "pass_confirmed": details.get("pass_confirmed"),
        "exit_code": details.get("exit_code"),
        "planned_duration_completed": details.get(
            "planned_duration_completed"
        )
    }

    # Testi onnistui
    if status == "PASS":
        # PASS-tuloksesta ei muodosteta erillistä ongelmahavaintoa
        return findings

    # GPU-muistitestissä havaittiin virheitä
    if status == "FAIL":
        # Lisätään vakava havainto, jos muistitesti löysi virheen
        findings.append({
            "component": "GPU",
            "severity": "FAIL",
            "title": "GPU-muistitestissä havaittiin virheitä",
            "observation": message,
            "possible_causes": [
                "GPU:n muistijärjestelmässä voi olla virheitä",
                "Näytönohjaimen muistiohjaimessa tai GPU-piirissä voi olla ongelma",
                "Näytönohjaimen ylikellotus tai virheelliset asetukset voivat aiheuttaa epävakautta"
            ],
            "recommendations": [
                "Palauta mahdolliset GPU-ylikellotusasetukset oletuksiin",
                "Toista GPU-muistitesti",
                "Tarkista näytönohjaimen ajurin toiminta",
                "Selvitä jatkuvat muistivirheet tarkemmalla laitteistodiagnostiikalla"
            ],
            "evidence": evidence
        })

    # Testi keskeytyi ennen suunniteltua aikaa
    elif status == "WARNING":
        findings.append({
            "component": "GPU",
            "severity": "WARNING",
            "title": "GPU-muistitesti keskeytyi",
            "observation": message,
            "possible_causes": [
                "Testiprosessi keskeytyi ennen suunniteltua testiaikaa",
                "GPU-ajurin tai Vulkan-rajapinnan toiminnassa voi olla ongelma"
            ],
            "recommendations": [
                "Tarkista GPU-muistitestin tuloste",
                "Toista muistitesti",
                "Tarkista Vulkan-ajurin toiminta"
            ],
            "evidence": evidence
        })

    # Testin tulosta ei voitu vahvistaa
    else:
        # Muodostetaan UNKNOWN-havainto, kun tilaa ei tunnisteta luotettavasti
        findings.append({
            "component": "GPU",
            "severity": "UNKNOWN",
            "title": "GPU-muistin terveystilaa ei voitu määrittää",
            "observation": message,
            "possible_causes": [
                "Vulkan 1.1 -tuki puuttuu tai ei toimi",
                "GPU:n muistirajapinta ei tue tarvittavaa toimintoa",
                "GPU-muistitestin käynnistäminen epäonnistui",
                "Ohjelmisto- tai ajuriongelma"
            ],
            "recommendations": [
                "Tarkista Vulkan-ajurin asennus",
                "Tarkista memtest_vulkan-ohjelman toiminta",
                "Varmista että käytössä on tuettu laitteistopohjainen Vulkan-laite"
            ],
            "evidence": evidence
        })

    return findings

# Lämpötilatestin tulosten analysointi
def analyze_temperature(status, message, details):
    findings = []

    # Haetaan lämpötilatestin mittaustiedot
    sensors = details.get("sensors") or {}
    warning_sensors = details.get("warning_sensors") or []
    critical_sensors = details.get("critical_sensors") or []
    errors = details.get("errors") or []

    # Varmistetaan että tiedot ovat oikean tyyppisiä
    if not isinstance(sensors, dict):
        # Tuntematon mittausdata muutetaan tyhjäksi sanakirjaksi
        sensors = {}

    if not isinstance(warning_sensors, list):
        # Varoitusantureita ei käytetä, jos niiden muoto on virheellinen
        warning_sensors = []

    if not isinstance(critical_sensors, list):
        # Kriittisiä antureita ei käytetä, jos niiden muoto on virheellinen
        critical_sensors = []

    if not isinstance(errors, list):
        # Yksittäinen virhe muutetaan yhden alkion listaksi
        errors = [str(errors)]

    # Kerätään havaittujen antureiden mittaustiedot
    critical_evidence = {
        sensor_id: sensors[sensor_id]
        for sensor_id in critical_sensors
        if sensor_id in sensors
    }

    warning_evidence = {
        sensor_id: sensors[sensor_id]
        for sensor_id in warning_sensors
        if sensor_id in sensors
    }

    # Kriittisen lämpötilarajan ylitys
    if status == "FAIL":
        # Lisätään kriittinen havainto, kun lämpötilaraja on ylittynyt
        findings.append({
            "component": "Cooling",
            "severity": "FAIL",
            "title": "Kriittinen lämpötilaraja ylittyi",
            "observation": message,
            "possible_causes": [
                "Jäähdytyksen kapasiteetti ei riitä",
                "Tuulettimen toiminnassa voi olla ongelma",
                "Jäähdytysrivastossa voi olla pölyä tai ilmanvaihto voi olla puutteellinen",
                "Anturin mittaama komponentti on saavuttanut kriittisen lämpötilan"
            ],
            "recommendations": [
                "Tarkista kriittisen lämpötilan ilmoittanut anturi",
                "Tarkista tuulettimien ja jäähdytyksen toiminta",
                "Puhdista jäähdytysrivastot ja tarkista ilmanvaihto",
                "Toista lämpötilamittaus ongelman selvittämisen jälkeen"
            ],
            "evidence": {
                "critical_sensors": critical_evidence,
                "errors": errors
            }
        })

    # Anturin ilmoittaman varoitusrajan ylitys
    if status == "WARNING" and warning_sensors:
        # Lisätään varoitus vain, jos varmennettuja anturihavaintoja löytyy
        findings.append({
            "component": "Cooling",
            "severity": "WARNING",
            "title": "Lämpötila-anturin varoitusraja ylittyi",
            "observation": message,
            "possible_causes": [
                "Komponentin lämpötila on noussut anturin ilmoittamalle varoitustasolle",
                "Jäähdytyksen toiminnassa voi olla puutteita",
                "Komponentin kuormitus voi olla suuri"
            ],
            "recommendations": [
                "Tarkista varoituksen ilmoittaneet anturit",
                "Tarkista jäähdytyksen ja tuulettimien toiminta",
                "Seuraa lämpötilojen kehittymistä"
            ],
            "evidence": {
                "warning_sensors": warning_evidence,
                "errors": errors
            }
        })

    # Osa mittauksista epäonnistui eikä lämpötiloja voida arvioida kattavasti
    if status == "WARNING" and errors:
        # Mittauksen osittainen epäonnistuminen merkitään erikseen
        findings.append({
            "component": "Cooling",
            "severity": "UNKNOWN",
            "title": "Lämpötilamittaus jäi osittaiseksi",
            "observation": message,
            "possible_causes": [
                "Osa lämpötila-antureiden lukemisesta epäonnistui",
                "sensors-ohjelman tai anturirajapinnan toiminnassa voi olla ongelma"
            ],
            "recommendations": [
                "Tarkista lm-sensors-ohjelman toiminta",
                "Tarkista lämpötila-antureiden saatavuus",
                "Toista lämpötilatesti"
            ],
            "evidence": {
                "errors": errors,
                "sensors": sensors
            }
        })

    elif status == "WARNING" and not warning_sensors and not errors:
        # Tunnistamaton varoitus merkitään UNKNOWN-havaitoksi
        findings.append({
            "component": "Cooling",
            "severity": "UNKNOWN",
            "title": "Lämpötilatestissä havaittiin määrittelemätön varoitus",
            "observation": message,
            "possible_causes": [
                "Lämpötilatestin palauttama varoitustila ei sisältänyt tarkempaa anturitietoa",
                "Mittauksen tulokset olivat puutteelliset"
            ],
            "recommendations": [
                "Tarkista lämpötilatestin alkuperäiset tulostiedot",
                "Toista lämpötilatesti"
            ],
            "evidence": {
                "sensors": sensors,
                "errors": errors
            }
        })

    # Lämpötilatietoja tai niiden arviointiin tarvittavia rajoja ei saatu
    elif status == "UNKNOWN":
        # Lämpötilatietojen puuttuminen merkitään diagnoosiksi
        findings.append({
            "component": "Cooling",
            "severity": "UNKNOWN",
            "title": "Lämpötilojen terveystilaa ei voitu määrittää",
            "observation": message,
            "possible_causes": [
                "Lämpötila-antureita ei tunnistettu",
                "Antureiden ilmoittamia lämpötilarajoja ei ollut saatavilla",
                "Lämpötilatietojen lukeminen epäonnistui"
            ],
            "recommendations": [
                "Tarkista lm-sensors-ohjelman asennus ja toiminta",
                "Tarkista käytettävissä olevat lämpötila-anturit",
                "Varmista että antureiden raja-arvot ovat saatavilla"
            ],
            "evidence": {
                "sensors": sensors,
                "errors": errors,
                "requested_samples": details.get("requested_samples")
            }
        })

    return findings

# RAM-muistitestin tulosten analysointi
def analyze_memory_stress(status, message, details):
    findings = []

    # Jos RAM-testi epäonnistuu, muodostetaan vakava laitteistohavainto
    if status == "FAIL":
        # Lisätään RAM-virheestä muistiin liittyvä vakava diagnostinen havainto
        findings.append({
            "component": "RAM",
            "severity": "FAIL",
            "title": "RAM-muistitesti epäonnistui",
            "observation": message,
            "possible_causes": [
                "Muistimoduulin tai muistijärjestelmän toimintahäiriö",
                "Virheelliset muistin ajoitukset tai ylikellotus",
                "Muistitestin suorittamiseen liittyvä ongelma"
            ],
            "recommendations": [
                "Suorita perusteellinen MemTest86+-testi",
                "Poista mahdollinen XMP- tai muistiylikellotus",
                "Testaa muistimoduulit tarvittaessa yksitellen",
                "Tarkista muistimoduulien kiinnitys"
            ],
            "evidence": {
                "test_details": details
            }
        })

    # Ram-testin varoitus ei yksin todista muistivikaa
    elif status == "WARNING":
        # Lisätään varoitus testin keskeytymisestä tai epävakaudesta
        findings.append({
            "component": "RAM",
            "severity": "WARNING",
            "title": "RAM-testissä havaittiin poikkeama",
            "observation": message,
            "possible_causes": [
                "Testin keskeytyminen tai suoritusongelma",
                "Mahdollinen muistijärjestelmän epävakaus"
            ],
            "recommendations": [
                "Tarkista memtester-ohjelman tuloste",
                "Toista testi tai suorita MemTest86+"
            ],
            "evidence": {
                "test_details": details
            }
        })

    elif status == "UNKNOWN":
        # Lisätään UNKNOWN-havainto, jos testitulosta ei voitu vahvistaa
        findings.append({
            "component": "RAM",
            "severity": "UNKNOWN",
            "title": "RAM-testistä ei saatu luotettavaa tulosta",
            "observation": message,
            "possible_causes": [
                "Memtester-ohjelman käyttöoikeus- tai suoritusongelma"
            ],
            "recommendations": [
                "Tarkista memtester-ohjelman asennus ja käyttöoikeudet"
            ],
            "evidence": {
                "test_details": details
            }
        })

    return findings

# Smart levytestin tulosten analysointi
def analyze_smart(status, message, details):
    findings = []

    # Haetaan levyn SMART-tiedot
    device = details.get("device")
    model = details.get("model")
    passed = details.get("smart_passed")
    exit_code = details.get("smartctl_exit_code")
    critical_warning = details.get("nvme_critical_warning")

    # Tallennetaan diagnoosin perustana olevat mittaustiedot
    evidence = {
        "device": device,
        "model": model,
        "smart_passed": passed,
        "smartctl_exit_code": exit_code,
        "nvme_critical_warning": critical_warning
    }

    # Jos testi ilmoitti levyn tilan epäonnistuneeksi
    if status == "FAIL":
        # Lisätään tallennuslevyn vakava SMART-havainto
        findings.append({
            "component": "Storage",
            "severity": "FAIL",
            "title": "Tallennuslevyn SMART-tarkistus epäonnistui",
            "observation": message,
            "possible_causes": [
                "Levy on ilmoittanut heikentyneestä terveystilasta",
                "Levyn SMART-arvot ovat ylittäneet virherajoja",
                "Tallennuslaitteessa voi olla laitteistovika"
            ],
            "recommendations": [
                "Ota tärkeistä tiedoista varmuuskopio",
                "Tarkista levyn tarkemmat SMART-arvot",
                "Vältä tarpeetonta levyn kuormittamista",
                "Arvioi levyn vaihtamisen tarve"
            ],
            "evidence": evidence
        })

    # Jos testi ilmoitti varoituksia
    elif status == "WARNING":
        warnings = []

        # Tarkistetaan NVME-levyn kriittinen varoitus
        if (
            type(critical_warning) is int
            and not isinstance(critical_warning, bool)
            and critical_warning != 0
        ):
            # Lisätään kriittinen NVMe-varoitus erilliseen havaintotekstiin
            warnings.append(
                "NVMe-levy ilmoitti kriittisestä varoituksesta"
            )

        # Tarkistetaan SMART-historian virhebitit
        if isinstance(exit_code, int) and exit_code >= 0:
            # SMART-rivien ylitys bittijäljestä voidaan tunnistaa exit-koodista
            if exit_code & 32:
                warnings.append(
                    "SMART-arvo on aiemmin ylittänyt raja-arvon"
                )

            # Virhelokin varoitus voidaan tunnistaa bittijäljellä 64
            if exit_code & 64:
                warnings.append(
                    "Levyn virhelokissa on virhemerkintöjä"
                )

            # Itsetestihistorian varoitus voidaan tunnistaa bittijäljellä 128
            if exit_code & 128:
                warnings.append(
                    "Levyn itsetestihistoriassa on virhemerkintöjä"
                )

        # Käytetään alkuperäistä viestiä jos tarkempia tietoja ei löydy
        observation = (
            ". ".join(warnings)
            if warnings else message
        )

        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "Tallennuslevyn SMART-tiedoissa havaittiin varoituksia",
            "observation": observation,
            "possible_causes": [
                "Levyn aikaisemmat luku- tai kirjoitusvirheet",
                "SSD-levyn kuluminen tai muu kuntoon liittyvä varoitus",
                "Levyn aikaisemmin epäonnistunut itsetesti"
            ],
            "recommendations": [
                "Varmista tärkeiden tietojen varmuuskopiointi",
                "Tarkista SMART-arvot ja virhelokit",
                "Seuraa muuttuuko virheiden määrä",
                "Tee tarvittaessa lisädiagnostiikkaa"
            ],
            "evidence": evidence
        })

    # Jos SMART-tietoja ei saatu luettua luotettavasti
    elif status == "UNKNOWN":
        findings.append({
            "component": "Storage",
            "severity": "UNKNOWN",
            "title": "Tallennuslevyn kuntoa ei voitu määrittää",
            "observation": message,
            "possible_causes": [
                "SMART-tietojen lukemiseen ei ollut käyttöoikeuksia",
                "Levy ei tue tarvittavia SMART-komentoja",
                "Levyn tunnistaminen tai tietojen lukeminen epäonnistui"
            ],
            "recommendations": [
                "Tarkista smartmontools-ohjelman toiminta",
                "Tarkista SMART-testin käyttöoikeudet",
                "Varmista että oikea tallennuslevy on valittu"
            ],
            "evidence": evidence
        })

    # Jos SMART-testi onnistui ja terveystila on hyväksytty
    elif status == "PASS" and passed is True:
        if (
            type(critical_warning) is int
            and not isinstance(critical_warning, bool)
            and critical_warning != 0
        ):
            findings.append({
                "component": "Storage",
                "severity": "WARNING",
                "title": "SMART-tuloksen tiedoissa on ristiriita",
                "observation": (
                    "SMART-testi ilmoitti hyväksytyn tilan, mutta "
                    "NVMe-levyltä löytyi kriittinen varoitus."
                ),
                "possible_causes": [
                    "SMART-tuloksen tulkinnassa on ristiriita",
                    "NVMe-levy ilmoittaa poikkeavasta terveystilasta"
                ],
                "recommendations": [
                    "Tarkista NVMe-levyn tarkemmat SMART-tiedot",
                    "Tarkista smartctl-ohjelman alkuperäinen tuloste"
                ],
                "evidence": evidence
            })

    # Jos testituloksen tilaa ei tunnisteta
    else:
        findings.append({
            "component": "Storage",
            "severity": "UNKNOWN",
            "title": "SMART-tulosta ei voitu tulkita",
            "observation": (
                message or "SMART-testin terveystiedot ovat puutteelliset"
            ),
            "possible_causes": [
                "SMART-testin palauttamat tiedot ovat puutteelliset",
                "Testin tila ja terveystiedot eivät vastaa toisiaan"
            ],
            "recommendations": [
                "Tarkista SMART-testin alkuperäiset tulostiedot"
            ],
            "evidence": evidence
        })

    metric_findings = analyze_smart_metrics(details)

    # Poistetaan yleinen SMARt-varoitus jos tarkempi havainto löytyy
    # Säilytetään yleinen varoitus jos SMART-historiassa on erillisiä virheitä
    if status == "WARNING" and metric_findings:
        history_warning = (
            type(exit_code) is int
            and exit_code >= 0
            and bool(exit_code & (32 | 64 | 128))
        )

        if not history_warning:
            findings = [
                finding for finding in findings
                if finding["title"] != "Tallennuslevyn SMART-tiedoissa havaittiin varoituksia"
            ]

    # Estetään saman NVMe varoituksen näyttäminen kahdesti
    if any(
        finding["title"] == "SMART-tuloksen tiedoissa on ristiriita"
        for finding in findings
    ):
        metric_findings = [
            finding for finding in metric_findings
            if finding["title"] != "NVMe-levy ilmoittaa kriittisestä varoituksesta"
        ]
    findings.extend(metric_findings)

    # Palautetaan havaitut ongelmat
    return findings

# SMART-mittausarvojen tarkempi analysointi
def analyze_smart_metrics(details):
    findings = []

    # Tarkistetaan ATA-levyn sektorivirheet
    sector_values = [
        ("Uudelleensijoitetut sektorit", details.get("ata_reallocated_sectors")),
        ("Odottavat sektorit", details.get("ata_current_pending_sectors")),
        ("Korjaamattomat sektorivirheet", details.get("ata_offline_uncorrectable"))
    ]

    # Muodostetaan luettava sektorivirheluettelo vain positiivisista arvoista
    sector_issues = [
        f"{name}: {value}"
        for name, value in sector_values
        if type(value) is int and value > 0
    ]

    if sector_issues:
        # Lisätään sektorivirheistä erityinen varoitus
        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "Levyn sektorivirheissä havaittiin poikkeamia",
            "observation": ". ".join(sector_issues),
            "possible_causes": [
                "Levyn tallennusmedian kuluminen tai vaurioituminen",
                "Aikaisemmat luku- tai kirjoitusvirheet"
            ],
            "recommendations": [
                "Varmuuskopioi tärkeät tiedot",
                "Tarkista levyn SMART-arvot ja virhelokit",
                "Seuraa sektorivirheiden määrän muutoksia",
                "Harkitse levyn vaihtamista jos virheet lisääntyvät"
            ],
            "evidence": {
                "reallocated_sectors": details.get("ata_reallocated_sectors"),
                "pending_sectors": details.get("ata_current_pending_sectors"),
                "offline_uncorrectable": details.get("ata_offline_uncorrectable")
            }
        })

    # Tarkistetaan NVMe-levyn mediavirheiden määrä
    media_errors = details.get("nvme_media_errors")

    if type(media_errors) is int and media_errors > 0:
        # Lisätään NVMe-mediavirheiden varoitus
        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "NVMe-levyllä on mediavirheitä",
            "observation": (
                f"Levyn historiassa on {media_errors} mediavirhettä."
            ),
            "possible_causes": [
                "Tallennusmedian aikaisemmat virheet",
                "Mahdollinen SSD:n toimintahäiriö"
            ],
            "recommendations": [
                "Varmuuskopioi tärkeät tiedot",
                "Tarkista levyn virhelokit",
                "Seuraa lisääntyykö mediavirheiden määrä"
            ],
            "evidence": {
                "nvme_media_errors": media_errors
            }
        })

    # Tarkistetaan NVMe-SSD:n arvioitu kuluminen
    percentage_used = details.get("nvme_percentage_used")

    if type(percentage_used) is int and percentage_used >= 100:
        # Lisätään varoitus, kun SSD:n kulumisarvio on saavuttanut käyttöiän
        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "NVMe-SSD:n arvioitu käyttöikä on kulunut",
            "observation": (
                f"SSD:n ilmoittama kulumisarvio on {percentage_used} %."
            ),
            "possible_causes": [
                "SSD:n arvioitu kirjoituskestävyys on saavutettu"
            ],
            "recommendations": [
                "Varmista tärkeiden tietojen varmuuskopiointi",
                "Tarkista SSD:n muut SMART-arvot",
                "Suunnittele levyn vaihtoa tarvittaessa"
            ],
            "evidence": {
                "nvme_percentage_used": percentage_used
            }
        })

    # Tarkistetaan NVMe-levyn jäljellä oleva varakapasiteetti
    available_spare = details.get("nvme_available_spare")
    spare_threshold = details.get("nvme_available_spare_threshold")

    if (
        type(available_spare) is int
        and type(spare_threshold) is int
        and available_spare <= spare_threshold
    ):
        # Varakapasiteetin alitustesti muodostaa varoituksen, jos se on saavutettu
        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "NVMe-levyn varakapasiteetti on vähäinen",
            "observation": (
                f"Varakapasiteettia on {available_spare} %, "
                f"varoitusraja on {spare_threshold} %."
            ),
            "possible_causes": [
                "SSD:n käytettävissä oleva varakapasiteetti on vähentynyt"
            ],
            "recommendations": [
                "Varmuuskopioi tärkeät tiedot",
                "Tarkista SSD:n muut terveystiedot",
                "Arvioi SSD:n vaihtamisen tarve"
            ],
            "evidence": {
                "available_spare": available_spare,
                "spare_threshold": spare_threshold
            }
        })

    # Tarkistetaan NVMe-levyn kriittinen varoitus
    critical_warning = details.get("nvme_critical_warning")

    if type(critical_warning) is int and critical_warning != 0:
        # NVMe-kriittisen varoitusbittien lukema lisätään havaintoon
        findings.append({
            "component": "Storage",
            "severity": "WARNING",
            "title": "NVMe-levy ilmoittaa kriittisestä varoituksesta",
            "observation": (
                f"NVMe Critical Warning -arvo on {critical_warning}."
            ),
            "possible_causes": [
                "Levyn terveystiedoissa on kriittinen varoitus",
                "Mahdollinen lämpötila-, kapasiteetti- tai luotettavuusongelma"
            ],
            "recommendations": [
                "Varmuuskopioi tärkeät tiedot",
                "Tarkista NVMe-levyn tarkemmat SMART-tiedot",
                "Selvitä kriittisen varoituksen tarkempi syy"
            ],
            "evidence": {
                "nvme_critical_warning": critical_warning
            }
        })

    return findings