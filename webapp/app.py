import threading
from datetime import datetime
from uuid import uuid4
from flask import Flask, jsonify, render_template, request, send_file

# Funktio importit test_manager tiedostosta
from engine.test_manager import (
  TESTS,
  run_tests,
  save_test_results
)

# Funktio importit storage_devices tiedostosta
from engine.storage_devices import (
  list_smart_disks,
  get_selected_disk
)

# Funktio importit database tiedostosta
from engine.database import (
  save_test_run,
  list_test_runs,
  get_test_run,
  delete_test_run
)

from engine.inventory import collect_hardware_info
from engine.diagnosis import analyze_test_run
from engine.pdf_report import create_pdf_report

from engine.database import (
  save_diagnosis,
  get_diagnosis
)

# Luodaan Flask-sovellus
app = Flask(__name__)

# Käyttöliittymässä näytettävät testien nimet
TEST_NAMES = {
  "cpu": "Prosessorin perustiedot",
  "memory": "RAM-muistin perustiedot",
  "smart": "Tallennuslevyn SMART-tarkistus",
  "cpu_stress": "CPU-kuormitustesti",
  "memory_stress": "RAM-muistitesti",
  "temperature": "Lämpötilojen tarkistus",
  "gpu_stress": "GPU-kuormitustesti",
  "battery": "Akun kuntotesti"
}

# Yhden testiajon tila
test_state = {
  "status": "idle",
  "selected_tests": [],
  "current_test": None,
  "current_progress": None,
  "completed": 0,
  "total": 0,
  "results": [],
  "run_id": None,
  "saved_file": None,
  "database_saved": False,
  "database_error": None,
  "error": None
}

# Estetään testiajon tilan samanaikainen muuttaminen
state_lock = threading.Lock()

# Muodostetaan testit ja SMART-levykohtaiset työtehtävät
def build_test_jobs(selected_tests, smart_device):
  # Muodostetaan jokaiselle testille oma suoritettava työ
  jobs = []
  disk_ids = []

  # Jos SMART-testi on valittu niin selvitetään testattavat levyt
  if "smart" in selected_tests:
    if smart_device == "__all__":
      # Haetaan kaikki sallitut levyt
      disks = list_smart_disks()

      # Käydään läpi levyt ja lisätään niiden id:t listaan
      for disk in disks:
        disk_id = disk.get("id")

        # Jos levyltä ei löydy id:tä niin ohitetaan se
        if not disk_id:
          continue
        
        # Haetaan valittu levy ja sen id
        selected_disk = get_selected_disk(disk_id)
        selected_id = selected_disk.get("id")

        # Lisätään levy listaan jos sille löytyi tunniste
        if selected_id:
          disk_ids.append(selected_id)

      # Poistetaan mahdolliset kaksoisvalinnat
      disk_ids = list(dict.fromkeys(disk_ids))

    elif smart_device:
      # Tarkistetaan myös yksittäinen valittu levy
      selected_disk = get_selected_disk(smart_device)
      selected_id = selected_disk.get("id")

      if selected_id:
        # Tallennetaan levyn tunniste testin käynnistystä varten
        disk_ids.append(selected_id)

    # SMART-testiä ei voida ajaa, jos yhtään levyä ei löytynyt
    if not disk_ids:
      raise ValueError("SMART-testille ei löytynyt valittuja levyjä")

  # Muut testit suoritetaan kerran ja SMART jokaiselle levylle
  for test_name in selected_tests:
    if test_name == "smart":
      for disk_id in disk_ids:
        jobs.append((test_name, disk_id))
    else:
      jobs.append((test_name, None))

  return jobs

