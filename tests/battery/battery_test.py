
import platform
import time
from pathlib import Path

POWER_SUPPLY_PATH = Path("/sys/class/power_supply")

# Alle 90 %:n kapasiteettikunto merkitään kuluneeksi, mutta ei automaattisesti vialliseksi.
BATTERY_WARNING_HEALTH_PERCENT = 90.0

# Seuranta on passiivinen: akkua ei kuormiteta eikä pureta tarkoituksella.
BATTERY_MONITORING_SECONDS = 120
BATTERY_MONITORING_INTERVAL_SECONDS = 15
BATTERY_FAST_DISCHARGE_WARNING_PERCENT_PER_HOUR = 25.0


def read_text(file_path):
  """Lukee järjestelmätiedoston tekstinä."""

  # Jos tiedoston luku epäonnistuu, palautetaan None
  try:
    return file_path.read_text(encoding="utf-8").strip()
  except (OSError, UnicodeError):
    return None


def read_integer(file_path, allow_negative=False):
  """Lukee järjestelmätiedoston kokonaislukuna."""

  # Luetaan tiedosto ensin tekstinä
  value = read_text(file_path)
  if value is None:
    return None

  # Muutetaan arvo numeroksi ja hylätään negatiiviset arvot tarvittaessa
  try:
    number = int(value)
    if not allow_negative and number < 0:
      return None
    return number
  except ValueError:
    return None


def read_percentage(file_path):
  """Lukee prosenttiarvon väliltä 0–100."""

  # Luetaan arvo kokonaislukuna
  value = read_integer(file_path)
  # Prosenttiarvon täytyy olla välillä 0–100
  if value is None or not 0 <= value <= 100:
    return None
  return value


def micro_to_base_unit(value, divisor=1_000_000):
  """Muuntaa mikro-yksiköt tavallisiin yksiköihin."""

  # Puuttuvaa mittausarvoa ei voida muuntaa
  if value is None:
    return None
  # Muutetaan mikro-yksiköt tavallisiksi yksiköiksi ja pyöristetään tulos
  return round(value / divisor, 3)


def calculate_health(full_capacity, design_capacity):
  """Laskee kapasiteettiin perustuvan kuntoarvion."""

  # Kuntoa ei voida laskea, jos kapasiteettitiedot puuttuvat tai ovat virheellisiä
  if (
    full_capacity is None
    or design_capacity is None
    or design_capacity <= 0
    or full_capacity < 0
  ):
    return None

  # Verrataan täyden akun kapasiteettia alkuperäiseen kapasiteettiin
  return round(full_capacity / design_capacity * 100, 1)


def calculate_charge_percent(current_capacity, full_capacity):
  """Laskee varaustason kapasiteettitiedoista."""

  # Varaustasoa ei voida laskea ilman kelvollisia kapasiteettilukemia
  if (
    current_capacity is None
    or full_capacity is None
    or full_capacity <= 0
    or current_capacity < 0
  ):
    return None

  # Lasketaan nykyisen kapasiteetin osuus täydestä kapasiteetista
  percentage = round(current_capacity / full_capacity * 100, 1)
  # Varmistetaan että laskettu prosentti on järkevällä välillä
  if not 0 <= percentage <= 100:
    return None
  return percentage


def classify_battery_health(health_percent):
  """Palauttaa kapasiteettikuntoa kuvaavan sanallisen luokan."""

  # Jos kuntoprosenttia ei tiedetä, palautetaan tuntematon luokka
  if health_percent is None:
    return "unknown"
  # Luokitellaan akun kunto prosenttiarvon perusteella
  if health_percent >= 90:
    return "good"
  if health_percent >= 80:
    return "slightly_degraded"
  if health_percent >= 70:
    return "degraded"
  if health_percent >= 60:
    return "heavily_degraded"
  return "severely_degraded"


def get_health_alerts(health_status):
  """Tarkistaa akun ilmoittaman terveystilan."""

  # Jos akku ei ilmoita terveystilaa, hälytyksiä ei voida muodostaa
  if not health_status:
    return [], False

  # Muutetaan tila pienaakkosiksi ja poistetaan ylimääräiset välit
  normalized = " ".join(health_status.lower().split())
  if normalized in ("good", "unknown", "n/a"):
    return [], False

  if normalized == "dead":
    return ["Akun ohjain ilmoittaa terveystilaksi Dead."], True

  # Nämä akun ilmoittamat tilat tuottavat varoituksen, mutta eivät vakavaa vikaa
  warning_statuses = {
    "overheat", "over voltage", "under voltage",
    "unspecified failure", "cold", "watchdog timer expire",
    "safety timer expire", "over current", "calibration required",
    "warm", "cool", "hot", "no battery", "blown fuse",
    "cell imbalance"
  }

  # Lisätään hälytys, jos tila löytyy varoituslistalta
  if normalized in warning_statuses:
    return [f"Akun ilmoittama terveystila: {health_status}."], False

  # Tuntematonta terveystilaa ei tulkita viaksi.
  return [], False


