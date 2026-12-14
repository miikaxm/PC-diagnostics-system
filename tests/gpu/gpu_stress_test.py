# Importit
import os
import platform
import re
import shutil
import signal
import subprocess
import time
import csv
import threading
from pathlib import Path


# GPU-muistin virhetestaus Vulkan-rajapinnalla
def run_gpu_memory_test():
  # Testin asetukset
  test_duration_seconds = 360
  startup_timeout_seconds = 40
  shutdown_timeout_seconds = 15

  # Testitulokset aloitetaan UNKNOWN-tilasta
  result = {
    "status": "UNKNOWN",
    "message": "",
    "details": {
      "available": False,
      "tool": "memtest_vulkan",
      "duration_limit_seconds": test_duration_seconds,
      "duration_seconds": None,
      "planned_duration_completed": False,
      "device": None,
      "device_index": None,
      "available_devices": [],
      "error_detected": False,
      "pass_confirmed": False,
      "exit_code": None,
      "stop_signal": None,
      "output": ""
    }
  }

  # GPU-muistitesti vaatii Linuxin
  if platform.system() != "Linux":
    result["message"] = (
      "GPU-muistitesti vaatii Linuxin"
    )
    return result

  # Etsitään memtest_vulkan-ohjelma
  memtest_vulkan = shutil.which("memtest_vulkan")

  # Tarkistetaan myös projektin oma tools-kansio
  if memtest_vulkan is None:
    local_tool = (
      Path(__file__).resolve().parents[2]
      / "tools"
      / "memtest_vulkan"
    )

    if (
      local_tool.is_file()
      and os.access(local_tool, os.X_OK)
    ):
      memtest_vulkan = str(local_tool)

  # Jos ohjelmaa ei löydy, testiä ei voida suorittaa
  if memtest_vulkan is None:
    result["message"] = (
      "memtest_vulkan-ohjelmaa ei löytynyt"
    )
    return result

  result["details"]["available"] = True
  result["details"]["tool_path"] = memtest_vulkan

  process = None
  reader_thread = None
  # Säilytetään ohjelman tuloste riveittäin lukemisen aikana
  output_lines = []

  # Aikoja käytetään käynnistyksen ja testin keston seurantaan
  started = time.monotonic()
  test_started = None

  # Talletetaan valittu laite ja testituloksen tarkistustiedot
  selected_device = None
  selected_index = None
  available_devices = []

  selection_handled = False
  planned_duration_completed = False
  error_detected = False
  stop_signal = None

  software_renderers = (
    "llvmpipe",
    "lavapipe",
    "softpipe",
    "swrast",
    "swiftshader",
    "software"
  )

  try:
    # Käynnistetään GPU-muistitesti
    process = subprocess.Popen(
      [memtest_vulkan],
      stdin=subprocess.PIPE,
      stdout=subprocess.PIPE,
      stderr=subprocess.STDOUT,
      text=True,
      errors="replace",
      bufsize=1,
      start_new_session=True
    )

    # Luetaan tulostetta jatkuvasti, ettei tulostepuskuri täyty
    def read_output():
      try:
        # Luetaan tulostetta sitä mukaa kun ohjelma sitä kirjoittaa
        for line in process.stdout:
          output_lines.append(line)

      except (OSError, ValueError):
        pass

    reader_thread = threading.Thread(
      target=read_output,
      daemon=True
    )
    reader_thread.start()

    # Odotetaan laitteen valintaa ja testin käynnistymistä
    while process.poll() is None:
      output = "".join(output_lines)
      current_time = time.monotonic()

      # Kerätään Vulkanin tunnistamat laitteet
      device_matches = re.findall(
        r"(?m)^\s*(\d+):\s+Bus=.*$",
        output
      )

      available_devices = list(dict.fromkeys(
        device_matches
      ))

      # Valitaan ensimmäinen laitteistopohjainen GPU
      if (
        not selection_handled
        and "Override index to test:" in output
      ):
        device_lines = re.findall(
          r"(?m)^\s*(\d+):\s+Bus=.*$",
          output
        )

        hardware_devices = [
          (index, line)
          for index, line in re.findall(
            r"(?m)^\s*(\d+):\s+(Bus=.*)$",
            output
          )
          if not any(
            name in line.lower()
            for name in software_renderers
          )
        ]

        # Valitaan ensimmäinen GPU, joka ei ole ohjelmistopohjainen
        if hardware_devices:
          selected_index = hardware_devices[0][0]

        elif device_lines:
          selected_index = device_lines[0]

        # Lähetetään valitun GPU:n numero
        if selected_index is not None:
          try:
            process.stdin.write(
              f"{selected_index}\n"
            )
            process.stdin.flush()

          except (OSError, ValueError):
            pass

        if process.stdin and not process.stdin.closed:
          process.stdin.close()

        selection_handled = True

      # Jos valintapyyntöä ei tule, käytetään ohjelman oletusvalintaa
      elif (
        not selection_handled
        and current_time - started >= 15
      ):
        if process.stdin and not process.stdin.closed:
          process.stdin.close()

        selection_handled = True

      # Tunnistetaan käynnissä oleva GPU-muistitesti
      selected_match = re.search(
        r"(?mi)^\s*(?:Testing\s+|"
        r"Standard\s+\d+-minute test of\s+)"
        r"(\d+):\s+Bus=.*$",
        output
      )

      if selected_match and test_started is None:
        # Tallennetaan testin aloitusaika ja Vulkanin valitsema laite
        test_started = time.monotonic()

        selected_index = selected_match.group(1)
        selected_device = selected_match.group(0).strip()

        # Ohjelmistopohjaista Vulkan-laitetta ei hyväksytä GPU-testiksi
        if any(
          name in selected_device.lower()
          for name in software_renderers
        ):
          break

      # Tarkistetaan havaittiinko muistivirheitä
      if re.search(
        r"Error found\.",
        output,
        re.IGNORECASE
      ):
        # Muistivirheestä saadaan tieto jo ennen testin suunniteltua loppua
        error_detected = True
        break

      # Tarkistetaan onko testaus käynnistynyt
      if test_started is not None:
        elapsed = current_time - test_started

        # Lopetetaan seuranta kun testiaika on täynnä
        if elapsed >= test_duration_seconds:
          planned_duration_completed = True
          break

      # Jos testaus ei käynnisty määräajassa, lopetetaan
      elif current_time - started >= startup_timeout_seconds:
        break

      time.sleep(0.1)

    # Pyydetään ohjelmaa lopettamaan hallitusti
    if process.poll() is None:
      stop_signal = "SIGINT"

      try:
        os.killpg(process.pid, signal.SIGINT)
      except ProcessLookupError:
        pass

      try:
        process.wait(
          timeout=shutdown_timeout_seconds
        )

      except subprocess.TimeoutExpired:
        stop_signal = "SIGTERM"

        try:
          os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
          pass

        try:
          process.wait(timeout=5)

        except subprocess.TimeoutExpired:
          stop_signal = "SIGKILL"

          try:
            os.killpg(process.pid, signal.SIGKILL)
          except ProcessLookupError:
            pass

          process.wait()

    # Odotetaan että kaikki tulosteet on luettu
    if reader_thread is not None:
      reader_thread.join(timeout=3)

    output = "".join(output_lines)

    # Etsitään tulosteesta muistivirhe, hyväksytty tulos ja Vulkan-virheet
    error_detected = bool(
      re.search(
        r"Error found\.",
        output,
        re.IGNORECASE
      )
    )

    pass_confirmed = bool(
      re.search(
        r"no any errors,\s*testing PASSed",
        output,
        re.IGNORECASE
      )
    )

    runtime_error = bool(
      re.search(
        r"Runtime error:|early exit during init:|"
        r"ERROR_DEVICE_LOST|ERROR_INCOMPATIBLE_DRIVER|"
        r"ERROR_INITIALIZATION_FAILED|"
        r"Failed determining memory budget|"
        r"lacks support for",
        output,
        re.IGNORECASE
      )
    )

    duration = (
      round(time.monotonic() - test_started, 2)
      if test_started is not None
      else round(time.monotonic() - started, 2)
    )

    # Tallennetaan testin kesto, laite, tulos ja lyhennetty tuloste
    result["details"].update({
      "duration_seconds": duration,
      "planned_duration_completed": planned_duration_completed,
      "device": selected_device,
      "device_index": selected_index,
      "available_devices": available_devices,
      "error_detected": error_detected,
      "pass_confirmed": pass_confirmed,
      "exit_code": process.returncode,
      "stop_signal": stop_signal,
      "output": output[-30000:]
    })

    # Varsinainen GPU-muistivirhe
    if error_detected:
      result["status"] = "FAIL"
      result["message"] = (
        "GPU-muistitestissä havaittiin muistivirheitä"
      )

    # Ohjelmistopohjainen Vulkan-laite
    elif (
      selected_device is not None
      and any(
        name in selected_device.lower()
        for name in software_renderers
      )
    ):
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Vulkan valitsi ohjelmistopohjaisen laitteen. "
        "GPU-muistia ei voitu testata."
      )

    # Vulkanin alustuksen tai muistivarauksen virhe
    elif runtime_error:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "GPU-muistitesti ei voinut käyttää laitteen "
        "Vulkan-muistirajapintaa"
      )

    # Testi valmistui ja ohjelma vahvisti virheettömän tuloksen
    elif (
      planned_duration_completed
      and pass_confirmed
      and selected_device is not None
      and process.returncode in (0, -signal.SIGINT)
    ):
      result["status"] = "PASS"
      result["message"] = (
        "GPU-muistitesti suoritettiin suunnitellun ajan "
        "ilman havaittuja muistivirheitä"
      )

    # Testistä ei saatu vahvistettua onnistunutta tulosta
    elif test_started is None:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "GPU-muistitestiä ei saatu käynnistettyä "
        "tai Vulkan-laitetta ei tunnistettu"
      )

    elif not planned_duration_completed:
      result["status"] = "WARNING"
      result["message"] = (
        "GPU-muistitesti päättyi ennen suunnitellun "
        "testiajan täyttymistä"
      )

    else:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "GPU-muistitestin valmistumista ei voitu "
        "vahvistaa tulosteesta"
      )

  except KeyboardInterrupt:
    # Pysäytetään testi, jos käyttäjä keskeyttää sen
    if process is not None:
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      process.wait()

    raise

  except (OSError, subprocess.SubprocessError, ValueError) as error:
    # Käynnistys- tai suoritusvirhe palautetaan UNKNOWN-tilana
    result["status"] = "UNKNOWN"
    result["message"] = (
      f"GPU-muistitestin suorittaminen epäonnistui: {error}"
    )

  finally:
    # Varmistetaan että prosessi ja tulosteen lukija suljetaan
    if process is not None:
      if process.poll() is None:
        try:
          os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
          pass

        process.wait()

      if process.stdin and not process.stdin.closed:
        process.stdin.close()

    if reader_thread is not None:
      reader_thread.join(timeout=3)

  return result

