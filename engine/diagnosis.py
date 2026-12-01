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
        status = result.get("stauts", "UNKNOWN")
        message = result.get("message", "")
        details = result.get("details") or {}

        if not isinstance(details, dict):
            details = {}

        # Tarkistetaan cpu rasitustestin tulokset
        if test_id == "cpu_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_cpu_stress(status, message, details)
            )

        elif test_id == "memory_stress":
            analyzed_tests += 1
            findings.extend(
                analyze_memory_stress(status, message, details)
            )

        if analyzed_tests == 0:
            return {
                "run_id": test_run.get("run_id"),
                "status": "UNKNOWN",
                "summary": (
                    "Testikerta ei sisältänyt diagnoosimoottorin "
                    "tukemia CPU- tai RAM- rasitustestejä."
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
        "findigs": findings
    }

# cpu rasitustestin tulosten tarkistus
def analyze_cpu_stress(status, message, details):
    findings = []
    analyzed_tests = 0

    # Haetaan mittaustiedot
    exit_code = details.get("exit_code")
    cpu_average = details.get("cpu_average_percent")
    temperature_sensors = details.get("temperature_sensors") or {}
    monitoring_errors = details.get("monitoring_errors") or []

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

    if monitoring_errors:
         findings.append({
              "component": "Cooling",
              "severity": "UNKNOWN",
              "title": "CPU-testin aikainen mittaus oli puutteellinen",
              "observation": "Kaikkia lämpötilamittauksia ei saatu luettua",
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

    # Tallennetaan lämpötilat taustatiedoiksi
    for finding in findings:
         if finding["component"] == "CPU":
              finding["evidence"]["temperature_sensors"] = (
                   temperature_sensors
              )

    return findings

def analyze_memory_stress(status, message, details):
    findigs = []

    #  Jos ram testi epäonnistuu
    if status == "FAIL":
        findigs.append({
             "component": "RAM",
             "severity": "FAIL",
             "title": "RAM-muistitesti epäonnistui",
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
        findigs.append({
             "component": "RAM",
             "severity": "WARNING",
             "title": "RAM-testissä havaittiin poikkeama",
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
        findigs.append({
             "component": "RAM",
             "severity": "UNKNOWN",
             "title": "RAM-testistä ei saatu luotettavaa tulosta",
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


    return findigs
    
         

    

    

    

