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

def get_device_children(device):
  if not isinstance(device, dict):
    raise RuntimeError(
      "Levytietojen rakenne on virheellinen: odotettiin sanakirjaa"
    )

  children = device.get("children") or []

  if not isinstance(children, list):
    raise RuntimeError(
      "Levytietojen osiopuun rakenne on virheellinen"
    )

  if any(not isinstance(child, dict) for child in children):
    raise RuntimeError(
      "Levytietojen osiot eivät ole odotetussa muodossa"
    )

  return children

def has_protected_mount(device):
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")

  # Tarkistetaan levyn ja sen osioiden liitospisteet
  mounts = device.get("mountpoints") or []

  if isinstance(mounts, str):
    mounts = [mounts]

  if any(mount in PROTECTED_MOUNTS for mount in mounts):
    return True

  for child in get_device_children(device):
    if has_protected_mount(child):
      return True

  return False

def get_stable_device_path(device_path):
  # Etsitään levylle pysyvämpi /dev/disk/by-id polku
  by_id_folder = Path("/dev/disk/by-id")

  if not by_id_folder.is_dir():
    return device_path

  aliases = []

  for link in by_id_folder.iterdir():
    if not link.is_symlink():
      continue

    # Osion tunnistetta ei käytetä koko levylle:
    if re.search(r"-part\d+$", link.name):
      continue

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

  for prefix in prefixes:
    matches = sorted(
      link for link in aliases
      if link.name.startswith(prefix)
    )

    if matches:
      return str(matches[0])

  return device_path

def list_smart_disks():
  # Haetaan fyysiset levyt ja niidei osiopuu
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

  data = json.loads(completed.stdout)

  if isinstance(data, dict):
    devices = data.get("blockdevices", [])

  elif isinstance(data, list):
    devices = data

  else:
    raise RuntimeError(
      "lsblk palautti levytiedot tuntemattomassa muodossa"
    )

  if not isinstance(devices, list):
    raise RuntimeError(
      "lsblk palautti virheellisen levytietolistan"
    )

  if any(not isinstance(device, dict) for device in devices):
    raise RuntimeError(
      "lsblk palautti levyjä odottamattomassa muodossa"
    )

  
  # jos debian juuriosiota ei tunnisteta niin levyvalinta estetään turvallisuussyistä
  root_device_id = subprocess.run(
    ["findmnt", "-n", "-o", "MAJ:MIN", "--target", "/"],
    capture_output=True,
    text=True,
    timeout=10,
    check=True
  ).stdout.strip()

  root_found = any(
    device.get("type") == "disk"
    and has_root_device(device, root_device_id)
    for device in devices
  )

  # Jos juuriosiota ei löydy niin varmistetaan että USB-levy tunnistetaan
  usb_found = any(
    device.get("type") == "disk"
    and device.get("tran") == "usb"
    for device in devices
  )

  if not root_found and not usb_found:
    raise RuntimeError(
      "Debianin käynnistyslevyä ei voitu tunnistaa turvallisesti"
    )

  disks = []

  for device in devices:
    if device.get("type") != "disk":
      continue

    # ohitetaan debianin käynnistyslevy
    if (
      has_protected_mount(device)
      or has_root_device(device, root_device_id)
      or device.get("tran") == "usb"
    ):
      continue

    device_path = device.get("name")

    if not device_path:
      continue

    stable_path = get_stable_device_path(device_path)

    size_bytes = device.get("size")
    size_gib = (round(size_bytes / (1024 ** 3), 2) if isinstance(size_bytes, (int, float)) else None)

    disks.append({
      "id": stable_path,
      "device": device_path,
      "model": device.get("model") or "Tuntematon levy",
      "size_gib": size_gib,
      "interface": device.get("tran") or "tuntematon"
    })

  return disks

def has_root_mount(device):
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")

  mounts = device.get("mountpoints") or []

  if isinstance(mounts, str):
    mounts = [mounts]

  if "/" in mounts:
    return True

  return any(
    has_root_mount(child)
    for child in get_device_children(device)
  )

def has_root_device(device, root_device_id):
  if not isinstance(device, dict):
    raise RuntimeError("Levytietojen rakenne on virheellinen")
  
  # Tarkistetaan vastaako laitteen id debianin juuriosiota
  if device.get("maj:min") == root_device_id:
    return True

  # tarkistetaan myös levyn mahdolliset osiot ja alilaitteet
  for child in get_device_children(device):
    if has_root_device(child, root_device_id):
      return True

  return False

def get_selected_disk(device_id):
  # Selaimesta saatu tunniste hyväksytään vain jos se löytyy levylistasta
  if not isinstance(device_id, str):
    raise ValueError("Virheellinen levyn tunniste")

  for disk in list_smart_disks():
    if disk["id"] == device_id:
      return disk

  raise ValueError(
    "Valittua levyä ei löytynyt tai sen käyttö on estetty"
  )

