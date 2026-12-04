# Testitulosten analysointi
def analyze_test_run(test_run):
    # Haetaan testikerran tulokset
    results = test_run.get("results", [])

    if not isinstance(results, list):
        raise ValueError("Testitulokset eivät ole lista")

    # Lista havaituista ongelmista ja toimenpiteistä
    findings = []
    analyzed_tests = 0

    for result in results:
        if not isinstance(result, dict):
            continue

        test_id = result.get("test_id")
        status = result.get("status", "UNKNOWN")
        message = result.get("message", "")
        details = result.get("details") or {}

        if not isinstance(details, dict):
            details = {}

        # Jos testi on cpu rasitustesti niin tarkistetaan se
        if test_id == "cpu_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_cpu_stress(status, message, details)
            )

        # Jos testi on muistin rasitustesti niin tarkistetaan se
        elif test_id == "memory_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_memory_stress(status, message, details)
            )

        # Jos testi on smart levytesti niin tarkistetaan se
        elif test_id in ("smart", "storage_smart"):
            analyzed_tests += 1
            smart_findings = analyze_smart(
                status, message, details
            )

            device = details.get("device")

            for finding in smart_findings:
                if device:
                    finding["title"] = (
                        f'{finding["title"]} ({device})'
                    )

            findings.extend(smart_findings)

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

    # Tehdään yhteenveto havaintojen perusteella
    if any(item["severity"] == "FAIL" for item in findings):
        diagnosis_status = "FAIL"

    elif any(item["severity"] == "WARNING" for item in findings):
        diagnosis_status = "WARNING"

    elif any(item["severity"] == "UNKNOWN" for item in findings):
        diagnosis_status = "UNKNOWN"

    else:
        diagnosis_status = "NO_FINDINGS"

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
    temperature_sensors = details.get("temperature_sensors") or {}
    monitoring_errors = details.get("monitoring_errors") or []
    temperature_monitoring_available = details.get(
        "temperature_monitoring_available",
        False
    )

    # Haetaan cpu:n kellotaajuuden mittaustiedot
    cpu_frequency_summary = details.get("cpu_frequency_summary_mhz") or {}
    cpu_frequency_monitoring_available = details.get("cpu_frequency_monitoring_available") is True

    # Haetaan lämpökuristuksen mittaustiedot
    thermal_throttling_counters_available = details.get("thermal_throttling_counters_available") is True
    thermal_throttling_detected = details.get("thermal_throttling_detected_during_test") is True
    thermal_throttling_changes = details.get("thermal_throttling_changes") or {}

    # Tarkistetaan suoritettiinko varsinainen rasitustesti
    test_was_run = details.get("duration_seconds") is not None

    # Varmistetaan että mittaustiedot ovat oikean tyyppisiä
    if not isinstance(cpu_frequency_summary, dict):
        cpu_frequency_summary = {}

    if not isinstance(thermal_throttling_changes, dict):
        thermal_throttling_changes = {}

    # Jos stress ng ilmoitti kuormitustyöprosessin epäonnistumisesta
    if status == "FAIL":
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
        if finding["component"] == "CPU":
            finding["evidence"]["temperature_sensors"] = (
                temperature_sensors
            )
            finding["evidence"]["cpu_frequency_summary_mhz"] = (
                cpu_frequency_summary
            )
            finding["evidence"]["thermal_throttling_detected"] = (
                thermal_throttling_detected
            )
            finding["evidence"]["thermal_throttling_changes"] = (
                thermal_throttling_changes
            )

    return findings

def analyze_memory_stress(status, message, details):
    findings = []

    #  Jos ram testi epäonnistuu
    if status == "FAIL":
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
            isinstance(critical_warning, int)
            and not isinstance(critical_warning, bool)
            and critical_warning != 0
        ):
            warnings.append(
                "NVMe-levy ilmoitti kriittisestä varoituksesta"
            )

        # Tarkistetaan SMART-historian virhebitit
        if isinstance(exit_code, int) and exit_code >= 0:
            if exit_code & 32:
                warnings.append(
                    "SMART-arvo on aiemmin ylittänyt raja-arvon"
                )

            if exit_code & 64:
                warnings.append(
                    "Levyn virhelokissa on virhemerkintöjä"
                )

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
            isinstance(critical_warning, int)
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

    sector_issues = [
        f"{name}: {value}"
        for name, value in sector_values
        if type(value) is int and value > 0
    ]

    if sector_issues:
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