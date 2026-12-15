# Importit
import os
import platform
import shutil
import signal
import subprocess
import time
import json
import math
import re
import threading
import psutil
from pathlib import Path

# Lukee tietokoneen antureista lämpötiloja
def read_temp():
  # Etsitään sensors ohjelma
  sensors = shutil.which("sensors")

  # Jos ohjelmaa ei löydy niin palautetaan tyhjä sanakirja
  if sensors is None:
    raise RuntimeError("lm-sensors ohjelmaa ei ole asennettu")

  # Haetaan anturien tiedot json muodossa
  completed = subprocess.run(
    [sensors, "-j"],
    capture_output=True,
    text=True,
    timeout=5,
    check=False
  )

  # Tarkistetaan onnistuiko anturitietojen lukeminen
  if completed.returncode != 0:
    raise RuntimeError(
      completed.stderr.strip()
      or "Lämpötila-antureiden lukeminen epäonnistui"
    )

  # Muutetaan JSON sanakirjaksi
  data = json.loads(completed.stdout)
  temperatures = {}

  # Käydään kaikki anturipiirit läpi
  for chip_name, features in data.items():
    if not isinstance(features, dict):
      continue

    # Piirien anturit läpi
    for feature_name, values in features.items():
      if not isinstance(values, dict):
        continue

      # Ja etsitään antureiden lämpötilat
      for field_name, value in values.items():
        if not re.fullmatch(r"temp\d+_input", field_name):
          continue

        # Hyväksytään vain numeroarvot
        if (
          isinstance(value, bool)
          or not isinstance(value, (int, float))
          or not math.isfinite(value)
        ):
          continue

        # Luodaan jokaiselle anturille tunniste
        sensor_id = (
          f"{chip_name}/{feature_name}/{field_name}"
        )

        # Pyöristetaan kahden desimaalin tarkkuudella lämpötila
        temperatures[sensor_id] = round(value, 2)

  # Palautetaan lämpötilat
  return temperatures

# Lukee prosessorin kellotaajuudet linuxin järjestelmätiedoista
def read_cpu_frequencies():
  frequencies = {}

  # CPUFreq hakemisto sisältää prosessorin taajuuspoliitiikat
  cpufreq_path = Path("/sys/devices/system/cpu/cpufreq")

  # Jos CPUFreq-tietoja ei ole, palautetaan tyhjä lista
  if not cpufreq_path.is_dir():
    return frequencies

  # Käydään läpi kaikki politiikat
  for policy_path in sorted(
    cpufreq_path.glob("policy[0-9]*")
  ):
    frequency_khz = None
    frequency_source = None

    # Yritetään ensin lukea laittestolta saatu taajuus
    for filename in (
      "cpuinfo_cur_freq",
      "scaling_cur_freq"
    ):
      try:
        frequency_khz = int(
          (policy_path / filename).read_text().strip()
        )

        if frequency_khz > 0:
          frequency_source = filename
          break

      except (OSError, ValueError):
        # Yritetään seuraavaa taajuustiedostoa
        continue

    # Ohitetaan käytäntö, jos taajuutta ei saatu luettua
    if frequency_khz is None:
      continue

    # Luetaan mihin suorittimiin käytäntö vaikuttaa
    try:
      related_cpus = (
        policy_path / "related_cpus"
      ).read_text().split()
    except OSError:
      related_cpus = []

    frequencies[policy_path.name] = {
      "cpus": related_cpus,
      "frequency_mhz": round(
        frequency_khz / 1000,
        2
      ),
      "source": frequency_source
    }

  return frequencies

# Lukee prosessorin lämpökuristuksen laskurit
def read_cpu_throttling():
  throttling = {}

  cpu_path = Path("/sys/devices/system/cpu")

  # Näitä laskureita Linux tarjoaa tuetuilla Intel-suorittimilla
  counter_names = (
    "core_throttle_count",
    "package_throttle_count",
    "core_throttle_total_time_ms",
    "package_throttle_total_time_ms"
  )

  # Käydään suorittimet läpi
  for processor_path in sorted(
    cpu_path.glob("cpu[0-9]*")
  ):
    throttle_path = (
      processor_path / "thermal_throttle"
    )

    if not throttle_path.is_dir():
      continue

    counters = {}

    # Luetaan saatavilla olevat laskurit
    for counter_name in counter_names:
      try:
        value = int(
          (throttle_path / counter_name).read_text().strip()
        )
        counters[counter_name] = value

      except (OSError,  ValueError):
        # Laskuri voi puuttua, joten jatketaan seuraavaan
        continue

    # Lisätään suoritin vain, jos siitä saatiin laskuritietoja
    if counters:
      throttling[processor_path.name] = counters

  return throttling

