# Importit
import json
import platform
import socket
import subprocess
from datetime import datetime
from pathlib import Path

import cpuinfo
import psutil

# Tallennetaan projekti tiedoston polku eli tämä PC-Diagnostics kansio muuttujaan
PROJECT_FOLDER = Path(__file__).resolve().parent.parent

# Apufunktio megatavujen muutoksessa gigatavuihin
def bytes_to_gb(value):
  if value is None:
    return None
  return round(int(value) / (1024 ** 3), 2)

# Apufunktio komennon ajamiselle
def run_command(command):
  # Suorittaa komennon 15 sekunnin aikakatkaisulla ja palauttaa komennon tulosteen merkkijonona tai None arvona, jos komento epäonnistuu tai aikakatkaistaan
  try:
    result = subprocess.run(
      command,
      capture_output=True,
      text=True,
      encoding="utf-8",
      errors="replace",
      timeout=15,
      check=False
    )

    # Jos koodi ei ole 0 niin palautetaan None koska komento epäonnistui tässä tapauksessa
    if result.returncode != 0:
      return None

    # Ylimääräiset rivinvaihdot pois
    return result.stdout.strip()

  # Varaudutaan mahdollisiin virheisiin OSError, subprocess.TimeoutExpired esim. komentoa ei löytynyt, oikeudet puuttuu tai 15 sek aikaraja ylittyi
  except(OSError, subprocess.TimeoutExpired):
    return None

# Linux tiedoston luku apufunktio
def read_linux_file(filename):
  try:
    value = Path(filename).read_text(
      encoding="utf-8"
    ).strip()

    return value or None

  except(OSError, UnicodeError):
    return None

# Perustietojen haku: koneen nimi, suoritinperhe esim: AMD64, käyttöjärjestelmä, ja tarkempi versio käyttöjärjestelmästä
def get_basic_info():
  return {
    "hostname": socket.gethostname(),
    "architecture": platform.machine(),
    "running_os": platform.system(),
    "os_version": platform.platform()
  }

# Cpu info:n haku
def get_cpu_info():
  # Haetaan CPU-tiedot turvallisesti
  try:
    processor = cpuinfo.get_cpu_info()

    if not isinstance(processor, dict):
      processor = {}

  except Exception:
    processor = {}

  try:
    physical_cores = psutil.cpu_count(logical=False)
  except Exception:
    physical_cores = None

  try:
    logical_threads = psutil.cpu_count(logical=True)
  except Exception:
    logical_threads = None

  # Palautetaan cpu:n tiedot
  return {
    "model": processor.get("brand_raw"),
    "manufacturer": processor.get("vendor_id_raw"),
    "physical_cores": physical_cores,
    "logical_threads": logical_threads
  }

# RAM muistin tiedot
def get_memory_info():
  try:
    memory = psutil.virtual_memory()
    total_gb = bytes_to_gb(memory.total)

  except Exception:
    total_gb = None

  # Palautetaan RAM tiedot
  return {
    "total_gb": total_gb,
    "modules": []
  }

# Netti tiedot
def get_network_info():
  # Palauttaa listan verkkosovittimista
  try:
    return list(psutil.net_if_addrs().keys())
  except Exception:
    return []

# Akun tiedot esim. läppäreissä (Ei vielä testattu)
def get_battery_info():
  try:
    battery = psutil.sensors_battery()
  except Exception:
    battery = None

  # Jos akku tunnistetaan niin palautetaan sen tiedot
  if battery is not None:
    return {
      "detected": True,
      "percent": battery.percent,
      "plugged": battery.power_plugged,
      "source": "psutil"
    }

  # Tarkistetaan linuxissa akun tiedot myös järjestelmän tiedostoista
  if platform.system() == "Linux":
    power_folder = Path("/sys/class/power_supply")

    if power_folder.is_dir():
      for device in power_folder.iterdir():
        # Varmistetaan että kysessä on oikeasti akku
        device_type = read_linux_file(device / "type")

        if device_type != "Battery":
          continue

        # Haetaan akun varaustaso ja tila
        capacity = read_linux_file(device / "capacity")
        status = read_linux_file(device / "status")

        try:
          percent = int(capacity) if capacity is not None else None
        except ValueError:
          percent = None

        return {
          "detected": True,
          "percent": percent,
          "plugged": status in ("Charging", "Full", "Not charging"),
          "status": status,
          "source": "sysfs"
        }

  return {
    "detected": None,
    "percent": None,
    "plugged": None,
  }

