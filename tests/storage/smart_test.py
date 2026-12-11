# Importit
import json
import os
import platform
import stat
import subprocess
import shutil

from engine.storage_devices import get_selected_disk

def run_smart_test(device_path=None):
  # Alustetaan testitulokset UNKNOWN-tilaan
  result = {
    "test_id": "smart",
    "test_name": "Storage SMART Health",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # SMART-testi vaatii Linuxin
  if platform.system() != "Linux":
    result["message"] = "SMART-testi vaatii Linuxin"
    return result

  # Levy täytyy valita ennen SMART-testin suorittamista
  if not device_path:
    result["message"] = "SMART-testille ei valittu levyä"
    return result

  try:
    # Varmistetaan että valittu levy löytyy sallituilta levyiltä
    selected_disk = get_selected_disk(device_path)
    device_path = selected_disk["id"]

  except (ValueError, OSError, RuntimeError) as error:
    result["message"] = (
      f"SMART-testin levyvalinta epäonnistui: {error}"
    )
    return result

  try:
    # Selvitetään levyn oikea polku
    device_path = os.path.realpath(device_path)

    # Varmistetaan että polku osoittaa /dev-hakemistoon
    if not device_path.startswith("/dev/"):
      raise ValueError("Virheellinen laitepolku")

    device_info = os.stat(device_path)

    # Tarkistetaan että kohde on levy tai muu lohkolaite
    if not stat.S_ISBLK(device_info.st_mode):
      raise ValueError("Kohde ei ole lohkolaite")

  # Ilmoitetaan jos laitetta ei löydy tai sen polku on virheellinen
  except (OSError, ValueError):
    result["message"] = "Testattavaa levyä ei löytynyt"
    return result

  # Etsitään smartctl-ohjelma ennen testin käynnistämistä
  smartctl_path = shutil.which("smartctl")

  if smartctl_path is None:
    result["message"] = "smartctl-ohjelmaa ei löytynyt"
    return result

  try:
    # Haetaan levyn SMART-tiedot JSON-muodossa
    completed = subprocess.run(
      [smartctl_path, "--all", "--json", device_path],
      capture_output=True,
      text=True,
      timeout=60,
      check=False
    )

    # Tallennetaan ohjelman paluuarvo
    exit_code = completed.returncode

    result["details"].update({
      "device": device_path,
      "smartctl_exit_code": exit_code,
      "smartctl_stderr": (completed.stderr or "")[-4000:]
    })

    # Muutetaan SMART-ohjelman JSON-tuloste käsiteltäväksi dataksi
    data = json.loads(completed.stdout)

    # Tuloksen täytyy olla sanakirja ennen tarkempien tietojen lukemista
    if not isinstance(data, dict):
      result["message"] = "SMART-tulos ei ollut kelvollinen JSON-objekti"
      return result

    # Haetaan SMART-terveystila ja NVMe-tiedot tuloksesta
    smart_status = data.get("smart_status")
    # Varmistetaan että SMART-terveystila on sanakirjassa
    if not isinstance(smart_status, dict):
      smart_status = {}
    passed = smart_status.get("passed")
    nvme_health = data.get("nvme_smart_health_information_log")
    # NVMe-tiedot eivät ole saatavilla kaikilla levyillä
    if not isinstance(nvme_health, dict):
      nvme_health = {}
    critical_warning = nvme_health.get("critical_warning")
    ata_smart = data.get("ata_smart_attributes")
    # ATA-levyjen SMART-arvot luetaan omasta taulukostaan
    if not isinstance(ata_smart, dict):
      ata_smart = {}
    ata_table = ata_smart.get("table")
    if not isinstance(ata_table, list):
      ata_table = []

    ata_values = {}

    # Poimitaan levyn ATA-ominaisuuksien raakadata
    for attribute in ata_table:
      if not isinstance(attribute, dict):
        continue

      raw = attribute.get("raw") or {}

      if isinstance(raw, dict):
        ata_values[attribute.get("id")] = raw.get("value")

    reallocated_sectors = ata_values.get(5)
    pending_sectors = ata_values.get(197)
    offline_uncorrectable = ata_values.get(198)

    nvme_percentage_used = nvme_health.get("percentage_used")
    nvme_media_errors = nvme_health.get("media_errors")
    nvme_available_spare = nvme_health.get("available_spare")
    nvme_spare_threshold = nvme_health.get("available_spare_threshold")

    # Tallennetaan levyn perustiedot ja SMART-arvot testitulokseen
    result["details"] = ({
      "device": device_path,
      "model": data.get("model_name"),
      "serial_number": data.get("serial_number"),
      "smart_passed": passed,
      "nvme_critical_warning": critical_warning,
      "smartctl_exit_code": exit_code,
      "ata_reallocated_sectors": reallocated_sectors,
      "ata_current_pending_sectors": pending_sectors,
      "ata_offline_uncorrectable": offline_uncorrectable,
      "nvme_percentage_used": nvme_percentage_used,
      "nvme_media_errors": nvme_media_errors,
      "nvme_available_spare": nvme_available_spare,
      "nvme_available_spare_threshold": nvme_spare_threshold
    })

    # Paluuarvon bitit 8 ja 16 kertovat vakavasta SMART-viasta
    if exit_code >= 0 and exit_code & (8 | 16):
      result["status"] = "FAIL"
      result["message"] = "Levy ilmoittaa SMART-viasta"

    # SMART-testin hylkäämä terveystila merkitään FAIL-tilaksi
    elif passed is False:
      result["status"] = "FAIL"
      result["message"] = "SMART-terveystarkistus epäonnistui"

    # Negatiivinen paluuarvo kertoo prosessin keskeytymisestä
    # Bitit 1, 2 ja 4 kertovat SMART-komennon suoritusongelmista
    elif exit_code < 0 or exit_code & (1 | 2 | 4):
      result["status"] = "UNKNOWN"
      result["message"] = (
        "SMART-tietoja ei saatu luettua luotettavasti"
      )

    # Tarkistetaan onko levyllä virheellisiä tai odottavia sektoreita
    # Positiivinen arvo mistä tahansa näistä merkitsee varoitusta
    elif any(
      isinstance(value, int) and not isinstance(value, bool) and value > 0
      for value in (
        reallocated_sectors,
        pending_sectors,
        offline_uncorrectable
      )
    ):
      result["status"] = "WARNING"
      result["message"] = "Levyn SMART-arvoissa havaittiin sektorivirheitä"

    # Tarkistetaan onko NVMe-levylle tallentunut mediavirheitä
    # Positiivinen virhemäärä merkitsee varoitusta
    elif (
      isinstance(nvme_media_errors, int)
      and nvme_media_errors > 0
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-levyn historiassa havaittiin mediavirheitä"

    # Tarkistetaan NVMe-SSD:n arvioitu kuluminen
    # Jos kulumisarvio on vähintään 100 %, lisätään varoitus
    elif (
      isinstance(nvme_percentage_used, int)
      and nvme_percentage_used >= 100
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-SSD:n ilmoitettu kulumisarvio on vähintään 100%"

    # Tarkistetaan NVMe-levyn jäljellä oleva varakapasiteetti
    # Varoitus lisätään, jos varakapasiteetti on saavuttanut raja-arvon
    elif (
      isinstance(nvme_available_spare, int)
      and isinstance(nvme_spare_threshold, int)
      and nvme_available_spare <= nvme_spare_threshold
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-levyn varakapasiteetti on saavuttanut varoitusrajan"

    # Bitit 32, 64 ja 128 kertovat SMART-historiaan tallennetuista varoituksista
    elif exit_code & (32 | 64 | 128):
      result["status"] = "WARNING"
      result["message"] = "SMART-historiassa havaittiin varoituksia"

    # Tarkistetaan ilmoittiko NVMe-levy kriittisestä varoituksesta
    elif isinstance(critical_warning, int) and critical_warning != 0:
      result["status"] = "WARNING"
      result["message"] = "NVMe-levy ilmoittaa varoituksesta"

    # Hyväksytty SMART-terveystila merkitään PASS-tilaksi
    elif passed is True:
      result["status"] = "PASS"
      result["message"] = "SMART-terveystila on hyväksytty"

    # Jos tulos ei vastaa muuta tilaa, terveystilaa ei pystytä määrittämään
    else:
      result["status"] = "UNKNOWN"
      result["message"] = "SMART-terveystilaa ei voitu määrittää"

  # Jos smartctl-ohjelma puuttuu, lisätään siitä ilmoitus
  except FileNotFoundError:
    result["message"] = "smartctl-ohjelmaa ei löytynyt"

  # Aikarajan ylittyessä palautetaan aikakatkaisusta ilmoitus
  except subprocess.TimeoutExpired:
    result["message"] = "SMART-testi aikakatkaistiin"

  # Virheellinen JSON-tulos ilmoitetaan käyttäjälle
  except json.JSONDecodeError:
    result["message"] = "SMART-tulos ei ollut kelvollista JSONia"

  # Palautetaan tulokset
  return result