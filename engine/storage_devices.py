# Importit
import json
import os
import re
import subprocess
from pathlib import Path

# Debianin omien osioiden liitospisteet
PROTECTED_MOUNTS = {
  "/",
  "/boot/efi",
  "/diagnostics-data"
}

# Apufunktio levyn osioiden hakuun
def get_device_children(device):
  # Varmistetaan, että levyn tiedot ovat sanakirjassa
  if not isinstance(device, dict):
    raise RuntimeError(
      "Levytietojen rakenne on virheellinen: odotettiin sanakirjaa"
    )

  # Haetaan levyn mahdolliset osiot
  children = device.get("children") or []

  # Tarkistetaan, että osiot ovat listassa
  if not isinstance(children, list):
    raise RuntimeError(
      "Levytietojen osiopuun rakenne on virheellinen"
    )

  # Varmistetaan, että jokaisen osion tiedot ovat sanakirjassa
  if any(not isinstance(child, dict) for child in children):
    raise RuntimeError(
      "Levytietojen osiot eivät ole odotetussa muodossa"
    )

  # Palautetaan osiot
  return children

# Tarkistetaan onko levy tai sen osio suojattu
def has_protected_mount(device):
  # Varmistetaan, että levyn tiedot ovat sanakirjassa
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")

  # Tarkistetaan levyn ja sen osioiden liitospisteet
  mounts = device.get("mountpoints") or []

  # Jos liitospisteitä on vain yksi, muutetaan se listaksi
  if isinstance(mounts, str):
    mounts = [mounts]

  # Tarkistetaan levyn liitospisteet
  if any(mount in PROTECTED_MOUNTS for mount in mounts):
    return True

  # Tarkistetaan myös levyn kaikki osiot
  for child in get_device_children(device):
    if has_protected_mount(child):
      return True

  # Levy ei ole suojattu
  return False

# Haetaan levylle pysyvä tunniste
def get_stable_device_path(device_path):
  # Etsitään levylle pysyvämpi /dev/disk/by-id polku
  by_id_folder = Path("/dev/disk/by-id")

  # Jos hakemistoa ei löydy, palautetaan alkuperäinen polku
  if not by_id_folder.is_dir():
    return device_path

  # Lista levyn tunnisteille
  aliases = []

  # Käydään tunnisteet läpi
  for link in by_id_folder.iterdir():
    # Ohitetaan tiedostot jotka eivät ole symbolisia linkkejä
    if not link.is_symlink():
      continue

    # Ohitetaan osioiden tunnisteet
    if re.search(r"-part\d+$", link.name):
      continue

    # Tarkistetaan, osoittaako linkki samaan laitteeseen
    if os.path.realpath(link) == os.path.realpath(device_path):
      aliases.append(link)

  # Suositaan levyn yksilöiviä tunnisteita
  prefixes = (
    "wwn-",
    "nvme-eui.",
    "nvme-uuid.",
    "nvme-",
    "ata-",
    "scsi-",
    "usb-"
  )

  # Etsitään tunnisteista sopiva etuliite
  for prefix in prefixes:
    # Järjestetään samanlaiset tunnisteet
    matches = sorted(
      link for link in aliases
      if link.name.startswith(prefix)
    )

    # Palautetaan ensimmäinen löytynyt tunniste
    if matches:
      return str(matches[0])

  # Jos tunnistetta ei löydy, käytetään alkuperäistä polkua
  return device_path