def read_monitoring_sample(battery_path):
  """Lukee yhden näytteen ajallista lataus-/purkautumisseurantaa varten."""

  # Luetaan tämänhetkinen tila ja akun kapasiteettimittaukset yhteen näytteeseen
  return {
    "timestamp": time.monotonic(),
    "status": read_text(battery_path / "status"),
    "capacity": read_percentage(battery_path / "capacity"),
    "energy_now": read_integer(battery_path / "energy_now"),
    "energy_full": read_integer(battery_path / "energy_full"),
    "charge_now": read_integer(battery_path / "charge_now"),
    "charge_full": read_integer(battery_path / "charge_full"),
    "current_now": read_integer(
      battery_path / "current_now", allow_negative=True
    ),
    "voltage_now": read_integer(battery_path / "voltage_now")
  }


def analyze_battery_monitoring(
  samples,
  duration_seconds,
  external_power_online=None,
  charge_behaviour=None,
  charge_control_start_threshold=None,
  charge_control_end_threshold=None
):
  """Analysoi seurantanäytteistä purkautumis- ja latauskäyttäytymistä.

  Tämä funktio ei tee vikapäätelmää, jos näytteitä tai tarvittavia tietoja
  ei ole riittävästi.
  """

  result = {
    "monitoring_available": False,
    "monitoring_duration_seconds": round(duration_seconds, 1),
    "monitoring_sample_count": len(samples),
    "discharge_rate_percent_per_hour": None,
    "charge_change_percent": None,
    "charging_progress_detected": None,
    "charging_alerts": [],
    "discharge_alerts": [],
    "monitoring_warnings": []
  }

  # Seuranta vaatii vähintään kaksi näytettä ja positiivisen mittausajan
  if duration_seconds <= 0 or len(samples) < 2:
    result["monitoring_warnings"].append(
      "Akun ajallista seurantaa ei tehty tai näytteitä ei saatu riittävästi."
    )
    return result

  # Verrataan seurannan ensimmäistä ja viimeistä näytettä
  first = samples[0]
  last = samples[-1]
  result["monitoring_available"] = True

  first_percent = first.get("capacity")
  last_percent = last.get("capacity")
  # Jos capacity-arvoa ei ole, lasketaan varaustaso energiatiedoista
  if first_percent is None:
    first_percent = calculate_charge_percent(
      first.get("energy_now"), first.get("energy_full")
    )
  if first_percent is None:
    # Käytetään sähkövarausarvoja, jos energiatietoja ei ollut saatavilla
    first_percent = calculate_charge_percent(
      first.get("charge_now"), first.get("charge_full")
    )
  if last_percent is None:
    # Tehdään sama viimeiselle näytteelle
    last_percent = calculate_charge_percent(
      last.get("energy_now"), last.get("energy_full")
    )
  if last_percent is None:
    last_percent = calculate_charge_percent(
      last.get("charge_now"), last.get("charge_full")
    )

  # Tallennetaan varaustason muutos, jos molemmat näytteet ovat käytettävissä
  if first_percent is not None and last_percent is not None:
    result["charge_change_percent"] = round(
      last_percent - first_percent, 2
    )

  status = (last.get("status") or "").strip().lower()
  behaviour = (charge_behaviour or "auto").strip().lower()
  # Tietyillä latausasetuksilla latauksen pysähtyminen on odotettua
  charging_inhibited = behaviour in ("inhibit-charge", "force-discharge")

  # Purkautumisnopeus lasketaan ensisijaisesti energiamäärän muutoksesta.
  # Käytetään molempien näytteiden energialukemia vertailussa
  energy_full = last.get("energy_full") or first.get("energy_full")
  energy_delta = None
  if first.get("energy_now") is not None and last.get("energy_now") is not None:
    energy_delta = first["energy_now"] - last["energy_now"]

  # Lasketaan purkautumisnopeus vain, jos akku ilmoittaa purkautuvansa
  if status == "discharging":
    rate = None
    # Energiamäärän muutos antaa ensisijaisen arvion purkautumisesta
    if energy_delta is not None and energy_full and energy_full > 0:
      rate = (energy_delta / energy_full) * 100 * 3600 / duration_seconds
    # Käytetään varaustason muutosta, jos energialukemia ei ole
    if (rate is None or rate <= 0) and result["charge_change_percent"] is not None:
      rate = (
        -result["charge_change_percent"] * 3600 / duration_seconds
      )
    if rate is None or rate <= 0:
      # Käytetään virran ja jännitteen arvoja varavaihtoehtona,
      # jos kapasiteetin muutos on liian pieni havaittavaksi.
      current = last.get("current_now")
      voltage = last.get("voltage_now")
      # Lasketaan akun teho, jos sekä virta että jännite ovat tiedossa
      if current is not None and voltage is not None:
        power_w = abs(current * voltage) / 1_000_000_000_000
        # Muutetaan akun täysi kapasiteetti wattitunneiksi
        if energy_full and energy_full > 0:
          full_wh = energy_full / 1_000_000
        else:
          charge_full = last.get("charge_full") or first.get("charge_full")
          full_wh = (
            (charge_full * voltage) / 1_000_000_000_000
            if charge_full and charge_full > 0
            else None
          )
        # Päätellään purkautumisnopeus tehon ja kapasiteetin avulla
        if full_wh is not None and full_wh > 0:
          rate = power_w / full_wh * 100

    # Tallennetaan havaittu nopeus ja lisätään huomautus nopeasta purkautumisesta
    if rate is not None and rate >= 0:
      result["discharge_rate_percent_per_hour"] = round(rate, 1)
      if rate >= BATTERY_FAST_DISCHARGE_WARNING_PERCENT_PER_HOUR:
        result["discharge_alerts"].append(
          "Akun havaittu purkautumisnopeus on korkea: "
          f"{rate:.1f} % tunnissa. Kuormitus vaikuttaa tulokseen, "
          "joten mittaus kannattaa tarvittaessa toistaa kevyemmällä kuormalla."
        )

  # Verkkovirran ja lataustilan yhteensopivuus.
  # Latausta arvioidaan vain, jos ulkoinen virtalähde on kytketty ja lataus sallittu
  if external_power_online is True and not charging_inhibited:
    # Akku ei normaalisti purkaudu samaan aikaan kun verkkovirta on kytketty
    if status == "discharging":
      result["charging_alerts"].append(
        "Verkkovirta on kytketty, mutta akku ilmoittaa purkautuvansa. "
        "Tarkista laturi, liitin, virransyöttö ja latausasetukset."
      )
    elif status == "not charging":
      current_percent = last_percent
      # Tarkistetaan, onko latauksen lopetusraja jo saavutettu
      threshold_reached = (
        charge_control_end_threshold is not None
        and current_percent is not None
        and current_percent >= charge_control_end_threshold
      )
      inside_charge_threshold_window = (
        charge_control_start_threshold is not None
        and charge_control_end_threshold is not None
        and current_percent is not None
        and charge_control_start_threshold <= current_percent < charge_control_end_threshold
      )
      # Latauksen pysähtyminen ei ole hälytys, jos akun varaustaso on ohjausrajojen sisällä
      if not threshold_reached and not inside_charge_threshold_window:
        result["charging_alerts"].append(
          "Verkkovirta on kytketty, mutta akku ei ilmoita latautuvansa. "
          "Tämä voi johtua laturista, akun lämpötilasta tai latauksen ohjausasetuksista."
        )
    elif status == "charging":
      progress = result["charge_change_percent"]
      current = last.get("current_now")
      # Lataus ei etene, jos varaustaso tai virta ei osoita akun latautuvan
      if progress is not None and progress <= 0 and (current is None or current <= 0):
        result["charging_progress_detected"] = False
        result["charging_alerts"].append(
          "Akku ilmoittaa latautuvansa, mutta seurannan aikana ei havaittu "
          "varaustason nousua eikä positiivista latausvirtaa. Tarkista laturi "
          "ja toista pidempi mittaus."
        )
      elif progress is not None and progress > 0:
        # Varaustason kasvu vahvistaa latauksen etenemisen
        result["charging_progress_detected"] = True
      elif current is not None and current > 0:
        # Myös positiivinen latausvirta kertoo latauksen etenemisestä
        result["charging_progress_detected"] = True
      else:
        result["charging_progress_detected"] = None

  # Ei tehdä vikapäätelmää, jos verkkovirran tilaa ei pystytty lukemaan.
  if external_power_online is None:
    result["monitoring_warnings"].append(
      "Verkkovirran kytkentätilaa ei voitu lukea; latausongelman arviointi on rajallinen."
    )

  return result