def execute_tests(test_jobs, run_id, timestamp, memory_loops, cpu_duration_minutes, gpu_duration_minutes, memory_mb=None):
  # Lista testien tuloksille
  results = []

  try:
    # Käydään käyttäjän valitsemat testit läpi
    for test_name, disk_id in test_jobs:

      # Päivitetään parhaillaan suoritettava testi
      with state_lock:
        test_state["current_test"] = test_name
        test_state["current_progress"] = None

      # Päivitetään testin etenemistiedot
      def update_progress(progress):
        # Säilytetään uusimman testin eteneminen jaettuun tilaan
        with state_lock:
          test_state["current_progress"] = progress

      # Suoritetaan testi lukituksen ulkopuolella
      test_run = run_tests(
        [test_name],
        smart_device=disk_id,
        progress_callback=update_progress if test_name == "memory_stress" else None,
        memory_loops=memory_loops if test_name == "memory_stress" else None,
        cpu_duration_minutes=cpu_duration_minutes,
        gpu_duration_minutes=gpu_duration_minutes,
        memory_mb=memory_mb if test_name == "memory_stress" else None
      )

      # Tallennetaan SMART-tulokseen tieto testatusta levystä
      if test_name == "smart":
        for result in test_run["results"]:
          details = result.get("details")

          if not isinstance(details, dict):
            details = {}

          details.setdefault("device", disk_id)
          result["details"] = details

          result["test_name"] = (
            f'{result.get("test_name", "Storage SMART Health")} '
            f'({disk_id})'
          )

      results.extend(test_run["results"])

      # Päivitetään valmistuneiden testien määrä
      with state_lock:
        test_state["results"] = list(results)
        test_state["completed"] += 1
        test_state["current_progress"] = None

    # Yhdistetään kaikkien testien tulokset
    combined_run = {
      "run_id": run_id,
      "timestamp": timestamp,
      "results": results
    }

    # Muodostetaan diagnoosi kaikista testituloksista
    try:
      diagnosis = analyze_test_run(combined_run)

    except Exception as error:
      diagnosis = {
        "run_id": run_id,
        "status": "UNKNOWN",
        "summary": (
          f"Diagnoosin muodostaminen epäonnistui: {error}"
        ),
        "findings": []
      }

    combined_run["diagnosis"] = diagnosis
  
    # Tallennetaan tulokset JSON-tiedostoon
    filename = None

    try:
      filename = save_test_results(combined_run)

    except Exception as error:
      print(
        f"JSON-tulosten tallentaminen epäonnistui: {error}"
      )

    # Haetaan testattavan tietokoneen laitteistotiedot
    try:
      hardware_info = collect_hardware_info()

    except Exception as error:
      hardware_info = {}
      print(
        f"Laitteistotietojen haku epäonnistui: {error}"
      )

    # Tallennetaan testikerta tietokantaan
    database_saved = False
    database_error = None

    try:
      save_test_run(
        combined_run,
        hardware_info=hardware_info
      )

      database_saved = True

    except Exception as error:
      database_error = str(error)
      print(
        f"Testitulosten tallentaminen tietokantaan epäonnistui: {error}"
      )

    # Tallennetaan diagnoosi erillisenä toimintona
    if database_saved:
      # Tallennetaan diagnoosi vasta kun testikerta on tallentunut onnistuneesti
      try:
        save_diagnosis(
          run_id,
          diagnosis
        )

      except Exception as error:
        database_error = (
          "Testitulokset tallentuivat, mutta diagnoosin "
          f"tallentaminen epäonnistui: {error}"
        )

        print(database_error)

    # Merkitään koko testiajo valmistuneeksi
    with state_lock:
      test_state["status"] = "finished"
      test_state["current_test"] = None
      test_state["current_progress"] = None
      test_state["saved_file"] = (
        str(filename) if filename is not None else None
      )
      test_state["database_saved"] = database_saved
      test_state["database_error"] = database_error

  except Exception as error:
    # Jos testiajo epäonnistuu, tallennetaan virhe
    with state_lock:
      test_state["status"] = "error"
      test_state["current_test"] = None
      test_state["current_progress"] = None
      test_state["error"] = str(error)


@app.route("/")
def index():
  # Näyttää kotisivun
  tests = [
    {
      "id": test_id,
      "name": TEST_NAMES.get(test_id, test_id)
    }
    for test_id in TESTS
  ]

  # Välitetään testien nimet sivupohjaan
  return render_template("index.html", tests=tests)