# SMART-levyjen haku
def list_smart_disks():
  # Haetaan fyysiset levyt ja niiden osiot
  completed = subprocess.run(
    [
      "lsblk",
      "--json",
      "--bytes",
      "--paths",
      "--tree",
      "--output",
      "NAME,TYPE,MODEL,SIZE,TRAN,MOUNTPOINTS,MAJ:MIN"
    ],
    capture_output=True,
    text=True,
    timeout=10,
    check=True
  )

  # Luetaan tulos JSON-muodossa
  data = json.loads(completed.stdout)

  # Poimitaan levytiedot JSON-datasta
  if isinstance(data, dict):
    devices = data.get("blockdevices", [])

  # Jos tieto on jo listassa, käytetään sitä
  elif isinstance(data, list):
    devices = data

  # Muussa tapauksessa levytietojen muoto on virheellinen
  else:
    raise RuntimeError(
      "lsblk palautti levytiedot tuntemattomassa muodossa"
    )

  # Varmistetaan, että levytiedot ovat listassa
  if not isinstance(devices, list):
    raise RuntimeError(
      "lsblk palautti virheellisen levytietolistan"
    )

  # Varmistetaan, että jokaisen levyn tiedot ovat sanakirjassa
  if any(not isinstance(device, dict) for device in devices):
    raise RuntimeError(
      "lsblk palautti levyjä odottamattomassa muodossa"
    )

  # Haetaan Debianin juuriosion tunniste
  # Jos juuriosiota ei löydy, estetään levyjen valinta
  root_device_id = subprocess.run(
    ["findmnt", "-n", "-o", "MAJ:MIN", "--target", "/"],
    capture_output=True,
    text=True,
    timeout=10,
    check=True
  ).stdout.strip()

  # Tarkistetaan, löytyykö Debianin juurilevy
  root_found = any(
    device.get("type") == "disk"
    and has_root_device(device, root_device_id)
    for device in devices
  )

  # Tarkistetaan, löytyykö USB-levy
  usb_found = any(
    device.get("type") == "disk"
    and device.get("tran") == "usb"
    for device in devices
  )

  if not root_found and not usb_found:
    raise RuntimeError(
      "Debianin käynnistyslevyä ei voitu tunnistaa turvallisesti"
    )

  # Lista SMART-levyille
  disks = []

  # Käydään levyt läpi
  for device in devices:
    # Ohitetaan kaikki mikä ei ole fyysinen levy
    if device.get("type") != "disk":
      continue

    # Ohitetaan Debianin käynnistyslevy ja USB-levyt
    if (
      has_protected_mount(device)
      or has_root_device(device, root_device_id)
      or device.get("tran") == "usb"
    ):
      continue

    # Haetaan levyn laitepolku
    device_path = device.get("name")

    # Jos polkua ei löydy, ohitetaan levy
    if not device_path:
      continue

    # Haetaan levylle pysyvä tunniste
    stable_path = get_stable_device_path(device_path)

    # Muutetaan levyn koko gigatavuiksi
    size_bytes = device.get("size")
    size_gib = (round(size_bytes / (1024 ** 3), 2) if isinstance(size_bytes, (int, float)) else None)

    # Lisätään levyn tiedot listaan
    disks.append({
      "id": stable_path,
      "device": device_path,
      "model": device.get("model") or "Tuntematon levy",
      "size_gib": size_gib,
      "interface": device.get("tran") or "tuntematon"
    })

  return disks

# Tarkistetaan onko levy tai sen osio juuriosio
def has_root_mount(device):
  # Varmistetaan, että levyn tiedot ovat sanakirjassa
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")

  # Haetaan levyn liitospisteet
  mounts = device.get("mountpoints") or []

  # Jos liitospisteitä on vain yksi, muutetaan se listaksi
  if isinstance(mounts, str):
    mounts = [mounts]

  # Tarkistetaan onko juuriosio tällä levyllä
  if "/" in mounts:
    return True

  # Tarkistetaan myös levyn osiot
  return any(
    has_root_mount(child)
    for child in get_device_children(device)
  )

def has_root_device(device, root_device_id):
  # Varmistetaan, että levyn tiedot ovat sanakirjassa
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")
  
  # Tarkistetaan, vastaako laitteen tunniste Debianin juuriosion tunnistetta
  if device.get("maj:min") == root_device_id:
    return True

  # Tarkistetaan myös levyn mahdolliset osiot
  for child in get_device_children(device):
    if has_root_device(child, root_device_id):
      return True

  return False

def get_selected_disk(device_id):
  # Tarkistetaan, että selaimesta saatu tunniste on merkkijono
  if not isinstance(device_id, str):
    raise ValueError("Virheellinen levyn tunniste")

  # Haetaan levy ja tarkistetaan, että tunniste löytyy levylistasta
  for disk in list_smart_disks():
    if disk["id"] == device_id:
      return disk

  # Jos levyä ei löydy, palautetaan virheilmoitus
  raise ValueError(
    "Valittua levyä ei löytynyt tai sen käyttö on estetty"
  )