# Normalisoidaan PCI-laitetunnus eri työkalujen tulosteita varten
def normalize_pci_bus_id(value):
  # Muutetaan tunniste pienaakkosiksi ja erotellaan sen osat
  parts = value.strip().lower().split(":")

  # Jos tunniste ei ole odotetussa muodossa, palautetaan normalisoitu teksti
  if len(parts) != 3:
    return value.strip().lower()

  return (
    f"{parts[0][-4:]}:{parts[1]}:{parts[2]}"
  )

# Luetaan GPU-lämpötilat Linuxin hwmon-rajapinnasta
def read_gpu_temperatures():
  # Kerätään anturilukemat, lukuvirheet ja tunnistetut GPU-kortit erikseen
  readings = {}
  errors = []
  gpu_cards = {}

  drm_root = Path("/sys/class/drm")
  hwmon_root = Path("/sys/class/hwmon")

  # Etsitään järjestelmän grafiikkalaitteet
  for card_path in sorted(
    drm_root.glob("card[0-9]*")
  ):
    # Ohitetaan nimet, jotka eivät ole varsinaisia grafiikkakortteja
    if not re.fullmatch(r"card\d+", card_path.name):
      continue

    try:
      gpu_device = (
        card_path / "device"
      ).resolve(strict=True)

    except (OSError, RuntimeError):
      continue

    # Selvitetään GPU:n käyttämä ajuri
    try:
      driver = (
        card_path / "device" / "driver"
      ).resolve(strict=True).name

    except (OSError, RuntimeError):
      driver = "unknown"

    # Selvitetään PCI-valmistajatunnus
    try:
      vendor = (
        card_path / "device" / "vendor"
      ).read_text(encoding="utf-8").strip().lower()

    except OSError:
      vendor = ""

    gpu_cards[card_path.name] = {
      "device": gpu_device,
      "driver": driver,
      "vendor": vendor,
      "pci_id": gpu_device.name
    }

    # Etsitään hwmon-hakemistot sekä suoraan GPU:lta että järjestelmän listasta
    hwmon_dirs = set()

    # Etsitään GPU:n omat hwmon-hakemistot
    try:
      for hwmon_path in (
        card_path / "device" / "hwmon"
      ).glob("hwmon*"):
        try:
          hwmon_dirs.add(
            hwmon_path.resolve(strict=True)
          )
        except (OSError, RuntimeError):
          continue

    except OSError:
      pass

    # Etsitään myös globaalin hwmon-luokan kautta
    for hwmon_link in hwmon_root.glob("hwmon*"):
      try:
        hwmon_device = (
          hwmon_link / "device"
        ).resolve(strict=True)

        if (
          hwmon_device == gpu_device
          or gpu_device in hwmon_device.parents
        ):
          hwmon_dirs.add(
            hwmon_link.resolve(strict=True)
          )

      except (OSError, RuntimeError):
        continue

    # Luetaan GPU:n lämpötila-anturit
    for hwmon_path in sorted(hwmon_dirs):
      try:
        hwmon_name = (
          hwmon_path / "name"
        ).read_text(encoding="utf-8").strip()

      except OSError:
        hwmon_name = hwmon_path.name

      for input_path in sorted(
        hwmon_path.glob("temp*_input")
      ):
        match = re.fullmatch(
          r"temp(\d+)_input",
          input_path.name
        )

        if match is None:
          continue

        sensor_number = match.group(1)

        try:
          raw_value = int(
            input_path.read_text(
              encoding="utf-8"
            ).strip()
          )

        except (OSError, ValueError) as error:
          # Tallennetaan lukemisvirhe ja jatketaan seuraavaan anturiin
          errors.append(
            f"{card_path.name}/{input_path.name}: {error}"
          )
          continue

        # hwmon ilmoittaa lämpötilan milliasteina
        temperature = raw_value / 1000

        if not -100 <= temperature <= 250:
          continue

        # Haetaan anturin nimi, jos ajuri tarjoaa sen
        try:
          label = (
            hwmon_path / f"temp{sensor_number}_label"
          ).read_text(encoding="utf-8").strip()

        except OSError:
          label = f"temp{sensor_number}"

        # Haetaan mahdolliset lämpötilarajat
        def read_limit(limit_name):
          try:
            value = int(
              (hwmon_path / limit_name).read_text(
                encoding="utf-8"
              ).strip()
            )
            return round(value / 1000, 2)

          except (OSError, ValueError):
            return None

        max_limit = read_limit(
          f"temp{sensor_number}_max"
        )

        critical_limit = read_limit(
          f"temp{sensor_number}_crit"
        )

        emergency_limit = read_limit(
          f"temp{sensor_number}_emergency"
        )

        sensor_id = (
          f"{card_path.name}/"
          f"{hwmon_path.name}/"
          f"temp{sensor_number}"
        )

        readings[sensor_id] = {
          "card": card_path.name,
          "driver": driver,
          "hwmon": hwmon_name,
          "sensor": label,
          "source": "hwmon",
          "temperature_c": round(temperature, 2),
          "max_limit_c": max_limit,
          "critical_limit_c": critical_limit,
          "emergency_limit_c": emergency_limit
        }

  # NVIDIA-varmistus nvidia-smi-ohjelmalla
  # Etsitään NVIDIA-laitteet suoraan PCI-väylältä
  pci_root = Path("/sys/bus/pci/devices")
  nvidia_pci_devices = set()

  for pci_path in pci_root.glob("*"):
    try:
      vendor = (
        pci_path / "vendor"
      ).read_text(encoding="utf-8").strip().lower()

    except OSError:
      continue

    if vendor == "0x10de":
      nvidia_pci_devices.add(
        normalize_pci_bus_id(pci_path.name)
      )

  # Etsitään nvidia-smi
  nvidia_smi = shutil.which("nvidia-smi")

  if nvidia_smi is None:
    for candidate in (
      "/usr/bin/nvidia-smi",
      "/bin/nvidia-smi",
      "/usr/local/bin/nvidia-smi"
    ):
      if (
        Path(candidate).is_file()
        and os.access(candidate, os.X_OK)
      ):
        nvidia_smi = candidate
        break

  # Luetaan NVIDIA-GPU:n lämpötila
  if nvidia_pci_devices:
    if nvidia_smi is None:
      errors.append(
        "NVIDIA-GPU havaittiin, mutta nvidia-smi-ohjelmaa "
        "ei löytynyt"
      )

    else:
      try:
        completed = subprocess.run(
          [
            nvidia_smi,
            "--query-gpu=pci.bus_id,name,temperature.gpu",
            "--format=csv,noheader,nounits"
          ],
          capture_output=True,
          text=True,
          timeout=5,
          check=False
        )

        if completed.returncode == 0:
          for row in csv.reader(
            completed.stdout.splitlines()
          ):
            if len(row) < 3:
              continue

            pci_id = normalize_pci_bus_id(row[0])

            if pci_id not in nvidia_pci_devices:
              continue

            try:
              temperature = float(row[2].strip())

            except ValueError:
              continue

            if not -100 <= temperature <= 250:
              continue

            matching_card = next(
              (
                card_name
                for card_name, card in gpu_cards.items()
                if normalize_pci_bus_id(
                  card["pci_id"]
                ) == pci_id
              ),
              None
            )

            # Ei tallenneta samaa GPU:ta kahdesti
            if (
              matching_card is not None
              and any(
                sensor.startswith(f"{matching_card}/")
                for sensor in readings
              )
            ):
              continue

            # Käytetään PCI-tunnusta, jos DRM-korttia
            # ei löydy
            if matching_card is None:
              matching_card = (
                "nvidia-"
                + pci_id.replace(":", "-").replace(".", "-")
              )

            sensor_id = (
              f"{matching_card}/nvidia-smi/gpu"
            )

            readings[sensor_id] = {
              "card": matching_card,
              "driver": "nvidia",
              "hwmon": "nvidia-smi",
              "sensor": "GPU temperature",
              "source": "nvidia-smi",
              "temperature_c": round(temperature, 2),
              "max_limit_c": None,
              "critical_limit_c": None,
              "emergency_limit_c": None
            }

        else:
          errors.append(
            "nvidia-smi epäonnistui: "
            f"{completed.stderr.strip()}"
          )

      except (OSError, subprocess.SubprocessError) as error:
        errors.append(
          f"nvidia-smi-lämpötilalukeminen: {error}"
        )

  return readings, errors