@app.route("/api/start", methods=["POST"])
def start_tests():
  # Käynnistää testit jotka käyttäjä valitsee
  # Luetaan selaimen lähettämä JSON-pyyntö
  data = request.get_json(silent=True)

  # Pyyntö pitää olla JSON-objekti
  if not isinstance(data, dict):
    return jsonify({
      "error": "Virheellinen pyyntö"
    }), 400

  selected = data.get("selected_tests")

  # Valittujen testien täytyy olla listassa
  if not isinstance(selected, list) or not selected:
    return jsonify({
      "error": "Valitse vähintään yksi testi."
    }), 400

  # Hyväksytään vain testien oikeat nimet
  if any(
    not isinstance(name, str) or name not in TESTS
    for name in selected
  ):
    return jsonify({
      "error": "Tuntematon testi valinassa"
    }), 400

  # RAM-testin oletuskierrosmäärä
  memory_loops = 4

  if "memory_stress" in selected:
    memory_loops = data.get("memory_loops", 4)

    if type(memory_loops) is not int or not 1 <= memory_loops <= 4:
      return jsonify({
        "error": "RAM-testin kierrosmäärän pitää olla kokonaisluku väliltä 1–4"
      }), 400

  # RAM-testin muistimäärä muunnetaan myöhemmin megatavuiksi
  memory_mb = None

  if "memory_stress" in selected:
    memory_gib = data.get("memory_gib")

    if memory_gib is not None:
      valid_memory = (
        type(memory_gib) in (int, float)
        and 0.5 <= memory_gib <= 512
        and (memory_gib * 2) % 1 == 0
      )

      # Muistimäärän pitää olla sallituissa rajoissa puolen GiB:n tarkkuudella
      if not valid_memory:
        return jsonify({
          "error": (
            "RAM-testin muistimäärän pitää olla "
            "0,5–512 GiB puolen GiB:n välein"
          )
        }), 400

      memory_mb = int(memory_gib * 1024)
  # CPU-testin kesto
  cpu_duration_minutes = 5

  if "cpu_stress" in selected:
    cpu_duration_minutes = data.get("cpu_duration_minutes", 5)

    if type(cpu_duration_minutes) is not int or not 1 <= cpu_duration_minutes <= 30:
      return jsonify({
        "error": "CPU-testin keston pitää olla kokonaisluku väliltä 1–30"
      }), 400

  # GPU-testin kesto
  gpu_duration_minutes = 5

  if "gpu_stress" in selected:
    gpu_duration_minutes = data.get("gpu_duration_minutes", 5)

    if type(gpu_duration_minutes) is not int or not 1 <= gpu_duration_minutes <= 30:
      return jsonify({
        "error": "GPU-testin keston pitää olla kokonaisluku väliltä 1–30"
      }), 400

  run_id = str(uuid4())
  timestamp = datetime.now().astimezone().isoformat()
  smart_device = None

  if "smart" in selected:
    smart_device = data.get("smart_device")

  # Muodostetaan testit ja SMART-testin levykohtaiset suoritukset
  try:
    test_jobs = build_test_jobs(selected, smart_device)

  except ValueError as error:
    return jsonify({
      "error": str(error)
    }), 400

  except (OSError, RuntimeError) as error:
    return jsonify({
      "error": f"Levyjen tunnistus epäonnistui: {error}"
    }), 503

  with state_lock:
    if test_state["status"] == "running":
      return jsonify({
        "error": "Testisarja on jo käynnissä"
      }), 409

    # Alustetaan uuden testiajon tiedot
    test_state.update({
      "status": "running",
      "selected_tests": [
        name for name, disk_id in test_jobs
      ],
      "current_test": None,
      "current_progress": None,
      "completed": 0,
      "total": len(test_jobs),
      "results": [],
      "run_id": run_id,
      "saved_file": None,
      "database_saved": False,
      "database_error": None,
      "error": None
    })

    # Suoritetaan testit erillisessä säikeessä, jotta pyyntö palautuu heti
    worker = threading.Thread(
      target=execute_tests,
      args=(test_jobs, run_id, timestamp, memory_loops, cpu_duration_minutes, gpu_duration_minutes, memory_mb),
      daemon=True
    )

    worker.start()

  return jsonify({
    "message": "Testit käynnistetty",
    "run_id": run_id
  }), 202

