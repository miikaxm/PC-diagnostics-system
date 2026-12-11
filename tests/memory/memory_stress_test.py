# Importit
import os
import platform
import shutil
import signal
import subprocess
import time
import psutil
import queue
import threading
import re

# Ram testi
def run_memory_stress_test(memory_mb=None, loops=4, timeout_seconds=7200, progress_callback=None):
  # Alustetaan testitulokset UNKNOWN-tilaan
  result = {
    "test_id": "memory_stress",
    "test_name": "RAM Memory Test (memtester)",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # Muistitesti vaatii Linuxin
  if platform.system() != "Linux":
    result["message"] = "Muistitesti vaatii Linuxin"
    return result

  # Muistitesti vaatii järjestelmänvalvojan oikeudet
  if os.geteuid() != 0:
    result["message"] = "Muistitesti vaatii järjestelmänvaljovan oikeudet"
    return result

  # Etsitään memtester-ohjelma
  memtester = shutil.which("memtester")

  # Jos ohjelmaa ei löydy, testiä ei voida suorittaa
  if memtester is None or not os.path.isfile(memtester):
    result["message"] = "memtester-ohjelmaa ei löytynyt"
    return result

  # Tarkistetaan testikierrosten määrä
  if type(loops) is not int or not 1 <= loops <= 4:
    result["message"] = "Virheellinen testikierrosten määrä"
    return result

  # Tarkistetaan testin aikaraja
  if type(timeout_seconds) is not int or not 60 <= timeout_seconds <= 7200:
    result["message"] = "Virheellinen aikaraja"
    return result

  # Haetaan käytettävissä olevan RAM-muistin määrä
  memory = psutil.virtual_memory()
  available_mb = int(memory.available / (1024 ** 2))

  # Käytetään testissä enintään puolet vapaasta muistista
  safe_limit_mb = min(
    available_mb // 2,
    available_mb - 1024
  )

  if memory_mb is None:
    memory_mb = safe_limit_mb

  # Tarkistetaan että testiin on varattu riittävästi muistia
  if type(memory_mb) is not int or memory_mb < 128:
    result["message"] = "Testiin ei ole riittävästi käytettävissä olevaa RAM-muistia"
    return result

  # Testiin ei saa käyttää turvarajaa enempää muistia
  if memory_mb > safe_limit_mb:
    result["message"] = "Valittu muistimäärä ylittää turvallisuusrajan"
    return result

  # Muodostetaan memtester-komento
  command = [
    memtester,
    f"{memory_mb}M",
    str(loops)
  ]

  # Tallennetaan testin asetukset tuloksiin
  result["details"]= {
    "memory_mb": memory_mb,
    "available_memory_mb": available_mb,
    "loops": loops,
    "timeout_seconds": timeout_seconds,
    "exit_code": None,
    "duration_seconds": None,
    "output": ""
  }

  # Alustetaan prosessi ja testin aloitusaika
  process = None
  start_time = time.monotonic()

  # Käynnistetään memtester
  try:
    process = subprocess.Popen(
      command,
      stdout=subprocess.PIPE,
      stderr=subprocess.STDOUT,
      text=True,
      errors="replace",
      bufsize=1,
      start_new_session=True
    )

    # Luetaan tulostetta erillisessä säikeessä, ettei prosessi jumitu
    output_queue = queue.Queue()

    def read_output():
      # Lähetetään jokainen tulosterivi jonoon käsittelyä varten
      for line in process.stdout:
        output_queue.put(line)
      output_queue.put(None)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()

    output_lines = []
    finished = False
    loops_completed = 0

    # Lähetetään testin etenemistiedot käyttöliittymälle
    def send_progress(message, percent):
      if progress_callback is not None:
        try:
          progress_callback({
            "loops_completed": loops_completed,
            "loops_total": loops,
            "percent": percent,
            "message": message
          })
        except Exception:
          pass

    # Luetaan testin tulostetta samalla kun se suoritetaan
    while not finished:
      # Keskeytetään testi, jos aikaraja tulee täyteen
      if time.monotonic() - start_time >= timeout_seconds:
        raise subprocess.TimeoutExpired(command, timeout_seconds)

      try:
        line = output_queue.get(timeout=0.2)
      except queue.Empty:
        if process.poll() is not None and not reader.is_alive():
          break
        continue

      if line is None:
        # None kertoo että tulosteen lukeminen on päättynyt
        finished = True
        continue

      output_lines.append(line)

      # Tarkistetaan testikierroksen eteneminen
      match = re.search(r"Loop\s+(\d+)/(\d+)", line, re.IGNORECASE)

      if match:
        # Päivitetään suoritettujen kierrosten määrä tulosterivin perusteella
        current_loop = int(match.group(1))
        loops_completed = max(
          loops_completed,
          min(loops, current_loop - 1)
        )

        percent = int((loops_completed / loops) * 100)

        send_progress(
          f"Suoritetaan kierrosta {current_loop}/{loops}",
          percent
        )

    # Odotetaan memtester-prosessin päättymistä
    exit_code = process.wait()
    result["details"]["exit_code"] = exit_code
    reader.join(timeout=2)

    output = "".join(output_lines)

    # Lasketaan testin kokonaiskesto
    elapsed = round(time.monotonic() - start_time, 2)

    # Lisätään testin lopputiedot raportoitaviin tietoihin
    result["details"].update({
      "exit_code": exit_code,
      "duration_seconds": elapsed,
      "output": output[-20000:]
    })

    # Paluuarvo 0 tarkoittaa onnistunutta muistitestiä
    if exit_code == 0:
      result["status"] = "PASS"
      result["message"] = (
        "RAM-muistin testikierrokset valmistuivat "
        "ilman havaittuja virheitä"
      )
      loops_completed = loops
      send_progress("Muistitesti valmis", 100)

    # Bitti 2 tai 4 tarkoittaa että testissä havaittiin muistivirheitä
    elif exit_code > 0 and exit_code & (2 | 4):
      result["status"]= "FAIL"
      result["message"] = (
        "Memtester havaitsi muistivirheitä"
      )

    # Bitti 1 tarkoittaa että muistin varaamisessa tai lukitsemisessa oli ongelma
    elif exit_code > 0 and exit_code & 1:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Muistin varaaminen tai lukitseminen "
        "epäonnistui"
      )

    # Muut paluuarvot käsitellään odottamattomana tuloksena
    else :
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Muistitesti päättyi odottamattomasti"
      )

  # Jos aikaraja ylittyy, pysäytetään testi ja tallennetaan tuloste
  except subprocess.TimeoutExpired:
    if process is not None:
      # Lopetetaan memtesterin prosessi
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      process.wait()
      reader.join(timeout=2)

      # Luetaan jonossa vielä olevat tulosterivit
      while not output_queue.empty():
        try:
          line = output_queue.get_nowait()
          if line is not None:
            output_lines.append(line)
        except queue.Empty:
          break

      result["details"]["output"] = (
        "".join(output_lines)
      )[-20000:]

    result["status"] = "WARNING"
    result["message"] = "Muistitestin aikaraja ylittyi"
    result["details"]["duration_seconds"] = round(time.monotonic() - start_time, 2)

  # Suoritusvirhe lisätään tuloksen viestiksi
  except OSError as error:
    result["status"] = "UNKNOWN"
    result["message"] = (
      f"Muistitestin suoritus epäonnistui: {error}"
    )

  # Palautetaan testin tulokset
  return result