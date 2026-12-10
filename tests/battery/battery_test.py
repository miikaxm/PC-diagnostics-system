import platform
from pathlib import Path

POWER_SUPPLY_PATH = Path("/sys/class/power_supply")

BATTERY_WARNING_HEALTH_PERCENT = 80.0

def read_text(file_path):
  """Lukee järjestelmätiedoston tekstinä."""

  try:
    return file_path.read_text(
      encoding="utf-8"
    ).strip()

  except (OSError, UnicodeError):
    return None

def read_integer(file_path, allow_negative=False):
  """Lukee järjestelmätiedoston kokonaislukuna."""

  value = read_text(file_path)

  if value is None:
    return None

  try:
    number = int(value)

    if not allow_negative and number < 0:
      return None

    return number

  except ValueError:
    return None

def read_percentage(file_path):
  """Lukee prosenttiarvon väliltä 0–100."""

  value = read_integer(file_path)

  if value is None or not 0 <= value <= 100:
    return None

  return value

def micro_to_base_unit(value, divisor=1_000_000):
  """Muuntaa mikro-yksiköt tavallisiin yksiköihin."""

  if value is None:
    return None

  return round(value / divisor, 3)

def calculate_health(full_capacity, design_capacity):
  """Laskee kapasiteettiin perustuvan kuntoarvion."""

  if (
    full_capacity is None
    or design_capacity is None
    or design_capacity <= 0
    or full_capacity < 0
  ):
    return None

  return round(
    full_capacity / design_capacity * 100,
    1
  )

def calculate_charge_percent(current_capacity, full_capacity):
  """Laskee varaustason kapasiteettitiedoista."""

  if (
    current_capacity is None
    or full_capacity is None
    or full_capacity <= 0
    or current_capacity < 0
  ):
    return None

  percentage = round(
    current_capacity / full_capacity * 100,
    1
  )

  if not 0 <= percentage <= 100:
    return None

  return percentage

def get_health_alerts(health_status):
  """Tarkistaa akun ilmoittaman terveystilan."""

  if not health_status:
    return [], False

  normalized = " ".join(
    health_status.lower().split()
  )

  if normalized in ("good", "unknown", "n/a"):
    return [], False

  if normalized == "dead":
    return [
      "Akun ohjain ilmoittaa terveystilaksi Dead."
    ], True

  warning_statuses = {
    "overheat",
    "over voltage",
    "under voltage",
    "unspecified failure",
    "cold",
    "watchdog timer expire",
    "safety timer expire",
    "over current",
    "calibration required",
    "warm",
    "hot",
    "blown fuse",
    "cell imbalance"
  }

  if normalized in warning_statuses:
    return [
      f"Akun ilmoittama terveystila: {health_status}."
    ], False

  # Tuntematonta terveystilaa ei tulkita viaksi.
  return [], False