def monitor_battery(
  battery_path,
  monitoring_seconds=BATTERY_MONITORING_SECONDS,
  sampling_interval=BATTERY_MONITORING_INTERVAL_SECONDS,
  external_power_online=None,
  charge_behaviour=None,
  charge_control_start_threshold=None,
  charge_control_end_threshold=None
):
  """Seuraa akun tilaa passiivisesti määritellyn ajan."""

  if monitoring_seconds <= 0:
    # Jos seurantaa ei pyydetty, palautetaan analyysi tyhjillä näytteillä
    return analyze_battery_monitoring(
      [], 0, external_power_online, charge_behaviour,
      charge_control_start_threshold, charge_control_end_threshold
    )

  # Näytteenottoväli ei saa olla alle sekunnin
  sampling_interval = max(1.0, float(sampling_interval))
  # Luetaan ensimmäinen näyte ennen seurannan aloittamista
  samples = [read_monitoring_sample(battery_path)]
  start_time = time.monotonic()
  end_time = start_time + monitoring_seconds

  while True:
    remaining = end_time - time.monotonic()
    if remaining <= 0:
      break
    # Odotetaan seuraavaa näytettä tai seuranta-ajan loppua
    time.sleep(min(sampling_interval, remaining))
    samples.append(read_monitoring_sample(battery_path))

  # Lasketaan oikeasti kulunut aika, jotta purkautumisnopeus voidaan arvioida
  actual_duration = max(0.0, time.monotonic() - start_time)
  return analyze_battery_monitoring(
    samples,
    actual_duration,
    external_power_online,
    charge_behaviour,
    charge_control_start_threshold,
    charge_control_end_threshold
  )