# Tarkemmat laitetiedot linux komentojen avulla
def get_linux_hardware():
  base = "/sys/class/dmi/id"

  # Tietokoneen valmistaja ja malli
  computer = {
    "manufacturer": read_linux_file(
      f"{base}/sys_vendor"
    ),
    "model": read_linux_file(
      f"{base}/product_name"
    )
  }

  # Emolevyn valmistaja ja malli
  motherboard = {
    "manufacturer": read_linux_file(
      f"{base}/board_vendor"
    ),
    "model": read_linux_file(
      f"{base}/board_name"
    )
  }

  # bioksen valmistaja ja versio
  bios = {
    "manufacturer": read_linux_file(
      f"{base}/bios_vendor"
    ),
    "version": read_linux_file(
      f"{base}/bios_version"
    )
  }

  # Tallennus laitteet (tässä vaiheessa vielä tyhjä lista)
  storage_devices = []

  # Ajetaan linux komento joka hakee tallennuslaitteet json muodossa
  output = run_command([
    "lsblk",
    "--json",
    "--bytes",
    "--nodeps",
    "--output",
    "NAME,MODEL,SIZE,TRAN,TYPE"
  ])

  if output:
    try:
      # Poimitaan laitelista JSON-datasta
      data = json.loads(output)

      if not isinstance(data, dict):
        data = {}

      devices = data.get("blockdevices", [])

      if not isinstance(devices, list):
        devices = []

      # Käydään jokainen laite läpi
      for device in devices:
        if not isinstance(device, dict):
          continue
        # Jos laite ei ole tyyppiä "disk" niin mennään seuraavaan laitteesseen
        if device.get("type") != "disk":
          continue

        # Jos laite on tyyppiä disk lisätään se ja sen tiedot "storage_devices" listaan
        storage_devices.append({
          "name": device.get("name"),
          "model": device.get("model"),
          "size_gb": bytes_to_gb(
            device.get("size")
          ),
          "interface": device.get("tran")
        })

    # Oletetaan ValueErroria ja TypeErroria
    except (ValueError, TypeError):
      pass

  # Lista GPu:lle
  graphics_cards = []

  # Haetaan lista PCI- väylän laitteista
  pci_output = run_command(["lspci", "-nn"])

  # Tarkistetaan palautettiinko mitään
  if pci_output:
    # Käydään läpi rivi kerrallaan
    for line in pci_output.splitlines():
      lower_line = line.lower()

      is_graphics = any(
        label in lower_line
        for label in (
          "vga compatible controller",
          "3d controller",
          "display controller"
        )
      )

      # Tarkistetaan myös PCI-laiteluokat
      if not is_graphics:
        is_graphics = any(
          class_id in lower_line
          for class_id in (
            "[0300]",
            "[0302]",
            "[0380]"
          )
        )

      if is_graphics:
        graphics_cards.append({
          "model": line
        })

  # Palautetaan tiedot
  return {
    "computer": computer,
    "motherboard": motherboard,
    "bios": bios,
    "memory_modules": [],
    "graphics_cards": graphics_cards,
    "storage_devices": storage_devices
  }

# Tietojen kasaus yhteen
def collect_hardware_info():
  # Järjestelmä
  system = platform.system()

  # Infot
  information = {
    "timestamp": datetime.now().astimezone().isoformat(),
    "basic": get_basic_info(),
    "cpu": get_cpu_info(),
    "memory": get_memory_info(),
    "network_interfaces": get_network_info(),
    "battery": get_battery_info()
  }

  # Jos käytössä linux niin haetaan funktiolla tarkemmat tiedot muuten jätetään ne hakematta
  if system == "Linux":
    # Tiedot hardware muuttujaan
    hardware = get_linux_hardware()

  else:
    hardware = {
      "computer": {},
      "motherboard": {},
      "bios": {},
      "memory_modules": [],
      "graphics_cards": [],
      "storage_devices": []
    }

  # Asetetaan infoksi linux komennoilla haetut tarkat tiedot
  information["computer"] = hardware["computer"]
  information["motherboard"] = hardware["motherboard"]
  information["bios"] = hardware["bios"]

  information["memory"]["modules"] = hardware["memory_modules"]
  information["graphics_cards"] = hardware["graphics_cards"]
  information["storage_devices"] = hardware["storage_devices"]

  # Palautetaan tiedot
  return information

# Tietojen tallennus JSON tiedostoon
def save_hardware_info(information):
  data_folder = PROJECT_FOLDER / "data"
  data_folder.mkdir(parents=True, exist_ok=True)

  filename = data_folder / "hardware_info.json"

  # Tiedoston kirjoitus
  with filename.open("w", encoding="utf-8") as file:
    json.dump(
      information,
      file,
      indent=4,
      ensure_ascii=False
    )

  return filename