def read_battery(battery_path):
  """Lukee yhden akun kaikki saatavilla olevat tiedot."""

  present_value = read_integer(
    battery_path / "present"
  )

  # Jos present-tietoa ei ole, Linuxin rajapinnan mukaan
  # akkua pidetään läsnä olevana.
  battery_present = (
    present_value != 0
    if present_value is not None
    else True
  )

  if not battery_present:
    return {
      "name": battery_path.name,
      "battery_present": False
    }

  # Kapasiteettitiedot energia-arvoina.
  energy_now_raw = read_integer(
    battery_path / "energy_now"
  )

  energy_full_raw = read_integer(
    battery_path / "energy_full"
  )

  energy_design_raw = read_integer(
    battery_path / "energy_full_design"
  )

  # Kapasiteettitiedot sähkövarauksena.
  charge_now_raw = read_integer(
    battery_path / "charge_now"
  )

  charge_full_raw = read_integer(
    battery_path / "charge_full"
  )

  charge_design_raw = read_integer(
    battery_path / "charge_full_design"
  )

  # Kapasiteetin mittauksen virhemarginaali.
  capacity_error_margin = read_percentage(
    battery_path / "capacity_error_margin"
  )

  # Lasketaan kapasiteettikunto ensisijaisesti energiatiedoista.
  capacity_health = calculate_health(
    energy_full_raw,
    energy_design_raw
  )

  health_source = (
    "energy" if capacity_health is not None else None
  )

  # Käytetään sähkövaraustietoja varavaihtoehtona.
  if capacity_health is None:
    capacity_health = calculate_health(
      charge_full_raw,
      charge_design_raw
    )

    if capacity_health is not None:
      health_source = "charge"

  # Virhemarginaali 100 % tarkoittaa, ettei kapasiteettiarvoihin
  # voi luottaa kuntoarvion perustana.
  if capacity_error_margin == 100:
    capacity_health_for_assessment = None
  else:
    capacity_health_for_assessment = capacity_health

  # Valmistajan oma terveystila.
  vendor_state_of_health = read_percentage(
    battery_path / "state_of_health"
  )

  # Kapasiteettilaskua käytetään ensisijaisesti, jos se on
  # käytettävissä ja mittauksen virhemarginaali sallii sen.
  # Valmistajan SoH toimii varatietona.
  if capacity_health_for_assessment is not None:
    health_percent = capacity_health_for_assessment

  elif vendor_state_of_health is not None:
    health_percent = vendor_state_of_health
    health_source = "vendor_state_of_health"

  else:
    health_percent = None
    health_source = None

  # Varaustaso.
  charge_percent = read_percentage(
    battery_path / "capacity"
  )

  if charge_percent is None:
    if energy_full_raw is not None:
      charge_percent = calculate_charge_percent(
        energy_now_raw,
        energy_full_raw
      )

    elif charge_full_raw is not None:
      charge_percent = calculate_charge_percent(
        charge_now_raw,
        charge_full_raw
      )

  # Lataussyklit. Nolla tarkoittaa, ettei tietoa ole saatavilla.
  cycle_count = read_integer(
    battery_path / "cycle_count"
  )

  if cycle_count == 0:
    cycle_count = None

  # Akun lämpötila.
  # Linux ilmoittaa lämpötilan kymmenesosa-asteina.
  temp_raw = read_integer(
    battery_path / "temp",
    allow_negative=True
  )

  temperature_c = (
    round(temp_raw / 10, 1)
    if temp_raw is not None
    else None
  )

  temp_alert_max_raw = read_integer(
    battery_path / "temp_alert_max",
    allow_negative=True
  )

  temp_alert_min_raw = read_integer(
    battery_path / "temp_alert_min",
    allow_negative=True
  )

  temp_max_raw = read_integer(
    battery_path / "temp_max",
    allow_negative=True
  )

  temp_min_raw = read_integer(
    battery_path / "temp_min",
    allow_negative=True
  )

  def temperature_value(raw_value):
    if raw_value is None:
      return None

    return round(raw_value / 10, 1)

  temp_alert_max_c = temperature_value(
    temp_alert_max_raw
  )

  temp_alert_min_c = temperature_value(
    temp_alert_min_raw
  )

  temp_max_c = temperature_value(temp_max_raw)
  temp_min_c = temperature_value(temp_min_raw)

  # Lämpötilapoikkeamat arvioidaan vain laitteen ilmoittamien
  # hälytysrajojen perusteella.
  temperature_alerts = []

  if temperature_c is not None:
    if (
      temp_alert_max_c is not None
      and temperature_c >= temp_alert_max_c
    ):
      temperature_alerts.append(
        f"Akun lämpötila {temperature_c} °C "
        f"saavutti ylärajan {temp_alert_max_c} °C."
      )

    if (
      temp_alert_min_c is not None
      and temperature_c <= temp_alert_min_c
    ):
      temperature_alerts.append(
        f"Akun lämpötila {temperature_c} °C "
        f"saavutti alarajan {temp_alert_min_c} °C."
      )

  # Valmistajan ilmoittama terveystila.
  health_status = read_text(
    battery_path / "health"
  )

  health_alerts, fatal_health_issue = get_health_alerts(
    health_status
  )

  # Kapasiteettiin perustuva kuntoarvio.
  if (
    health_percent is not None
    and health_percent < BATTERY_WARNING_HEALTH_PERCENT
  ):
    health_alerts.append(
      f"Akun kuntoarvio on {health_percent} %, "
      f"varoitusraja on {BATTERY_WARNING_HEALTH_PERCENT} %."
    )

  # Valmistajan ilmoittama SoH tarkistetaan erikseen.
  if (
    vendor_state_of_health is not None
    and vendor_state_of_health < BATTERY_WARNING_HEALTH_PERCENT
  ):
    health_alerts.append(
      f"Valmistajan ilmoittama akun SoH on "
      f"{vendor_state_of_health} %."
    )

  # Jos kapasiteettimittauksen virhemarginaali on 100 %,
  # mittaustietoa ei käytetä luotettavana kuntoarviona.
  measurement_warnings = []

  if capacity_error_margin == 100:
    measurement_warnings.append(
      "Kapasiteettimittauksen virhemarginaali on 100 %. "
      "Kapasiteettiin perustuvaa kuntoarviota ei käytetä."
    )

  # Sisäinen resistanssi ilmoitetaan mikro-ohmeina.
  # Muutetaan se milli-ohmeiksi.
  resistance_raw = read_integer(
    battery_path / "internal_resistance"
  )

  resistance_milliohm = (
    round(resistance_raw / 1000, 3)
    if resistance_raw is not None
    else None
  )

  # Jännite mikrovoltteina -> voltteina.
  voltage_now_raw = read_integer(
    battery_path / "voltage_now"
  )

  voltage_now_v = micro_to_base_unit(
    voltage_now_raw
  )

  voltage_avg_raw = read_integer(
    battery_path / "voltage_avg"
  )

  voltage_avg_v = micro_to_base_unit(
    voltage_avg_raw
  )

  # Virta mikroampeereina -> ampeereina.
  # Virran etumerkki säilytetään: positiivinen lataus,
  # negatiivinen purkautuminen.
  current_now_raw = read_integer(
    battery_path / "current_now",
    allow_negative=True
  )

  current_avg_raw = read_integer(
    battery_path / "current_avg",
    allow_negative=True
  )

  current_now_a = micro_to_base_unit(
    current_now_raw
  )

  current_avg_a = micro_to_base_unit(
    current_avg_raw
  )

  # Lasketaan hetkellinen teho jännitteen ja virran perusteella.
  power_w = None
  power_direction = None

  if voltage_now_v is not None and current_now_a is not None:
    power_w = round(
      voltage_now_v * current_now_a,
      3
    )

    if current_now_a > 0:
      power_direction = "Charging"

    elif current_now_a < 0:
      power_direction = "Discharging"

    else:
      power_direction = "No current"

  # Arvioidut jäljellä olevat ajat sekunteina.
  time_to_empty_seconds = read_integer(
    battery_path / "time_to_empty_now"
  )

  time_to_full_seconds = read_integer(
    battery_path / "time_to_full_now"
  )

  time_to_empty_minutes = (
    round(time_to_empty_seconds / 60, 1)
    if time_to_empty_seconds
    else None
  )

  time_to_full_minutes = (
    round(time_to_full_seconds / 60, 1)
    if time_to_full_seconds
    else None
  )

  # Akun aitoustieto, jos saatavilla.
  authentic_raw = read_integer(
    battery_path / "authentic"
  )

  authentic = (
    bool(authentic_raw)
    if authentic_raw in (0, 1)
    else None
  )

  return {
    "name": battery_path.name,
    "battery_present": True,

    "manufacturer": read_text(
      battery_path / "manufacturer"
    ),

    "model": read_text(
      battery_path / "model_name"
    ),

    "serial_number": read_text(
      battery_path / "serial_number"
    ),

    "technology": read_text(
      battery_path / "technology"
    ),

    "battery_status": read_text(
      battery_path / "status"
    ),

    "health_status": health_status,

    "health_percent": health_percent,
    "health_source": health_source,
    "capacity_health_percent": capacity_health_for_assessment,
    "vendor_state_of_health_percent": vendor_state_of_health,

    "charge_percent": charge_percent,

    "energy_now_wh": micro_to_base_unit(energy_now_raw),
    "energy_full_wh": micro_to_base_unit(energy_full_raw),
    "energy_full_design_wh": micro_to_base_unit(
      energy_design_raw
    ),

    "charge_now_ah": micro_to_base_unit(charge_now_raw),
    "charge_full_ah": micro_to_base_unit(charge_full_raw),
    "charge_full_design_ah": micro_to_base_unit(
      charge_design_raw
    ),

    "capacity_error_margin_percent": capacity_error_margin,

    "cycle_count": cycle_count,

    "temperature_c": temperature_c,
    "temp_alert_max_c": temp_alert_max_c,
    "temp_alert_min_c": temp_alert_min_c,
    "temp_max_c": temp_max_c,
    "temp_min_c": temp_min_c,

    "internal_resistance_milliohm": resistance_milliohm,

    "voltage_now_v": voltage_now_v,
    "voltage_avg_v": voltage_avg_v,

    "current_now_a": current_now_a,
    "current_avg_a": current_avg_a,

    "power_w": power_w,
    "power_direction": power_direction,

    "time_to_empty_minutes": time_to_empty_minutes,
    "time_to_full_minutes": time_to_full_minutes,

    "authentic": authentic,

    "health_alerts": health_alerts,
    "temperature_alerts": temperature_alerts,
    "measurement_warnings": measurement_warnings,

    "fatal_health_issue": fatal_health_issue
  }