# Kerätään lämpötilanäytteet GPU-testin aikana
def monitor_gpu_temperatures(
  stop_event,
  samples,
  errors,
  started
):
  # Luetaan lämpötiloja säännöllisesti, kunnes testi pyytää seurantaa päättymään
  while not stop_event.is_set():
    try:
      readings, current_errors = read_gpu_temperatures()

      # Lisätään vain uudet virheet, ettei sama virhe toistu listassa
      for error in current_errors:
        if error not in errors:
          errors.append(error)

      if readings:
        # Tallennetaan näyte ja sen kulunut aika testin alusta
        samples.append({
          "elapsed_seconds": round(
            time.monotonic() - started, 2
          ),
          "sensors": readings
        })

    except (OSError, ValueError, subprocess.SubprocessError) as error:
      error_message = str(error)

      if error_message not in errors:
        errors.append(error_message)

    stop_event.wait(2)

# Lasketaan GPU-antureiden mittaustulosten yhteenvedot
def summarize_gpu_temperature_samples(samples):
  summaries = {}

  # Kootaan eri näytteistä jokaisen anturin tiedot
  for sample in samples:
    sensor_data = sample.get("sensors", {})

    for sensor_id, reading in sensor_data.items():
      value = reading.get("temperature_c")

      if (
        not isinstance(value, (int, float))
        or isinstance(value, bool)
      ):
        continue

      if sensor_id not in summaries:
        # Alustetaan anturin ensimmäinen lämpötilayhteenveto
        summaries[sensor_id] = {
          "card": reading.get("card"),
          "driver": reading.get("driver"),
          "hwmon": reading.get("hwmon"),
          "sensor": reading.get("sensor"),
          "source": reading.get("source"),
          "min_c": value,
          "max_c": value,
          "latest_c": value,
          "sum_c": value,
          "samples": 1,
          "max_limit_c": reading.get("max_limit_c"),
          "critical_limit_c": reading.get("critical_limit_c"),
          "emergency_limit_c": reading.get("emergency_limit_c")
        }

      else:
        # Päivitetään minimi, maksimi, viimeisin arvo ja keskiarvon laskuri
        item = summaries[sensor_id]

        item["min_c"] = min(item["min_c"], value)
        item["max_c"] = max(item["max_c"], value)
        item["latest_c"] = value
        item["sum_c"] += value
        item["samples"] += 1

  # Lasketaan keskiarvo ja siistitään väliaikainen summa pois
  for item in summaries.values():
    item["average_c"] = round(
      item["sum_c"] / item["samples"],
      2
    )

    item["min_c"] = round(item["min_c"], 2)
    item["max_c"] = round(item["max_c"], 2)
    item["latest_c"] = round(item["latest_c"], 2)

    del item["sum_c"]

  return summaries

