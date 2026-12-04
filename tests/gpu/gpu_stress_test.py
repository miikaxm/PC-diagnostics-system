import os
import platform
import re
import shutil
import signal
import subprocess
import time

def run_gpu_stress_test():
  # Tulokset
  result = {
    "test_id": "gpu_stress",
    "test_name": "GPU Stress Test (glmark2)",
    "status": "UNKNOWN",
    "message": "",
    "details": {}
  }

  # Tarkistetaan ollaanko linuxissa
  if platform.system() != "Linux":
    result["message"] = "GPU-testi vaatii Linuxin"
    return result

  # Tarkistetaanko onko graafista työpöytäistuntoa
  session_type = os.environ.get(
    "XDG_SESSION_TYPE", ""
  ).lower()

  if not session_type:
    if os.environ.get("WAYLAND_DISPLAY"):
      session_type = "wayland"
    elif os.environ.get("DISPLAY"):
      session_type = "x11"

  # Valitaa työpöytäistunnolle sopiva glmark2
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

  for candidate in candidates:
    glmark2 = shutil.which(candidate)
    if glmark2 is not None:
      break

  if glmark2 is None:
    result["message"] = (
      "Graafiselle istunnolle sopivaa "
      "glmark2-ohjelmaa ei löytynyt"
    )
    return result

  # Varmistetaan yhteys graafiseen näyttöpalvelimeen
  if session_type == "wayland":
    if not os.environ.get("WAYLAND_DISPLAY"):
      result["message"] = (
        "Wayland-näyttöyhteyttä ei ole saatavilla"
      )
      return result
  elif not os.environ.get("DISPLAY"):
    result["message"] = (
      "X11-näyttöyhteyttä ei ole saatavilla"
    )
    return result

  # Suoritetaan glmark2 testisarjaa jatkuvasti rajatun ajan
  window_size = "800x600"
  stress_duration_seconds = 300
  shutdown_grace_seconds = 10

  command = [
    glmark2,
    "--size", window_size,
    "--run-forever"
  ]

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
    software_renderers = (
      "llvmpipe",
      "softpipe",
      "software rasterizer",
      "swrast"
    )

    is_software_renderer = (
      renderer is not None
      and any(
        name in renderer.lower()
        for name in software_renderers
      )
    )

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
    result["status"] = "UNKNOWN"
    result["message"] = (
      f"GPU-testin käynnistäminen epäonnistui: {error}"
    )

  except KeyboardInterrupt:
    # Käyttäjän keskeytys pysäyttää glmark2:n
    if process is not None:
      try:
        os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
        pass

      process.communicate()

    raise
  
  return result