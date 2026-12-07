import json
import os
import platform
import stat
import subprocess
import shutil

from engine.storage_devices import get_selected_disk

def run_smart_test(device_path=None):
  # Tulokset
  result = {
    "test_id": "smart",
    "test_name": "Storage SMART Health",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # Chekataan ollaanko linuxissa
  if platform.system() != "Linux":
    result["message"] = "SMART-testi vaatii Linuxin"
    return result

  if not device_path:
    result["message"] = "SMART-testille ei valittu levyä"
    return result

  try:
    # Varmistetaan että levy on hyvä
    selected_disk = get_selected_disk(device_path)
    device_path = selected_disk["id"]

  except (ValueError, OSError, RuntimeError) as error:
    result["message"] = (
      f"SMART-testin levyvalinta epäonnistui: {error}"
    )
    return result

  try:
    # Haetaan laitteen polku ja infot
    device_path = os.path.realpath(device_path)

    # Jos laitepolku ei ala /dev/ ilmoitetaan siitä
    if not device_path.startswith("/dev/"):
      raise ValueError("Virheellinen laitepolku")

    device_info = os.stat(device_path)

    # Tarkistaa onko laite lohkolaite eli esim. kiintoly, ssd, tai usb
    if not stat.S_ISBLK(device_info.st_mode):
      raise ValueError("Kohde ei ole lohkolaite")

  # Varaudutaan OsErroriin ja ValueErroriin
  # Ilmoitetaan Jos levyä ei löydy
  except (OSError, ValueError):
    result["message"] = "Testattavaa levyä ei löytynyt"
    return result

  smartctl_path = shutil.which("smartctl")

  if smartctl_path is None:
    result["message"] = "smartctl-ohjelmaa ei löytynyt"
    return result

  try:
    # Ajetaan testi sovellus komenolla
    completed = subprocess.run(
      [smartctl_path, "--all", "--json", device_path],
      capture_output=True,
      text=True,
      timeout=60,
      check=False
    )

    # Testin lopputuloksen exit_code
    exit_code = completed.returncode

    result["details"].update({
      "device": device_path,
      "smartctl_exit_code": exit_code,
      "smartctl_stderr": (completed.stderr or "")[-4000:]
    })

    # Testin lopputuloksen data
    data = json.loads(completed.stdout)

    if not isinstance(data, dict):
      result["message"] = "SMART-tulos ei ollut kelvollinen JSON-objekti"
      return result

    # Otetaan smart_status ja testin passed tulos talteen
    smart_status = data.get("smart_status")
    if not isinstance(smart_status, dict):
      smart_status = {}
    passed = smart_status.get("passed")
    nvme_health = data.get("nvme_smart_health_information_log")
    if not isinstance(nvme_health, dict):
      nvme_health = {}
    critical_warning = nvme_health.get("critical_warning")
    ata_smart = data.get("ata_smart_attributes")
    if not isinstance(ata_smart, dict):
      ata_smart = {}
    ata_table = ata_smart.get("table")
    if not isinstance(ata_table, list):
      ata_table = []

    ata_values = {}

    for attribute in ata_table.get("table") or []:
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

    # Täydennetään testin datalla tulosten tiedot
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

    # Exit koodin bitit 8 (SMART vika) ja 16 (prefail varoitus) tarkoittavat levyvikaa ilmoitetaan niistä tulokseen
    if exit_code >= 0 and exit_code & (8 | 16):
      result["status"] = "FAIL"
      result["message"] = "Levy ilmoittaa SMART-viasta"

    # Jos testin antama passed parametri on False ilmoitetaan että testit epäonnistuivat (FAIL)
    elif passed is False:
      result["status"] = "FAIL"
      result["message"] = "SMART-terveystarkistus epäonnistui"

    # Negatiivinen exit koodi meinaa että testin prosessi keskeytyi
    # Exit koodin bittien tarkistus 1 (komentovirhe), 2 (laite ei aukea tai ei ole oikeuksia) ja 4 (SMART komento epäonnistui)
    elif exit_code < 0 or exit_code & (1 | 2 | 4):
      result["status"] = "UNKNOWN"
      result["message"] = (
        "SMART-tietoja ei saatu luettua luotettavasti"
      )

    # Tarkisteaan onko levyllä viallisia tai odottavia sektoreita
    # Jos jokin arvoista on yli 0 niin varoitetaan siitä tuloksessa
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

    # Tarkistetaan onko nvme levylle tallentunut mediavirheitä
    # Jos virheiden määrä on yli 0 niin varoitetaan siitä tuloksessa
    elif (
      isinstance(nvme_media_errors, int)
      and nvme_media_errors > 0
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-levyn historiassa havaittiin mediavirheitä"

    # Tarkistaan nvme ssd:n arvioitu kuluminen
    # Jos kulumisarvio on 100% tai enemmän niin varoitetaan siitä tuloksessa
    elif (
      isinstance(nvme_percentage_used, int)
      and nvme_percentage_used >= 100
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-SSD:n ilmoitettu kulumisarvio on vähintään 100%"

    # Tarkistaan nvme levyjen jäljellä oleva varakapasiteetti
    # Jos varakapasiteetti on saavuttanut tai alittunut varoitusrajan niin varoitetaan siitä tuloksessa
    elif (
      isinstance(nvme_available_spare, int)
      and isinstance(nvme_spare_threshold, int)
      and nvme_available_spare <= nvme_spare_threshold
    ):
      result["status"] = "WARNING"
      result["message"] = "NVME-levyn varakapasiteetti on saavuttanut varoitusrajan"

    # bitti 32 (aiemmin ylittynyt raja-arvo), 64 (virhelokimerkintä), 128 (jokin itsetestin virhe)
    elif exit_code & (32 | 64 | 128):
      result["status"] = "WARNING"
      result["message"] = "SMART-historiassa havaittiin varoituksia"

    # Jos saadaan testin NVMe terveyden tiedoista jokin kriittinen varoitus niin varoitetaan siitä tuloksessa
    elif isinstance(critical_warning, int) and critical_warning != 0:
      result["status"] = "WARNING"
      result["message"] = "NVMe-levy ilmoittaa varoituksesta"

    # Jos testi antaa tuloksissa "passed" parametrin hyväksytyksi niin ilmoitetaan että kaikki OK 
    elif passed is True:
      result["status"] = "PASS"
      result["message"] = "SMART-terveystila on hyväksytty"

    # Muulloin ilmoitetaan että terveydentilaa ei voitu määrittää
    else:
      result["status"] = "UNKNOWN"
      result["message"] = "SMART-terveystilaa ei voitu määrittää"

  # Oletetaan FileNotFoundErroria ilmoitetaan tuloksessa (Ohjelma ei löytynyt)
  except FileNotFoundError:
    result["message"] = "smartctl-ohjelmaa ei löytynyt"

  # Oletetaan TimeoutExpired erroria ilmoitetaan tuloksessa (Testi aikakatkaistiin)
  except subprocess.TimeoutExpired:
    result["message"] = "SMART-testi aikakatkaistiin"

  # Oletetaan JSONDecodeErroria ilmoitetaan tuloksessa (Testin tuloksesta ei saatu kelvollista JSONia)
  except json.JSONDecodeError:
    result["message"] = "SMART-tulos ei ollut kelvollista JSONia"

  # Palautetaan tulokset
  return result