def combine_gpu_test_results(result):
  # Haetaan testituloksen lisätiedot ennen testien yhdistämistä
  details = result.get("details")

  # Jos lisätietoja tai muistitestin tulosta ei ole, alkuperäinen tulos säilytetään
  if not isinstance(details, dict):
    return result

  memory_result = details.get("gpu_memory_test")

  if not isinstance(memory_result, dict):
    return result

  # Säilytetään 3D-rasitustestin alkuperäinen tulos
  gpu_status = result.get("status", "UNKNOWN")
  gpu_message = result.get("message", "")

  details["gpu_stress_status"] = gpu_status
  details["gpu_stress_message"] = gpu_message

  # Haetaan GPU-muistitestin tulos
  memory_status = memory_result.get("status", "UNKNOWN")
  memory_message = memory_result.get("message", "")

  # Tuntemattomat tilat käsitellään UNKNOWN-tilana
  valid_statuses = {
    "PASS": 0,
    "UNKNOWN": 1,
    "WARNING": 2,
    "FAIL": 3
  }

  if gpu_status not in valid_statuses:
    gpu_status = "UNKNOWN"

  if memory_status not in valid_statuses:
    memory_status = "UNKNOWN"

  # Yhdistetään molempien testien lopputulokset
  result["status"] = max(
    (gpu_status, memory_status),
    key=lambda status: valid_statuses[status]
  )

  # Säilytetään molempien testien ilmoitukset
  result["message"] = (
    f"3D-rasitustesti ({gpu_status}): "
    f"{gpu_message or 'Ei lisätietoa'}; "
    f"GPU-muistitesti ({memory_status}): "
    f"{memory_message or 'Ei lisätietoa'}"
  )

  return result