@app.route("/api/status")
def get_status():
  # Palauttaa testien tilan selaimessa
  with state_lock:
    # Luodaan kopio tilasta lukituksen sisällä
    current_state = {
      "status": test_state["status"],
      "selected_tests": list(test_state["selected_tests"]),
      "current_test": test_state["current_test"],
      "current_progress": test_state["current_progress"],
      "completed": test_state["completed"],
      "total": test_state["total"],
      "results": list(test_state["results"]),
      "run_id": test_state["run_id"],
      "saved_file": test_state["saved_file"],
      "database_saved": test_state["database_saved"],
      "database_error": test_state["database_error"],
      "error": test_state["error"]
    }

  return jsonify(current_state)


# Laitteen tietojen haku
@app.route("/api/hardware")
def get_hardware():
  try:
    # Haetaan laitteiston keräysfunktio enginestä
    from engine.inventory import collect_hardware_info

    # Kerätään laitteistotiedot ja palautetaan ne selaimelle
    information = collect_hardware_info()
    return jsonify(information)

  # Jos tietojen haku epäonnistuu, palautetaan virheilmoitus
  except Exception as error:
    return jsonify({
      "error": f"Laitteistotietoja ei saatu: {error}"
    }), 503


# Käytettävissä olevien levyjen haku
@app.route("/api/disks")
def get_disks():
  # Haetaan levyt, jotka käyttäjä voi valita SMART-testiin
  try:
    disks = list_smart_disks()

    return jsonify({
      "disks": disks
    })

  except Exception as error:
    return jsonify({
      "error": f"Levyjä ei saatu tunnistettua: {error}"
    }), 503

@app.route("/api/history")
def get_history():
  try:
    # Haetaan viimeisimmät tallennetut testikerrat
    runs = list_test_runs(limit=50)

    return jsonify({
      "runs": runs
    })

  except Exception as error:
    return jsonify({
      "error": f"Testihistoriaa ei saatu haettua: {error}"
    }), 503

@app.route("/api/history/<run_id>")
def get_history_details(run_id):
  try:
    # Haetaan yksi testikerta tunnisteen perusteella
    test_run = get_test_run(run_id)

    # Palautetaan virhe, jos testikertaa ei löydy
    if test_run is None:
      return jsonify({
        "error": "Testikertaa ei löytynyt"
      }), 404

    # Haetaan tallennettu diagnoosi tai muodostetaan se tarvittaessa uudelleen
    test_run["diagnosis"] = (
      get_diagnosis(run_id)
      or analyze_test_run(test_run)
    )

    return jsonify(test_run)

  except Exception as error:
    return jsonify({
      "error": f"Testikerran tietoja ei saatu haettua: {error}"
    }), 503

@app.route("/api/history/<run_id>/report")
def download_history_report(run_id):
  try:
    # Haetaan testitulokset PDF-raporttia varten
    test_run = get_test_run(run_id)

    # Raporttia ei voida muodostaa jos testikertaa ei löydy
    if test_run is None:
      return jsonify({
        "error": "Testikertaa ei löytynyt"
      }), 404

    # Käytetään tallennettua diagnoosia tai analysoidaan tulokset uudelleen
    diagnosis = (
      get_diagnosis(run_id)
      or analyze_test_run(test_run)
    )

    # Muodostetaan PDF muistissa olevaksi tiedostoksi
    pdf_file = create_pdf_report(
      test_run,
      diagnosis
    )

    return send_file(
      pdf_file,
      mimetype="application/pdf",
      as_attachment=True,
      download_name="pc-diagnostics-report.pdf",
      max_age=0
    )

  except Exception as error:
    return jsonify({
      "error": f"PDF-raportin muodostaminen epäonnistui: {error}"
    }), 503

@app.route("/api/history/<run_id>", methods=["DELETE"])
def delete_history_run(run_id):
  try:
    # Poistetaan valittu testikerta tietokannasta
    deleted = delete_test_run(run_id)

    # Ilmoitetaan jos poistettavaa testikertaa ei löytynyt
    if not deleted:
      return jsonify({
        "error": "Testikertaa ei löytynyt"
      }), 404

    return jsonify({
      "message": "Testikerta poistettu"
    })

  except Exception as error:
    return jsonify({
      "error": f"Testikertaa ei voitu poistaa: {error}"
    }), 503

if __name__ == "__main__":
  # Käynnistetään Flask vain kun tätä tiedostoa ajetaan suoraan
  app.run(
    host="127.0.0.1",
    port=5000,
    debug=False,
    use_reloader=False
  )