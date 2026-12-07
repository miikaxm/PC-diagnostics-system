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
  # Tulokset
  result = {
    "test_id": "memory_stress",
    "test_name": "RAM Memory Test (memtester)",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # Checkataan ollaanko linuxissa
  if platform.system() != "Linux":
    result["message"] = "Muistitesti vaatii Linuxin"
    return result

  # Checkataan onko järjestelmänvaljovan oikeudet
  if os.geteuid() != 0:
    result["message"] = "Muistitesti vaatii järjestelmänvaljovan oikeudet"
    return result

  # etsitään ohjelma
  memtester = shutil.which("memtester")

  # Jos memtester ohjelmaa ei löydy
  if memtester is None or not os.path.isfile(memtester):
    result["message"] = "memtester-ohjelmaa ei löytynyt"
    return result

  #Tarkistetaan asetukset. Testikierrosten määrä
  if type(loops) is not int or not 1 <= loops <= 10:
    result["message"] = "Virheellinen testikierrosten määrä"
    return result

  # Aikaraja
  if type(timeout_seconds) is not int or not 60 <= timeout_seconds <= 7200:
    result["message"] = "Virheellinen aikaraja"
    return result

  # Tarkistetaan paljon ramia on käytettävissä
  memory = psutil.virtual_memory()
  available_mb = int(memory.available / (1024 ** 2))

  # Testiin 50% käytettävästä ramista
  safe_limit_mb = min(
    available_mb // 2,
    available_mb - 1024
  )

  if memory_mb is None:
    memory_mb = safe_limit_mb

  # Jos muistia ei ole tarpeeksi tai se ei palauta lukua niin ilmoitetaan.
  if type(memory_mb) is not int or memory_mb < 128:
    result["message"] = "Testiin ei ole riittävästi käytettävissä olevaa RAM-muistia"
    return result

  # Jos muisti ylittää turvarajan ilmoitetaan
  if memory_mb > safe_limit_mb:
    result["message"] = "Valittu muistimäärä ylittää turvallisuusrajan"
    return result

  # Komento memtesterille
  command = [
    memtester,
    f"{memory_mb}M",
    str(loops)
  ]

  # Tulosten tiedot alustavasti
  result["details"]= {
    "memory_mb": memory_mb,
    "available_memory_mb": available_mb,
    "loops": loops,
    "timeout_seconds": timeout_seconds,
    "exit_code": None,
    "duration_seconds": None,
    "output": ""
  }

  # Alustetaan process muuttuja ja aloitus aika
  process = None
  start_time = time.monotonic()

  # Ajetaan komento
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

    # Luetaan tulostetta erilisessä säikeessä
    output_queue = queue.Queue()

    def read_output():
      for line in process.stdout:
        output_queue.put(line)
      output_queue.put(None)

    reader = threading.Thread(target=read_output, daemon=True)
    reader.start()

    output_lines = []
    finished = False
    loops_completed = 0

    # Päivitetään etenemistiedot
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

    # Luetaan tulostetta testin aikana
    while not finished:
      if time.monotonic() - start_time >= timeout_seconds:
        raise subprocess.TimeoutExpired(command, timeout_seconds)

      try:
        line = output_queue.get(timeout=0.2)
      except queue.Empty:
        if process.poll() is not None and not reader.is_alive():
          break
        continue

      if line is None:
        finished = True
        continue

      output_lines.append(line)

      # Tarkistetaan testikierroksen eteneminen
      match = re.search(r"Loop\s+(\d+)/(\d+)", line, re.IGNORECASE)

      if match:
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

    # Odotetaan prosessin päättymistä
    exit_code = process.wait()
    result["details"]["exit_code"] = exit_code
    reader.join(timeout=2)

    output = "".join(output_lines)

    # Testiin kulunut aika
    elapsed = round(time.monotonic() - start_time, 2)

    # Päivitetään tiedot
    result["details"].update({
      "exit_code": exit_code,
      "duration_seconds": elapsed,
      "output": output[-20000:]
    })

    # Jos exit_code on 0 niin kaikki OK
    if exit_code == 0:
      result["status"] = "PASS"
      result["message"] = (
        "RAM-muistin testikierrokset valmistuivat "
        "ilman havaittuja virheitä"
      )
      loops_completed = loops
      send_progress("Muistitesti valmis", 100)

    # Jos exit coden bitti 2 tai 4 on asetettu niin testissä havaittiin muistivirheitä
    elif exit_code > 0 and exit_code & (2 | 4):
      result["status"]= "FAIL"
      result["message"] = (
        "Memtester havaitsi muistivirheitä"
      )

    # Jos exit coden bitti 1 on asetettu niin testissä havaittiin muistin varaamiseen tai lukitsemiseen liittyviä ongelmia
    elif exit_code > 0 and exit_code & 1:
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Muistin varaaminen tai lukitseminen "
        "epäonnistui"
      )

    # Muulloin ilmoitetaan että muistitesti päättyi odottamattomasti
    else :
      result["status"] = "UNKNOWN"
      result["message"] = (
        "Muistitesti päättyi odottamattomasti"
      )

  # Jos ylitetään aikaraja keskeytetään prosessi
  except subprocess.TimeoutExpired:
    if process is not None:
      # Lopetetaan memtesterin prosessi
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      process.wait()
      reader.join(timeout=2)

      # Kerätään vielä lukematta olevat tulosteet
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

  # OsError käsittely
  except OSError as error:
    result["status"] = "UNKNOWN"
    result["message"] = (
      f"Muistitestin suoritus epäonnistui: {error}"
    )

  # Palautetaan testin tulokset
  return result