def run_gpu_stress_test(duration_seconds=300):
  # Alustetaan GPU-testin tulokset UNKNOWN-tilaan
  result = {
    "test_id": "gpu_stress",
    "test_name": "GPU Stress Test (glmark2)",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # GPU-testi vaatii Linuxin
  if platform.system() != "Linux":
    result["message"] = "GPU-testi vaatii Linuxin"
    return result

  # Selvitetään käytössä oleva graafinen työpöytäistunto
  session_type = os.environ.get(
    "XDG_SESSION_TYPE", ""
  ).lower()

  if not session_type:
    if os.environ.get("WAYLAND_DISPLAY"):
      session_type = "wayland"
    elif os.environ.get("DISPLAY"):
      session_type = "x11"

  # Valitaan istunnolle sopiva glmark2-ohjelma
  if session_type == "wayland":
    candidates = [
      "glmark2-wayland",
      "glmark2-es2-wayland"
    ]
  else:
    candidates = [
      "glmark2",
      "glmark2-x11",
      "glmark2-es2-x11"
    ]

  glmark2 = None

  # Etsitään ensimmäinen asennettu testiohjelma
  for candidate in candidates:
    glmark2 = shutil.which(candidate)
    if glmark2 is not None:
      break

  if glmark2 is None:
    # Ilmoitetaan puuttuvasta ohjelmasta ja suoritetaan silti GPU-muistitesti
    result["message"] = (
      "Graafiselle istunnolle sopivaa "
      "glmark2-ohjelmaa ei löytynyt"
    )
    result["details"]["gpu_memory_test"] = (
      run_gpu_memory_test()
    )
    return combine_gpu_test_results(result)

  # Varmistetaan yhteys graafiseen näyttöpalvelimeen
  if session_type == "wayland":
    # Wayland-istunto tarvitsee WAYLAND_DISPLAY-arvon
    if not os.environ.get("WAYLAND_DISPLAY"):
      result["message"] = (
        "Wayland-näyttöyhteyttä ei ole saatavilla"
      )
      result["details"]["gpu_memory_test"] = (
            run_gpu_memory_test()
      )
      return combine_gpu_test_results(result)
  # Muut graafiset istunnot tarvitsevat X11 DISPLAY-arvon
  elif not os.environ.get("DISPLAY"):
    result["message"] = (
      "X11-näyttöyhteyttä ei ole saatavilla"
    )
    result["details"]["gpu_memory_test"] = (
          run_gpu_memory_test()
    )
    return combine_gpu_test_results(result)

  # Suoritetaan glmark2 testisarjaa jatkuvasti rajatun ajan
  # Asetetaan testin ikkunan koko ja pysäytyksen odotusaika
  window_size = "800x600"
  stress_duration_seconds = duration_seconds
  shutdown_grace_seconds = 10

  command = [
    glmark2,
    "--size", window_size,
    "--run-forever"
  ]

  # Alustetaan testin mittaustiedot
  result["details"] = {
    "tool": glmark2,
    "session_type": session_type,
    "window_size": window_size,
    "stress_duration_seconds": stress_duration_seconds,
    "shutdown_grace_seconds": shutdown_grace_seconds,
    "planned_duration_completed": False,
    "stop_signal": None,
    "duration_seconds": None,
    "exit_code": None,
    "renderer": None,
    "opengl_version": None,
    "score": None,
    "output": ""
  }

  process = None
  started = time.monotonic()
  planned_duration_completed = False
  stop_signal = None

  # GPU-lämpötilaseurannan käynnistysarvot
  temperature_stop = threading.Event()
  temperature_samples = []
  temperature_errors = []
  temperature_monitor = None

  # Merkitään, keskeyttikö käyttäjä testin
  user_interrupted = False

  try:
    # Käynnistetään testi
    process = subprocess.Popen(
      command,
      stdout=subprocess.PIPE,
      stderr=subprocess.PIPE,
      text=True,
      errors="replace",
      start_new_session=True
    )

    # Käynnistetään GPU-lämpötilojen seuranta
    temperature_monitor = threading.Thread(
      target=monitor_gpu_temperatures,
      args=(
        temperature_stop,
        temperature_samples,
        temperature_errors,
        started
      ),
      daemon=True
    )

    temperature_monitor.start()

    # Suoritetaan GPU rasitustesti suunnitellun ajan
    try:
      stdout, stderr = process.communicate(
        timeout=stress_duration_seconds
      )

    except subprocess.TimeoutExpired:
      # Suunniteltu rasitusaika on täyttynyt
      planned_duration_completed = True
      stop_signal = "SIGINT"

      # Pyydetään glmark2:ta lopettamaan hallitusti
      try:
        os.killpg(process.pid, signal.SIGINT)
      except ProcessLookupError:
        pass

      try:
        stdout, stderr = process.communicate(
          timeout=shutdown_grace_seconds
        )

      except subprocess.TimeoutExpired:
        # Jos SIGNINT ei riittänyt niin yritetään SIGTERM signaalilla
        stop_signal = "SIGTERM"

        try:
          os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
          pass

        try:
          stdout, stderr = process.communicate(
            timeout=shutdown_grace_seconds
          )

        except subprocess.TimeoutExpired:
          # viimeisenä keinona pakotetaa prosessin lopetus
          stop_signal = "SIGKILL"

          try:
            os.killpg(process.pid, signal.SIGKILL)
          except ProcessLookupError:
            pass

          stdout, stderr = process.communicate()

    # Lasketaan testin kesto ja yhdistetään ohjelman tulosteet
    elapsed = round(
      time.monotonic()- started, 2
    )

    output = stdout + "\n" + stderr
    exit_code = process.returncode

    # Haetaan lopullinen pistemäärä testistä
    score_matches = re.findall(
      r"glmark2 Score:\s*(\d+)",
      output,
      re.IGNORECASE
    )

    # Haetaan mikä grafiikkarenderöijä oli käytössä
    renderer_match = re.search(
      r"GL_RENDERER:\s*(.+)",
      output,
      re.IGNORECASE
    )

    version_match = re.search(
      r"GL_VERSION:\s*(.+)",
      output,
      re.IGNORECASE
    )

    # Poimitaan löydetyt tulokset tai jätetään arvo tyhjäksi
    score = (
      int(score_matches[-1])
      if score_matches else None
    )

    renderer = (
      renderer_match.group(1).strip()
      if renderer_match else None
    )

    opengl_version = (
      version_match.group(1).strip()
      if version_match else None
    )

    result["details"].update({
      "duration_seconds": elapsed,
      "exit_code": exit_code,
      "renderer": renderer,
      "opengl_version": opengl_version,
      "score": score,
      "planned_duration_completed": planned_duration_completed,
      "stop_signal": stop_signal,
      "output": output[-20000:]
    })

    # ohjelmistorenderöinti ei testaa GPUn laitteistokiihdytystä luotettavasti
    # Tällöin testiä ei voi pitää oikeana GPU-laitteistotestinä
    software_renderers = (
      "llvmpipe",
      "lavapipe",
      "softpipe",
      "software rasterizer",
      "swrast",
      "swiftshader",
      "software"
    )

    is_software_renderer = (
      renderer is not None
      and any(
        name in renderer.lower()
        for name in software_renderers
      )
    )

    # Testituloksen tila riippuu testin kestosta, lopetustavasta ja renderöijästä
    if not planned_duration_completed:
      result["status"] = "WARNING"
      result["message"] = (
        "GPU-rasitustesti päättyi ennen suunnitellun "
        "testiajan täyttymistä"
      )

    elif (
      stop_signal != "SIGINT"
      or exit_code not in (0, -signal.SIGINT)
    ):
      result["status"] = "WARNING"
      result["message"] = (
        "GPU-kuormitus kesti suunnitellun ajan, mutta "
        "glmark2 ei pysähtynyt hallitusti"
      )

    elif is_software_renderer:
      result["status"] = "WARNING"
      result["message"] = (
        "Testi valmistui, mutta renderöinti "
        "tehtiin ohjelmistolla eikä GPU:lla"
      )

    elif renderer is None:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Testi valmistui, mutta käytettyä "
        "grafiikkarenderöijää ei voitu tunnistaa"
      )

    else:
      result["status"] = "PASS"
      result["message"] = (
        "GPU:n jatkuva 3D-rasitustesti suoritettiin "
        "suunnitellun ajan ilman havaittuja suoritusvirheitä"
      )

  except subprocess.TimeoutExpired:
    # Keskeytetään jos testiin menee liian pitkään
    # Pysäytetään testi ja tallennetaan siihen mennessä saatu tuloste
    if process is not None:
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      stdout, stderr = process.communicate()

      result["details"]["output"] = (
        stdout + "\n"+ stderr
      )[-20000:]

      result["details"]["exit_code"] = process.returncode

    result["status"] = "WARNING"
    result["message"] = "GPU-testin aikaraja ylittyi"

    result["details"]["duration_seconds"] = round(
      time.monotonic() - started, 2
    )

  except OSError as error:
    # Käynnistysvirhe palautetaan UNKNOWN-tilana
    result["status"] = "UNKNOWN"
    result["message"] = (
      f"GPU-testin käynnistäminen epäonnistui: {error}"
    )

  except KeyboardInterrupt:
    # Käyttäjän keskeytys pysäyttää glmark2:n
    user_interrupted = True
    if process is not None:
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      process.communicate()

    raise

  finally:
    # Pysäytetään lämpötilaseuranta rasitustestin jälkeen
    temperature_stop.set()

    if temperature_monitor is not None:
      temperature_monitor.join()

    # Lasketaan lämpötilojen yhteenveto
    temperature_summary = summarize_gpu_temperature_samples(
      temperature_samples
    )

    # Tallennetaan lämpötilamittaukset testin tuloksiin
    result["details"].update({
      "temperature_monitoring_available": bool(
        temperature_summary
      ),
      "temperature_monitoring_interval_seconds": 2,
      "temperature_monitoring_sample_count": len(
        temperature_samples
      ),
      "temperature_sensors": temperature_summary,
      "temperature_monitoring_errors": temperature_errors
    })

    # Suoritetaan GPU-muistitesti vain kerran
    if not user_interrupted:
      result["details"]["gpu_memory_test"] = (
        run_gpu_memory_test()
      )
  
  return combine_gpu_test_results(result)