def read_external_power_status(power_supply_paths):
  """Lukee verkkovirta-/USB-virtalähteiden online-tilan."""

  sources = []
  online_values = []
  # Tunnistetaan tavalliset verkkovirta- ja USB-virtalähteet
  power_types = {"mains", "usb", "usb_c", "usb_pd", "wireless"}

  # Käydään kaikki power_supply-laitteet läpi
  for supply_path in power_supply_paths:
    supply_type = (read_text(supply_path / "type") or "").lower()
    # Ohitetaan laitteet, jotka eivät ole virtalähteitä
    if supply_type not in power_types:
      continue

    # Luetaan virtalähteen kytkentätila, jos tieto on saatavilla
    online = read_integer(supply_path / "online")
    if online in (0, 1):
      online_values.append(bool(online))

    sources.append({
      "name": supply_path.name,
      "type": supply_type,
      "online": bool(online) if online in (0, 1) else None
    })

  # Päätellään virtatila luetuista arvoista
  if any(online_values):
    online_state = True
  elif online_values:
    online_state = False
  else:
    online_state = None

  return online_state, sources


def read_battery(battery_path):
  """Lukee yhden akun kaikki saatavilla olevat tiedot."""

  # Jos akun present-tietoa ei ole, Linuxin rajapinnan mukaan akkua pidetään läsnä olevana.
  present_value = read_integer(battery_path / "present")
  battery_present = present_value != 0 if present_value is not None else True

  # Palautetaan perustieto heti, jos akkua ei ole liitettynä
  if not battery_present:
    return {"name": battery_path.name, "battery_present": False}

  # Haetaan akun nykyinen ja alkuperäinen kapasiteetti energian sekä varauksen mukaan
  energy_now_raw = read_integer(battery_path / "energy_now")
  energy_full_raw = read_integer(battery_path / "energy_full")
  energy_design_raw = read_integer(battery_path / "energy_full_design")
  charge_now_raw = read_integer(battery_path / "charge_now")
  charge_full_raw = read_integer(battery_path / "charge_full")
  charge_design_raw = read_integer(battery_path / "charge_full_design")
  capacity_error_margin = read_percentage(battery_path / "capacity_error_margin")

  # Kunto lasketaan ensisijaisesti akun energiamäärästä
  capacity_health = calculate_health(energy_full_raw, energy_design_raw)
  health_source = "energy" if capacity_health is not None else None

  # Jos energiatietoja ei löydy, yritetään laskea kunto sähkövarauksesta
  if capacity_health is None:
    capacity_health = calculate_health(charge_full_raw, charge_design_raw)
    if capacity_health is not None:
      health_source = "charge"

  # Virhemarginaali 100 % tarkoittaa ettei kapasiteettiarviota käytetä
  capacity_health_for_assessment = (
    None if capacity_error_margin == 100 else capacity_health
  )
  vendor_state_of_health = read_percentage(battery_path / "state_of_health")

  # Valitaan kuntoprosentiksi käyttökelpoinen kapasiteettiarvio tai valmistajan SoH
  if capacity_health_for_assessment is not None:
    health_percent = capacity_health_for_assessment
  elif vendor_state_of_health is not None:
    health_percent = vendor_state_of_health
    health_source = "vendor_state_of_health"
  else:
    health_percent = None
    health_source = None

  health_condition = classify_battery_health(health_percent)

  # Luetaan varaustaso suoraan, ja lasketaan se tarvittaessa kapasiteetista
  charge_percent = read_percentage(battery_path / "capacity")
  if charge_percent is None:
    if energy_full_raw is not None:
      charge_percent = calculate_charge_percent(energy_now_raw, energy_full_raw)
    elif charge_full_raw is not None:
      charge_percent = calculate_charge_percent(charge_now_raw, charge_full_raw)

  # Nollaa syklimäärää käsitellään puuttuvana tietona
  cycle_count = read_integer(battery_path / "cycle_count")
  if cycle_count == 0:
    cycle_count = None

  # Linux ilmoittaa akun lämpötilan kymmenesosa-asteina
  temp_raw = read_integer(battery_path / "temp", allow_negative=True)
  temperature_c = round(temp_raw / 10, 1) if temp_raw is not None else None

  def temperature_value(raw_value):
    # Muutetaan lämpötila kymmenesosa-asteista celsiusasteiksi
    return round(raw_value / 10, 1) if raw_value is not None else None

  # Luetaan akun ilmoittamat lämpötilarajat
  temp_alert_max_c = temperature_value(read_integer(
    battery_path / "temp_alert_max", allow_negative=True
  ))
  temp_alert_min_c = temperature_value(read_integer(
    battery_path / "temp_alert_min", allow_negative=True
  ))
  temp_max_c = temperature_value(read_integer(
    battery_path / "temp_max", allow_negative=True
  ))
  temp_min_c = temperature_value(read_integer(
    battery_path / "temp_min", allow_negative=True
  ))

  temperature_alerts = []
  # Verrataan akun lämpötilaa sen ilmoittamiin hälytysrajoihin
  if temperature_c is not None:
    if temp_alert_max_c is not None and temperature_c >= temp_alert_max_c:
      temperature_alerts.append(
        f"Akun lämpötila {temperature_c} °C saavutti ylärajan {temp_alert_max_c} °C."
      )
    if temp_alert_min_c is not None and temperature_c <= temp_alert_min_c:
      temperature_alerts.append(
        f"Akun lämpötila {temperature_c} °C saavutti alarajan {temp_alert_min_c} °C."
      )

  # Haetaan akun ohjaimen ilmoittama terveystila ja sen mahdolliset hälytykset
  health_status = read_text(battery_path / "health")
  health_alerts, fatal_health_issue = get_health_alerts(health_status)

  if health_percent is not None and health_percent < BATTERY_WARNING_HEALTH_PERCENT:
    # Valitaan kuntoprosenttia vastaava selite
    if health_percent >= 80:
      description = "Akun kapasiteetti on lievästi heikentynyt"
    elif health_percent >= 70:
      description = "Akun kapasiteetti on selvästi heikentynyt"
    elif health_percent >= 60:
      description = "Akun kapasiteetti on voimakkaasti heikentynyt"
    else:
      description = "Akun kapasiteetti on erittäin voimakkaasti heikentynyt"
    # Lisätään akun heikentynyt kunto hälytykseksi
    health_alerts.append(
      f"{description}: {health_percent} % alkuperäisestä kapasiteetista."
    )

  # Valmistajan ilmoittama SoH tarkistetaan, jos sitä ei vielä käytetty kuntoprosenttina.
  if (
    vendor_state_of_health is not None
    and vendor_state_of_health < BATTERY_WARNING_HEALTH_PERCENT
    and health_source != "vendor_state_of_health"
  ):
    health_alerts.append(
      f"Valmistajan ilmoittama akun SoH on {vendor_state_of_health} %."
    )

  # Lisätään huomautus, jos akun kapasiteettimittaus ei ole luotettava
  measurement_warnings = []
  if capacity_error_margin == 100:
    measurement_warnings.append(
      "Kapasiteettimittauksen virhemarginaali on 100 %. "
      "Kapasiteettiin perustuvaa kuntoarviota ei käytetä."
    )

  # Sisäinen vastus muunnetaan milliohmeiksi
  resistance_raw = read_integer(battery_path / "internal_resistance")
  resistance_milliohm = (
    round(resistance_raw / 1000, 3) if resistance_raw is not None else None
  )

  # Luetaan jännitearvot ja muunnetaan voltteihin
  voltage_now_raw = read_integer(battery_path / "voltage_now")
  voltage_now_v = micro_to_base_unit(voltage_now_raw)
  voltage_avg_raw = read_integer(battery_path / "voltage_avg")
  voltage_avg_v = micro_to_base_unit(voltage_avg_raw)
  voltage_min_design_raw = read_integer(battery_path / "voltage_min_design")
  voltage_min_design_v = micro_to_base_unit(voltage_min_design_raw)

  # Luetaan virta-arvot ja muunnetaan ampeereiksi
  current_now_raw = read_integer(battery_path / "current_now", allow_negative=True)
  current_avg_raw = read_integer(battery_path / "current_avg", allow_negative=True)
  current_now_a = micro_to_base_unit(current_now_raw)
  current_avg_a = micro_to_base_unit(current_avg_raw)

  power_w = None
  power_direction = None
  # Teho lasketaan virran ja jännitteen perusteella, jos molemmat löytyvät
  if voltage_now_v is not None and current_now_a is not None:
    power_w = round(voltage_now_v * current_now_a, 3)
    if current_now_a > 0:
      power_direction = "Charging"
    elif current_now_a < 0:
      power_direction = "Discharging"
    else:
      power_direction = "No current"

  # Muutetaan akun ilmoittamat ajat sekunneista minuuteiksi
  time_to_empty_seconds = read_integer(battery_path / "time_to_empty_now")
  time_to_full_seconds = read_integer(battery_path / "time_to_full_now")
  time_to_empty_minutes = (
    round(time_to_empty_seconds / 60, 1) if time_to_empty_seconds else None
  )
  time_to_full_minutes = (
    round(time_to_full_seconds / 60, 1) if time_to_full_seconds else None
  )

  # Valmistajan aitoustieto hyväksytään vain arvoilla 0 ja 1
  authentic_raw = read_integer(battery_path / "authentic")
  authentic = bool(authentic_raw) if authentic_raw in (0, 1) else None

  # Luetaan latausasetukset ja varaustason raja-arvot
  capacity_level = read_text(battery_path / "capacity_level")
  charge_behaviour = read_text(battery_path / "charge_behaviour")
  charge_control_start_threshold = read_percentage(
    battery_path / "charge_control_start_threshold"
  )
  charge_control_end_threshold = read_percentage(
    battery_path / "charge_control_end_threshold"
  )

  # Tarkistetaan, onko akku vaarassa tyhjentyä ja sammuttaa laitteen
  shutdown_risk_alerts = []
  # Tarkistetaan, alittaako akun jännite sen suunnitteluarvon
  if (
    (capacity_level or "").lower() == "critical"
    or (
      charge_percent is not None
      and charge_percent <= 5
      and (read_text(battery_path / "status") or "").lower() == "discharging"
    )
  ):
    shutdown_risk_alerts.append(
      "Akun varaustaso on kriittisen alhainen. Laite voi sammua äkillisesti, "
      "jos virta loppuu ennen verkkovirran kytkemistä."
    )

  if (
    voltage_now_v is not None
    and voltage_min_design_v is not None
    and voltage_now_v < voltage_min_design_v
  ):
    shutdown_risk_alerts.append(
      "Akun jännite alittaa laitteen ilmoittaman vähimmäissuunnittelujännitteen. "
      "Tarkista akun ja virransyötön toiminta."
    )

  # Palautetaan akun mittaukset ja niistä muodostetut hälytykset
  return {
    "name": battery_path.name,
    "battery_present": True,
    "manufacturer": read_text(battery_path / "manufacturer"),
    "model": read_text(battery_path / "model_name"),
    "serial_number": read_text(battery_path / "serial_number"),
    "technology": read_text(battery_path / "technology"),
    "battery_status": read_text(battery_path / "status"),
    "health_status": health_status,
    "health_percent": health_percent,
    "health_condition": health_condition,
    "health_source": health_source,
    "capacity_health_percent": capacity_health_for_assessment,
    "vendor_state_of_health_percent": vendor_state_of_health,
    "charge_percent": charge_percent,
    "energy_now_wh": micro_to_base_unit(energy_now_raw),
    "energy_full_wh": micro_to_base_unit(energy_full_raw),
    "energy_full_design_wh": micro_to_base_unit(energy_design_raw),
    "charge_now_ah": micro_to_base_unit(charge_now_raw),
    "charge_full_ah": micro_to_base_unit(charge_full_raw),
    "charge_full_design_ah": micro_to_base_unit(charge_design_raw),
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
    "voltage_min_design_v": voltage_min_design_v,
    "current_now_a": current_now_a,
    "current_avg_a": current_avg_a,
    "power_w": power_w,
    "power_direction": power_direction,
    "time_to_empty_minutes": time_to_empty_minutes,
    "time_to_full_minutes": time_to_full_minutes,
    "authentic": authentic,
    "capacity_level": capacity_level,
    "charge_behaviour": charge_behaviour,
    "charge_control_start_threshold": charge_control_start_threshold,
    "charge_control_end_threshold": charge_control_end_threshold,
    "health_alerts": health_alerts,
    "temperature_alerts": temperature_alerts,
    "shutdown_risk_alerts": shutdown_risk_alerts,
    "measurement_warnings": measurement_warnings,
    "fatal_health_issue": fatal_health_issue
  }