def run_battery_test(power_supply_path=None):
  """Suorittaa akun kattavan kuntotarkistuksen."""

  result = {
    "test_id": "battery",
    "test_name": "Battery Health Test",
    "status": "UNKNOWN",
    "message": "",
    "details": {
      "battery_present": False,
      "health_percent": None,
      "capacity_health_percent": None,
      "vendor_state_of_health_percent": None,
      "charge_percent": None,
      "batteries": [],
      "health_alerts": [],
      "temperature_alerts": [],
      "measurement_warnings": []
    }
  }

  if platform.system() != "Linux":
    result["message"] = (
      "Akun kuntotesti vaatii Linuxin"
    )
    return result

  if power_supply_path is None:
    power_supply_path = POWER_SUPPLY_PATH

  power_supply_path = Path(power_supply_path)

  try:
    power_supplies = list(
      power_supply_path.iterdir()
    )

  except OSError as error:
    result["message"] = (
      f"Akun tietoja ei voitu lukea: {error}"
    )
    return result

  # Etsitään vain akkutyyppiset laitteet.
  battery_paths = []

  for supply_path in sorted(power_supplies):
    supply_type = read_text(
      supply_path / "type"
    )

    if supply_type is not None:
      if supply_type.lower() == "battery":
        battery_paths.append(supply_path)

    elif supply_path.name.upper().startswith("BAT"):
      battery_paths.append(supply_path)

  if not battery_paths:
    result["message"] = (
      "Akkua ei tunnistettu järjestelmästä"
    )
    return result

  batteries = []

  for battery_path in battery_paths:
    batteries.append(
      read_battery(battery_path)
    )

  present_batteries = [
    battery
    for battery in batteries
    if battery.get("battery_present") is True
  ]

  result["details"]["batteries"] = batteries

  if not present_batteries:
    result["message"] = (
      "Akkulaitteita löytyi, mutta akkua ei havaittu asennettuna"
    )
    return result

  result["details"]["battery_present"] = True

  # Kerätään kaikista akuista saatavilla olevat kuntoarviot.
  assessed_batteries = [
    battery
    for battery in present_batteries
    if battery.get("health_percent") is not None
  ]

  unassessed_batteries = [
    battery["name"]
    for battery in present_batteries
    if battery.get("health_percent") is None
  ]

  result["details"]["unassessed_batteries"] = (
    unassessed_batteries
  )

  # Kapasiteettiin perustuvat arviot erikseen.
  capacity_health_values = [
    battery["capacity_health_percent"]
    for battery in present_batteries
    if battery.get("capacity_health_percent") is not None
    and battery.get("capacity_error_margin_percent") != 100
  ]

  vendor_health_values = [
    battery["vendor_state_of_health_percent"]
    for battery in present_batteries
    if battery.get("vendor_state_of_health_percent") is not None
  ]

  if capacity_health_values:
    overall_capacity_health = min(
      capacity_health_values
    )
  else:
    overall_capacity_health = None

  if vendor_health_values:
    overall_vendor_health = min(
      vendor_health_values
    )
  else:
    overall_vendor_health = None

  # Kokonaiskunto valitaan heikoimman arvioitavissa olevan akun mukaan.
  health_values = [
    battery["health_percent"]
    for battery in assessed_batteries
  ]

  overall_health = (
    min(health_values)
    if health_values
    else None
  )

  result["details"]["health_percent"] = overall_health
  result["details"]["capacity_health_percent"] = (
    overall_capacity_health
  )
  result["details"]["vendor_state_of_health_percent"] = (
    overall_vendor_health
  )

  if capacity_health_values and vendor_health_values:
    result["details"]["health_source"] = "capacity_and_vendor"

  elif capacity_health_values:
    result["details"]["health_source"] = "capacity_ratio"

  elif vendor_health_values:
    result["details"]["health_source"] = "vendor_state_of_health"

  else:
    result["details"]["health_source"] = None

  # Kerätään hälytykset ja mittauksen puutteet.
  health_alerts = []
  temperature_alerts = []
  measurement_warnings = []

  for battery in present_batteries:
    name = battery["name"]

    for alert in battery.get("health_alerts", []):
      health_alerts.append(
        f"{name}: {alert}"
      )

    for alert in battery.get("temperature_alerts", []):
      temperature_alerts.append(
        f"{name}: {alert}"
      )

    for warning in battery.get("measurement_warnings", []):
      measurement_warnings.append(
        f"{name}: {warning}"
      )

  result["details"]["health_alerts"] = health_alerts
  result["details"]["temperature_alerts"] = temperature_alerts
  result["details"]["measurement_warnings"] = measurement_warnings

  fatal_issue = any(
    battery.get("fatal_health_issue") is True
    for battery in present_batteries
  )

  # Nostetaan yhden akun mittaustiedot myös päädetaljeihin.
  # Yhteenvedon health_source säilytetään erillisenä:
  # se kuvaa kokonaisarvion lähdetyyppiä.
  if len(present_batteries) == 1:
    battery = present_batteries[0]

    for key, value in battery.items():
      if key not in (
        "name",
        "battery_present",
        "health_source",
        "health_alerts",
        "temperature_alerts",
        "measurement_warnings",
        "fatal_health_issue"
      ):
        result["details"][key] = value

  else:
    # Usean akun tapauksessa lisätään heikoimman akun tunniste.
    if assessed_batteries:
      weakest_battery = min(
        assessed_batteries,
        key=lambda item: item["health_percent"]
      )

      result["details"]["lowest_health_battery"] = (
        weakest_battery["name"]
      )

  # Muodostetaan ymmärrettävä yhteenveto.
  messages = []

  if overall_capacity_health is not None:
    messages.append(
      f"Kapasiteettiin perustuva akun kuntoarvio on "
      f"{overall_capacity_health} %."
    )

  elif overall_vendor_health is not None:
    messages.append(
      f"Laitteen ilmoittama akun SoH on "
      f"{overall_vendor_health} %."
    )

  if health_alerts:
    messages.extend(health_alerts)

  if temperature_alerts:
    messages.extend(temperature_alerts)

  if unassessed_batteries:
    messages.append(
      "Kaikkien akkujen kuntotietoja ei saatu."
    )

  if measurement_warnings:
    messages.extend(measurement_warnings)

  # Lopputilan muodostaminen.
  if fatal_issue:
    result["status"] = "FAIL"

    messages.append(
      "Akun ohjain ilmoitti vakavasta terveystilan ongelmasta."
    )

  elif health_alerts or temperature_alerts:
    result["status"] = "WARNING"

  elif not assessed_batteries:
    result["status"] = "UNKNOWN"

    messages.append(
      "Akun kuntoa ei voitu arvioida luotettavasti."
    )

  elif unassessed_batteries:
    result["status"] = "UNKNOWN"

  else:
    result["status"] = "PASS"

  if not messages:
    messages.append(
      "Akun kuntotarkistuksen tiedot luettiin onnistuneesti."
    )

  result["message"] = " ".join(messages)

  return result