def run_cpu_stress_test(duration_seconds=300):
  # Alustetaan testitulokset UNKNOWN-tilaan
  result = {
    "test_id": "cpu_stress",
    "test_name": "CPU Stress Test",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # CPU-testi vaatii Linuxin
  if platform.system() != "Linux":
    result["message"] = "Testi vaatii Linuxin"
    return result

  # Tarkistetaan löytyykö stress-ng
  stress_ng = shutil.which("stress-ng")

  # Jos ohjelmaa ei löydy, testiä ei voida suorittaa
  if stress_ng is None:
    result["message"] = "stress-ng ei ole asennettu"
    return result

  # Määritetään testin kesto, työprosessien määrä ja CPU-kuorma
  duration = duration_seconds
  workers = (
    len(os.sched_getaffinity(0))
    if hasattr(os, "sched_getaffinity")
    else (os.cpu_count() or 1)
  )
  cpu_load = 100

  # Testin käynnistyskomento ja parametrit
  command = [
    stress_ng,
    "--cpu", str(workers),
    "--cpu-load", str(cpu_load),
    "--timeout", f"{duration}s",
    "--verify",
    "--metrics-brief"
  ]

  # Process muuttujan alustus ja aloitus ajan tallentaminen
  process = None
  start_time = time.monotonic()

  # Lista rasitustestin aikaisille mittauksille
  samples = []

  # Lista mittauksen aikana löytyneille virheille
  monitoring_errors = []
  temperature_monitoring_available = False

  # Luetaan lämpökuristuksen laskurit ennen testiä
  throttling_before = read_cpu_throttling()

  # Tapahtuma jolla seurantasäikeen suoritus lopetetaan
  stop_monitoring = threading.Event()

  # Alustetaan CPU:n seurantaan käytettävä säie
  monitor_thread = None

  # Seuraa cpu:n käyttöastetta ja lämpötiloja testin aikana
  def monitor_cpu():
    nonlocal temperature_monitoring_available

    psutil.cpu_percent(interval=None)

    # Jatketaan kunnes testi on päättynyt
    while not stop_monitoring.wait(2):
      # Lasketaan testiin kulunut aika
      elapsed = round(time.monotonic() - start_time, 2)

      # Haetaan cpu:n käyttöaste
      cpu_usage = psutil.cpu_percent(interval=None)

      # Luetaan prosessorin kellotaajuudet
      cpu_frequencies = read_cpu_frequencies()

      try:
        # Luetaan lämpötilat
        temperatures = read_temp()

        if temperatures:
          temperature_monitoring_available = True

      except(
        OSError,
        ValueError,
        RuntimeError,
        subprocess.TimeoutExpired
      ) as error:
        # Jos mittaus epäonnistuu, jatketaan testiä ilman lämpötilatietoja
        temperatures = {}

        # Tallennetaan virhe
        if str(error) not in monitoring_errors:
          monitoring_errors.append(str(error))

      # Tallennetaan mittaus ja siihen kulunut aika
      samples.append({
        "elapsed_seconds": elapsed,
        "cpu_usage_percent": round(cpu_usage, 2),
        "cpu_frequency": cpu_frequencies,
        "temperature_c": temperatures
      })

  try:
    # Käynnistetään stress-ng
    process = subprocess.Popen(
      command,
      stdout=subprocess.PIPE,
      stderr=subprocess.PIPE,
      text=True,
      start_new_session=True
    )

    # Käynnistetään lämpötilojen ja CPU-käyttöasteen seuranta
    monitor_thread = threading.Thread(
      target=monitor_cpu,
      daemon=True
    )

    # Aloitetaan mittausten kerääminen testin rinnalla
    monitor_thread.start()

    # Odotetaan testin valmistumista ja tallennetaan ohjelman tulosteet
    stdout, stderr = process.communicate(timeout=duration + 30)

    # Testiin kulunut aika
    elapsed = round(time.monotonic() - start_time, 2)

    # Tuloksen tiedot osio
    result["details"] = {
      "duration_seconds": elapsed,
      "timeout": False,
      "workers": workers,
      "target_cpu_load_percent": cpu_load,
      "exit_code": process.returncode,
      "output": (stdout + "\n" + stderr)[-3000:]
    }

    # Tuloksen tila päätellään stress-ng:n paluuarvosta
    if process.returncode == 0:
      result["status"] = "PASS"
      result["message"] = (
        "CPU-rasitustesti valmistui ilman "
        "stress-ng:n ilmoittamia virheitä."
      )

    # Paluuarvo 2 tarkoittaa että kuormitustyö epäonnistui
    elif process.returncode == 2:
      result["status"] = "FAIL"
      result["message"] = (
        "stress-ng ilmoitti kuormitustyöprosessin "
        "epäonnistumisesta."
      )

    # Paluuarvot 3–7 kertovat poikkeavasta testin suorituksesta
    elif process.returncode in (3, 4, 5, 6, 7):
      result["status"] = "WARNING"
      result["message"] = (
        f"stress-ng ei suorittanut testiä normaalisti "
        f"(paluuarvo {process.returncode}). "
        "Tarkista testin tuloste."
      )

    # Muulloin annetaan tilaksi UNKNOWN ja ilmoitetaan ettei tulosta voitu määrittää
    else:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "CPU-rasitustestin tulosta ei voitu "
        "määrittää luotettavasti."
      )

  except subprocess.TimeoutExpired:
    # Pysäytetään testi, jos se ylittää aikarajan
    try:
      os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
      pass

    stdout, stderr = process.communicate()

    # Ilmoitetaan tulokseen että testissä meni liian pitkään
    result["status"] = "WARNING"
    result["message"] = "CPU-testi ylitti aikarajan"

    # Päivitetään tiedot
    result["details"].update({
      "duration_seconds": round(time.monotonic() - start_time, 2),
      "exit_code": process.returncode,
      "output": (stdout + "\n" + stderr)[-3000:],
      "timeout": True
    })

  # Käynnistysvirhe lisätään tuloksen viestiksi
  except OSError as error:
    result["message"] = f"CPU-testin käynnistys epäonnistui: {error}"

  finally:
    # Ilmoitetaan seurantasäikeelle että testi on päättynyt
    stop_monitoring.set()

    # Odotetaan että lämpötilaseuranta päättyy
    if monitor_thread is not None:
      monitor_thread.join(timeout=7)

    # Luetaan lämpökuristuksen laskurit testin jälkeen vertailua varten
    throttling_after = read_cpu_throttling()

    throttling_changes = {}
    thermal_throttling_available = False

    # Verrataan ennen testiä ja sen jälkeen saatuja laskureita
    for processor, after_counters in throttling_after.items():
      before_counters = throttling_before.get(
        processor,
        {}
      )

      # Verrataan vain laskureita, jotka löytyivät molemmissa mittauksissa
      comparable_counters = (
        set(before_counters.keys()) &
        set(after_counters.keys())
      )

      if comparable_counters:
        thermal_throttling_available = True

      changes = {}

      for counter_name in comparable_counters:
        difference = (
          after_counters[counter_name]
          - before_counters[counter_name]
        )

        if difference > 0:
          changes[counter_name] = difference

      if changes:
        throttling_changes[processor] = changes

    # Tarkistetaan havaittiinko uusia lämpökuristustapahtumia
    thermal_throttling_detected = any(
      difference > 0
      for processor_changes in throttling_changes.values()
      for difference in processor_changes.values()
    )

    # Kerätään kaikki CPU-käyttöasteet testin ajalta
    cpu_values = [
      sample["cpu_usage_percent"]
      for sample in samples
      if sample["elapsed_seconds"] >= 1
    ]

    sensors_data = {}

    # Käydään testin aikana kerätyt lämpötilamittaukset läpi
    for sample in samples:
      # Erotellaan jokaisen anturin lämpötilat omiin listoihinsa
      for sensor_id, temperature in sample[
        "temperature_c"
      ].items():
        if sensor_id not in sensors_data:
          sensors_data[sensor_id] = []

        sensors_data[sensor_id].append(temperature)

    # Kerätään kellotaajuudet CPUFreq-käytäntöjen mukaan
    frequency_data = {}

    for sample in samples:
      for policy, data in sample["cpu_frequency"].items():
        if policy not in frequency_data:
          frequency_data[policy] = []

        frequency_data[policy].append(
          data["frequency_mhz"]
        )

    frequency_summary = {}

    # Lasketaan jokaisen politiikan taajuustilastot
    for policy, values in frequency_data.items():
      frequency_summary[policy] = {
        "min_mhz": min(values),
        "max_mhz": max(values),
        "average_mhz": round(
          sum(values) / len(values),
          2
        ),
        "sample_count": len(values)
      }

    temperature_summary = {}

    # Muodostetaan jokaiselle anturille lämpötilayhteenveto
    for sensor_id, values in sensors_data.items():
      # Tallennetaan ensimmäinen, viimeinen, pienin, suurin ja keskimääräinen lämpötila
      temperature_summary[sensor_id] = {
        "start_c": values[0],
        "end_c": values[-1],
        "min_c": min(values),
        "max_c": max(values),
        "average_c": round(
          sum(values) / len(values),
          2
        ),
        "sample_count": len(values)
      }

    # Lisätään mittaustulokset testin tarkempiin tietoihin
    result["details"].update({
      "cpu_average_percent": (
        round(sum(cpu_values) / len(cpu_values), 2)
        if cpu_values else None
      ),
      "temperature_monitoring_available": (
        temperature_monitoring_available
      ),
      "cpu_max_percent": (
        max(cpu_values) if cpu_values else None
      ),
      "temperature_sensors": temperature_summary,
      "monitoring_samples": samples,
      "monitoring_errors": monitoring_errors,
      "cpu_frequency_monitoring_available": bool(
        frequency_summary
      ),
      "cpu_frequency_summary_mhz": frequency_summary,
      "thermal_throttling_counters_available": thermal_throttling_available,
      "thermal_throttling_detected_during_test": thermal_throttling_detected,
      "thermal_throttling_changes": throttling_changes
    })

  # Palautetaan testin tulokset ja mittaustiedot
  return result