def run_battery_test(
  power_supply_path=None,
  monitoring_seconds=BATTERY_MONITORING_SECONDS,
  sampling_interval=BATTERY_MONITORING_INTERVAL_SECONDS
):
  """Suorittaa akun kuntotarkistuksen ja passiivisen toimintaseurannan."""

  # Muodostetaan oletustulos ennen tarkistusten aloittamista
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
      "charging_alerts": [],
      "discharge_alerts": [],
      "shutdown_risk_alerts": [],
      "unexpected_shutdown_history_available": False,
      "shutdown_detection_note": (
        "Aiemman äkillisen sammumisen syytä ei voi päätellä yhdestä "
        "power_supply-mittauksesta. Testi tunnistaa nykyisen matalan "
        "varaustason ja jännitetason aiheuttaman sammumisriskin."
      ),
      "measurement_warnings": []
    }
  }

  # Akkutesti toimii vain Linuxissa
  if platform.system() != "Linux":
    result["message"] = "Akun kuntotesti vaatii Linuxin"
    return result

  # Käytetään järjestelmän power_supply-hakemistoa, jos muuta polkua ei annettu
  if power_supply_path is None:
    power_supply_path = POWER_SUPPLY_PATH

  # Muutetaan annettu polku Path-muotoon
  power_supply_path = Path(power_supply_path)

  # Haetaan kaikki power_supply-hakemiston laitteet
  try:
    power_supplies = list(power_supply_path.iterdir())
  except OSError as error:
    result["message"] = f"Akun tietoja ei voitu lukea: {error}"
    return result

  # Etsitään akun laitteet niiden tyyppitiedon perusteella
  battery_paths = []
  for supply_path in sorted(power_supplies):
    supply_type = read_text(supply_path / "type")
    if supply_type is not None:
      # Tyyppi battery tunnistaa akun
      if supply_type.lower() == "battery":
        battery_paths.append(supply_path)
    # Jos tyyppitieto puuttuu, tarkistetaan laitteen nimi
    elif supply_path.name.upper().startswith("BAT"):
      battery_paths.append(supply_path)

  # Ilmoitetaan jos järjestelmästä ei löytynyt akkua
  if not battery_paths:
    result["message"] = "Akkua ei tunnistettu järjestelmästä"
    return result

  # Haetaan verkkovirran tila ja löytyneet virtalähteet
  external_power_online, external_power_sources = read_external_power_status(
    power_supplies
  )
  result["details"]["external_power_online"] = external_power_online
  result["details"]["external_power_sources"] = external_power_sources

  # Luetaan jokaisen akun tiedot ja erotellaan asennetut akut
  batteries = [read_battery(path) for path in battery_paths]
  present_batteries = [
    battery for battery in batteries
    if battery.get("battery_present") is True
  ]
  # Säilytetään kaikkien löytyneiden akkujen tiedot raportointia varten
  result["details"]["batteries"] = batteries

  # Lopetetaan, jos järjestelmä löysi akkulaitteen mutta akku ei ole asennettuna
  if not present_batteries:
    result["message"] = (
      "Akkulaitteita löytyi, mutta akkua ei havaittu asennettuna"
    )
    return result

  result["details"]["battery_present"] = True

  # Seuranta tehdään jokaiselle havaitulle akulle erikseen.
  for battery_path, battery in zip(battery_paths, batteries):
    # Ohitetaan akut joita ei ole asennettu
    if battery.get("battery_present") is not True:
      continue

    # Seurataan akun varaustason ja lataustilan muutosta
    monitoring = monitor_battery(
      battery_path,
      monitoring_seconds=monitoring_seconds,
      sampling_interval=sampling_interval,
      external_power_online=external_power_online,
      charge_behaviour=battery.get("charge_behaviour"),
      charge_control_start_threshold=battery.get(
        "charge_control_start_threshold"
      ),
      charge_control_end_threshold=battery.get(
        "charge_control_end_threshold"
      )
    )
    # Lisätään seurantatulokset akun omiin tietoihin
    battery["monitoring"] = monitoring
    battery["discharge_rate_percent_per_hour"] = monitoring.get(
      "discharge_rate_percent_per_hour"
    )
    battery["charge_change_percent"] = monitoring.get("charge_change_percent")
    battery["charging_progress_detected"] = monitoring.get(
      "charging_progress_detected"
    )
    battery["charging_alerts"] = monitoring.get("charging_alerts", [])
    battery["discharge_alerts"] = monitoring.get("discharge_alerts", [])
    battery["monitoring_warnings"] = monitoring.get("monitoring_warnings", [])

  # Päivitetään käytössä olevien akkujen lista seurannan jälkeen
  present_batteries = [
    battery for battery in batteries
    if battery.get("battery_present") is True
  ]

  # Erotellaan akut, joiden kunto pystyttiin arvioimaan
  assessed_batteries = [
    battery for battery in present_batteries
    if battery.get("health_percent") is not None
  ]
  # Tallennetaan akut, joista kuntoarvio puuttuu
  unassessed_batteries = [
    battery["name"] for battery in present_batteries
    if battery.get("health_percent") is None
  ]
  result["details"]["unassessed_batteries"] = unassessed_batteries

  # Kerätään kapasiteetti- ja valmistajakohtaiset kuntotiedot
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

  # Yhteenvedossa käytetään heikoimman akun kuntoa, jotta ongelma ei peity
  overall_capacity_health = min(capacity_health_values) if capacity_health_values else None
  overall_vendor_health = min(vendor_health_values) if vendor_health_values else None
  health_values = [battery["health_percent"] for battery in assessed_batteries]
  overall_health = min(health_values) if health_values else None

  # Lisätään kuntotiedot testin yhteenvetoon
  result["details"]["health_percent"] = overall_health
  result["details"]["health_condition"] = classify_battery_health(overall_health)
  result["details"]["capacity_health_percent"] = overall_capacity_health
  result["details"]["vendor_state_of_health_percent"] = overall_vendor_health

  # Merkitään mistä lähteistä akun kuntotieto saatiin
  if capacity_health_values and vendor_health_values:
    result["details"]["health_source"] = "capacity_and_vendor"
  elif capacity_health_values:
    result["details"]["health_source"] = "capacity_ratio"
  elif vendor_health_values:
    result["details"]["health_source"] = "vendor_state_of_health"
  else:
    result["details"]["health_source"] = None

  # Yhdistetään jokaisen asennetun akun hälytykset testitulokseen
  aggregate_keys = [
    "health_alerts", "temperature_alerts", "charging_alerts",
    "discharge_alerts", "shutdown_risk_alerts", "measurement_warnings",
    "monitoring_warnings"
  ]
  for key in aggregate_keys:
    aggregated = []
    for battery in present_batteries:
      # Lisätään akun nimi hälytyksen eteen, jotta lähde näkyy tuloksessa
      for alert in battery.get(key, []):
        aggregated.append(f"{battery['name']}: {alert}")
      monitoring = battery.get("monitoring", {})
      if key in ("charging_alerts", "discharge_alerts", "monitoring_warnings"):
        if key == "monitoring_warnings":
          continue
        # Seurantahälytykset on jo kopioitu akkuriviin.
    result["details"][key] = aggregated

  # Tarkistetaan ilmoittiko jokin akun ohjain vakavasta viasta
  fatal_issue = any(
    battery.get("fatal_health_issue") is True
    for battery in present_batteries
  )

  if len(present_batteries) == 1:
    # Yhden akun tapauksessa lisätään sen mittaustiedot suoraan yhteenvetoon
    battery = present_batteries[0]
    for key, value in battery.items():
      if key not in (
        "name", "battery_present", "health_source", "health_alerts",
        "temperature_alerts", "charging_alerts", "discharge_alerts",
        "shutdown_risk_alerts", "measurement_warnings",
        "monitoring_warnings", "fatal_health_issue"
      ):
        result["details"][key] = value
  elif assessed_batteries:
    # Jos akkuja on useita, merkitään yhteenvetoon heikkokuntoisin akku
    weakest_battery = min(
      assessed_batteries, key=lambda item: item["health_percent"]
    )
    result["details"]["lowest_health_battery"] = weakest_battery["name"]

  # Tarkistetaan löytyikö akun toiminnasta varoituksia
  alerts_present = any(
    result["details"].get(key)
    for key in (
      "health_alerts", "temperature_alerts", "charging_alerts",
      "discharge_alerts", "shutdown_risk_alerts"
    )
  )
  messages = []

  # Lisätään yhteenvetoon paras saatavilla oleva kuntotieto
  if overall_health is not None:
    messages.append(
      f"Akun kapasiteettiin perustuva kuntoarvio on {overall_health} %."
    )
  elif overall_vendor_health is not None:
    messages.append(
      f"Valmistajan ilmoittama akun SoH on {overall_vendor_health} %."
    )

  # Kerätään akun hälytykset ja mittauksen rajoitukset viestiksi
  for key in (
    "health_alerts", "temperature_alerts", "charging_alerts",
    "discharge_alerts", "shutdown_risk_alerts", "measurement_warnings",
    "monitoring_warnings"
  ):
    messages.extend(result["details"].get(key, []))

  # Valitaan testin lopputila vakavimman löydöksen perusteella
  if fatal_issue:
    result["status"] = "FAIL"
    messages.append("Akun ohjain ilmoitti vakavasta terveystilan ongelmasta.")
  elif alerts_present:
    result["status"] = "WARNING"
  elif not assessed_batteries:
    result["status"] = "UNKNOWN"
    messages.append("Akun kuntoa ei voitu arvioida luotettavasti.")
  elif unassessed_batteries:
    result["status"] = "UNKNOWN"
  else:
    result["status"] = "PASS"

  # Jos muita viestejä ei muodostunut, lisätään onnistumisilmoitus
  if not messages:
    messages.append("Akun kuntotarkistuksen tiedot luettiin onnistuneesti.")

  # Yhdistetään viestit yhdeksi testituloksen yhteenvedoksi
  result["message"] = " ".join(messages)
  return result