"use strict";

// Haetaan elementit
const startButton = document.getElementById("start-button");
const selectAllButton = document.getElementById("select-all");
const clearAllButton = document.getElementById("clear-all");
const message = document.getElementById("message");
const statusText = document.getElementById("status");
const currentTestText = document.getElementById("current-test");
const progressContainer = document.getElementById("progress-container");
const progressBar = document.getElementById("progress-bar");
const progressText = document.getElementById("progress-text");
const testProgress = document.getElementById("test-progress");
const resultsContainer = document.getElementById("results");
const savedFileText = document.getElementById("saved-file");

const smartCheckbox = document.querySelector(
  '.test-checkbox[value="smart"]'
)

const smartOptions = document.getElementById("smart-options");
const smartDevice = document.getElementById("smart-device");
const smartDeviceMessage = document.getElementById("smart-device-message");
const memoryLoops = document.getElementById("memory-loops");
const memoryLoopsOptions = document.getElementById("memory-loops-options");
const memorySize = document.getElementById("memory-size");
const memorySizeOptions = document.getElementById("memory-size-options");

const cpuDurationOptions = document.getElementById("cpu-duration-options");
const cpuDuration = document.getElementById("cpu-duration");

const gpuDurationOptions = document.getElementById("gpu-duration-options");
const gpuDuration = document.getElementById("gpu-duration");

const historyList = document.getElementById("history-list");
const historyMessage = document.getElementById("history-message");
const historyLoadMoreButton = document.getElementById("history-load-more");
const refreshHistoryButton = document.getElementById("refresh-history");

const HISTORY_PAGE_SIZE = 5;
let historyRuns = [];
let visibleHistoryCount = HISTORY_PAGE_SIZE;
let historyUpdatedForRun = null;

// Palauttaa testien valintaruudut
function getCheckBoxes() {
  return Array.from(
    document.querySelectorAll(".test-checkbox")
  );
}

function updateMemoryLoopsVisibility() {
  const memoryTestSelected = getCheckBoxes().some(
    box => box.value === "memory_stress" && box.checked
  );

  memoryLoopsOptions.hidden = !memoryTestSelected;
}

function updateMemorySizeVisibility() {
  const memoryTestSelected = getCheckBoxes().some(
    box => box.value === "memory_stress" && box.checked
  );

  memorySizeOptions.hidden = !memoryTestSelected;
}

getCheckBoxes().forEach(box => {
  box.addEventListener("change", updateMemoryLoopsVisibility);
});

getCheckBoxes().forEach(box => {
  box.addEventListener("change", updateMemorySizeVisibility);
});

function updateCpuDurationVisibility() {
  const cpuTestSelected = getCheckBoxes().some(
    box => box.value === "cpu_stress" && box.checked
  );

  cpuDurationOptions.hidden = !cpuTestSelected;
}

function updateGpuDurationVisibility() {
  const gpuTestSelected = getCheckBoxes().some(
    box => box.value === "gpu_stress" && box.checked
  );

  gpuDurationOptions.hidden = !gpuTestSelected;
}

getCheckBoxes().forEach(box => {
  box.addEventListener("change", updateCpuDurationVisibility);
  box.addEventListener("change", updateGpuDurationVisibility);
});

updateCpuDurationVisibility();
updateGpuDurationVisibility();
updateMemoryLoopsVisibility();

// Palauttaa testin käyttöliittymässä näkyvän nimen
function getTestName(testId) {
  const checkbox = getCheckBoxes().find(
    box => box.value === testId
  );

  return checkbox ? checkbox.dataset.name : testId;
}

// Valitaan kaikki testit
function selectAll() {
  getCheckBoxes().forEach(box => {
    box.checked = true;
  });

  updateSmartVisibility()
  updateMemoryLoopsVisibility();
  updateCpuDurationVisibility();
  updateGpuDurationVisibility();
  updateMemorySizeVisibility();
  smartDevice.value = "__all__"
}

// Tyhjennetään testien valinnat
function clearAll() {
  getCheckBoxes().forEach(box => {
    box.checked = false;
  });

  updateSmartVisibility()
  updateMemoryLoopsVisibility();
  updateCpuDurationVisibility();
  updateGpuDurationVisibility();
  updateMemorySizeVisibility();
  smartDevice.value = ""
}

// Haetaan valitut testit
function getSelectedTests() {
  return getCheckBoxes()
    .filter(box => box.checked)
    .map(box => box.value);
}

// Estetään valintojen muuttaminen kun testejä ajetaan
function setRunning(running) {
  startButton.disabled = running;
  selectAllButton.disabled = running;
  clearAllButton.disabled = running;
  cpuDuration.disabled = running;
  gpuDuration.disabled = running;
  memorySize.disabled = running;

  getCheckBoxes().forEach(box => {
    box.disabled = running;
  });
  memoryLoops.disabled = running;
}

// Ajankohdat selkeästi suomalaiseen muotoon
function formatHistoryDate(value) {
  if (!value) {
    return "Tuntematon ajankohta";
  }

  const date = new Date(value);

  if (Number.isNaN(date.getTime())) {
    return value;
  }

  return date.toLocaleString("fi-FI");
}

function createHistoryText(tagName, text, className = "") {
  const element = document.createElement(tagName);
  element.textContent = String(text ?? "");

  if (className) {
    element.className = className;
  }

  return element;
}


function createHistoryDetail(label, value) {
  const row = document.createElement("div");
  row.className = "history-detail-row";

  row.appendChild(
    createHistoryText("strong", label)
  );

  row.appendChild(
    createHistoryText("span", value ?? "Ei tietoa")
  );

  return row;
}

// Luodaan näkyvät testikerrat historiaan
function renderHistoryList() {
  historyList.replaceChildren();

  const visibleRuns = historyRuns.slice(
    0,
    visibleHistoryCount
  );

  for (const run of visibleRuns) {
    const item = document.createElement("div");
    item.className = "history-item";

    const info = document.createElement("div");
    info.className = "history-item-info";

    info.appendChild(
      createHistoryText(
        "strong",
        run.hostname || "Tuntematon tietokone"
      )
    );

    info.appendChild(
      createHistoryText(
        "span",
        formatHistoryDate(run.started_at)
      )
    );

    info.appendChild(
      createHistoryText(
        "span",
        `Testejä: ${run.test_count}`
      )
    );

    const actions = document.createElement("div");
    actions.className = "history-item-actions";

    const status = createHistoryText(
      "span",
      run.status,
      "history-status"
    );

    status.dataset.status = run.status;

    const button = document.createElement("button");
    button.type = "button";
    button.textContent = "Näytä tulokset";

    // Luodaan PDF-raportin latauspainike
    const reportButton = document.createElement("button");
    reportButton.type = "button";
    reportButton.textContent = "Lataa PDF";

    reportButton.addEventListener("click", () => {
      window.location.href =
        `/api/history/${encodeURIComponent(run.run_id)}/report`;
    });

    // Luodaan testikerran poistopainike
    const deleteButton = document.createElement("button");
    deleteButton.type = "button";
    deleteButton.textContent = "Poista";

    // Poistetaan testikerta tietokannasta
    deleteButton.addEventListener("click", async () => {
      const confirmed = window.confirm(
        "Haluatko varmasti poistaa tämän testikerran? "
        + "Poistamista ei voi perua."
      );

      if (!confirmed) {
        return;
      }

      deleteButton.disabled = true;

      try {
        const response = await fetch(
          `/api/history/${encodeURIComponent(run.run_id)}`,
          {
            method: "DELETE"
          }
        );

        const data = await response.json();

        if (!response.ok) {
          throw new Error(
            data.error || "Testikerran poistaminen epäonnistui"
          );
        }

        // Poistetaan testikerta myös selaimen historiasta
        historyRuns = historyRuns.filter(
          item => item.run_id !== run.run_id
        );

        // Päivitetään historiassa näkyvä testikertojen määrä
        historyMessage.textContent = historyRuns.length > 0
          ? `Tallennettuja testikertoja: ${historyRuns.length}`
          : "Aikaisempia diagnostiikkakertoja ei vielä ole.";

        // Päivitetään näkymä
        renderHistoryList();

      } catch (error) {
        historyMessage.textContent = error.message;
        deleteButton.disabled = false;
      }
    });

    // Luodaan tarkempien tulosten alue kyseisen testikerran alle
    const detailsContainer = document.createElement("div");
    detailsContainer.className = "history-details";
    detailsContainer.hidden = true;

    const detailsContent = document.createElement("div");
    detailsContent.className = "history-details-content";

    detailsContainer.appendChild(detailsContent);

    // Avataan tai suljetaan kyseisen testikerran tulokset
    button.addEventListener("click", async () => {
      const opening = detailsContainer.hidden;

      detailsContainer.hidden = !opening;

      button.textContent = opening
        ? "Piilota tulokset"
        : "Näytä tulokset";

      // Haetaan tulokset vain ensimmäisellä avauskerralla
      if (
        opening
        && detailsContainer.dataset.loaded !== "true"
      ) {
        detailsContainer.dataset.loaded = "true";

        await loadHistoryDetails(
          run.run_id,
          detailsContent
        );
      }
    });

    actions.appendChild(status);
    actions.appendChild(button);
    actions.appendChild(reportButton);
    actions.appendChild(deleteButton);

    item.appendChild(info);
    item.appendChild(actions);

    historyList.appendChild(item);
    historyList.appendChild(detailsContainer);
  }

  // Näytetään lisää -painike vain jos historiassa on lisää testikertoja
  historyLoadMoreButton.hidden =
    historyRuns.length <= visibleHistoryCount;
}


// Ladataan aiemmat testitulokset käyttöliittymään
async function loadHistory() {
  historyMessage.textContent = "Haetaan testihistoriaa...";
  historyList.replaceChildren();
  historyLoadMoreButton.hidden = true;

  try {
    const response = await fetch("/api/history", { cache: "no-store" });
    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data.error || "Testihistorian hakeminen epäonnistui"
      );
    }

    const runs = data.runs || [];

    // Käytetään tietokannan valmiiksi järjestämää testihistoriaa
    historyRuns = runs;

    // Aloitetaan aina viidestä uusimmasta testikerrasta
    visibleHistoryCount = HISTORY_PAGE_SIZE;

    if (historyRuns.length === 0) {
      historyMessage.textContent =
        "Aikaisempia diagnostiikkakertoja ei vielä ole.";
      return;
    }

    historyMessage.textContent =
      `Tallennettuja testikertoja: ${historyRuns.length}`;

    renderHistoryList();

  } catch (error) {
    historyMessage.textContent = error.message;
  }
}

// Ladataan testikerran tarkemmat tiedot
async function loadHistoryDetails(runId, detailsContent) {
  detailsContent.replaceChildren();

  detailsContent.appendChild(
    createHistoryText("p", "Haetaan testikerran tietoja...")
  );

  try {
    // Haetaan tarkemmat tiedot
    const response = await fetch(
      `/api/history/${encodeURIComponent(runId)}`
    );

    const run = await response.json();

    // Jos haku ei onnistu ilmoitetaan siitä
    if (!response.ok) {
      throw new Error(
        run.error || "Testikerran hakeminen epäonnistui"
      );
    }

    detailsContent.replaceChildren();

    // Asetetaan tietokoneen malli, aloitusaika, valmistumisaika sekä yhteenveto statuksesta
    detailsContent.appendChild(
      createHistoryDetail(
        "Tietokone",
        run.hostname || "Tuntematon"
      )
    );

    detailsContent.appendChild(
      createHistoryDetail(
        "Aloitusaika",
        formatHistoryDate(run.timestamp)
      )
    );

    detailsContent.appendChild(
      createHistoryDetail(
        "Valmistumisaika",
        formatHistoryDate(run.finished_at)
      )
    );

    detailsContent.appendChild(
      createHistoryDetail(
        "Yhteenveto",
        run.status
      )
    );

    if (run.diagnosis) {
      const diagnosis = run.diagnosis

      const section = document.createElement("section")
      section.className = "diagnosis-section"

      section.appendChild(
        createHistoryText("h4", "Vianmäärityksen yhteenveto")
      )

      const diagnosisStatus = createHistoryText(
        "span",
        diagnosis.status === "NO_FINDINGS"
          ? "Ei havaintoja"
          : diagnosis.status,
        "history-status"
      );

      diagnosisStatus.dataset.status = diagnosis.status
      section.appendChild(diagnosisStatus)

      section.appendChild(
        createHistoryText("p", diagnosis.summary)
      )

      for (const finding of diagnosis.findings || []) {
        const card = document.createElement("div")
        card.className = "diagnosis-finding"

        card.appendChild(
          createHistoryText("h5", finding.title)
        )

        card.appendChild(
          createHistoryText("p", finding.observation)
        )

        appendDiagnosisList(
          card,
          "Mahdolliset syyt",
          finding.possible_causes
        )

        appendDiagnosisList(
          card,
          "Suositellut jatkotoimenpiteet",
          finding.recommendations
        )

        section.appendChild(card)
      }
      detailsContent.appendChild(section)
    }

    // Käydään jokainen tulos läpi ja luodaan niistä html elementit
    for (const result of run.results) {
      const card = document.createElement("div");
      card.className = "history-result-card";

      // Testin nimi
      card.appendChild(
        createHistoryText(
          "h4",
          result.test_name
        )
      );

      // Testin status
      const status = createHistoryText(
        "span",
        result.status,
        "history-status"
      );

      status.dataset.status = result.status;
      card.appendChild(status);

      // Testin tuloksen viesti
      card.appendChild(
        createHistoryText(
          "p",
          result.message
        )
      );

      const details = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = "Näytä mittaustiedot";

      // Tarkemmat yksittäisen testin tiedot
      const pre = createHistoryText(
        "pre",
        JSON.stringify(result.details, null, 2)
      );

      details.appendChild(summary);
      details.appendChild(pre);

      card.appendChild(details);
      detailsContent.appendChild(card);
    }

  } catch (error) {
    detailsContent.replaceChildren();

    detailsContent.appendChild(
      createHistoryText("p", error.message)
    );
  }
}

// Refresh nappi päivittää testikertojen historia
refreshHistoryButton.addEventListener(
  "click",
  loadHistory
);

// Nappi näyttämään lisää testihistoriaa
historyLoadMoreButton.addEventListener("click", () => {
  visibleHistoryCount += HISTORY_PAGE_SIZE;
  renderHistoryList();
});

loadHistory();

// Näytetään levyvalitsin vain smart-testin ollessa valittu
function updateSmartVisibility() {
  smartOptions.hidden = !smartCheckbox.checked;
}

// Haetaan valittavissa olevat levyt
async function loadSmartDisks() {
  smartDevice.disabled = true
  smartDevice.replaceChildren()

  const placeholder = document.createElement("option")
  placeholder.value = ""
  placeholder.textContent = "Haetaan tallennuslevyjä..."

  smartDevice.appendChild(placeholder)

  try {
    const response = await fetch("/api/disks")
    const data = await response.json()

    if (!response.ok) {
      throw new Error(
        data.error || "Tallennuslevyjä ei saatu haettua"
      );
    }

    smartDevice.replaceChildren();

    const firstOption = document.createElement("option")
    firstOption.value = ""
    firstOption.textContent = "Valitse levy"

    smartDevice.appendChild(firstOption)

    if (data.disks.length > 0) {
      const allOption = document.createElement("option")
      allOption.value = "__all__"
      allOption.textContent = "Kaikki valittavissa olevat levyt"

      smartDevice.appendChild(allOption)
    }

    for (const disk of data.disks) {
      const option = document.createElement("option")

      option.value = disk.id;

      const size = disk.size_gib != null
        ? `${disk.size_gib} GiB`
        : "Tuntematon koko";
      
      option.textContent =
        `${disk.model} - ${size} - ${disk.interface}`;
      
      smartDevice.appendChild(option)
    }

    smartDevice.disabled = data.disks.length === 0;

    smartDeviceMessage.textContent = data.disks.length > 0
      ? "Debianin käynnistyslevy on rajattu pois."
      : "Valittavia tallennuslevyjä ei löytynyt."
    
  } catch (error) {
    smartDeviceMessage.textContent = error.message;
  }
}

// Käynnistetään valitut testit Flaskin kautta
async function startTests() {
  const selected = getSelectedTests();

  if (selected.length === 0) {
    message.textContent = "Valitse vähintään yksi testi.";
    return;
  }

  // smart-testi vaatii valitun levyn
  if (selected.includes("smart") && !smartDevice.value) {
    message.textContent = "Valitse ensin tarkistettava levy.";
    return;
  }

  // Tarkistetaan RAM-testin kierrosmäärä
  const memoryLoopsValue = Number(memoryLoops.value);

  if (
    selected.includes("memory_stress")
    && (
      !Number.isInteger(memoryLoopsValue)
      || memoryLoopsValue < 1
      || memoryLoopsValue > 4
    )
  ) {
    message.textContent =
      "RAM-testin kierrosmäärän pitää olla 1–4.";
    return;
  }

  // Tarkistetaan RAM-testin muistimäärä
  let memoryGibValue = null;

  if (
    selected.includes("memory_stress")
    && memorySize.value.trim() !== ""
  ) {
    memoryGibValue = Number(memorySize.value);

    if (
      !Number.isFinite(memoryGibValue)
      || memoryGibValue < 0.5
      || memoryGibValue > 512
      || !Number.isInteger(memoryGibValue * 2)
    ) {
      message.textContent =
        "RAM-testin muistimäärän pitää olla 0,5–512 GiB "
        + "puolen GiB:n välein.";

      return;
    }
  }

    // Tarkistetaan CPU-testin kesto
  const cpuDurationValue = Number(cpuDuration.value);

  if (
    selected.includes("cpu_stress")
    && (
      !Number.isInteger(cpuDurationValue)
      || cpuDurationValue < 1
      || cpuDurationValue > 30
    )
  ) {
    message.textContent = "CPU-testin keston pitää olla 1–30 minuuttia.";
    return;
  }

  // Tarkistetaan GPU-testin kesto
  const gpuDurationValue = Number(gpuDuration.value);

  if (
    selected.includes("gpu_stress")
    && (
      !Number.isInteger(gpuDurationValue)
      || gpuDurationValue < 1
      || gpuDurationValue > 30
    )
  ) {
    message.textContent = "GPU-testin keston pitää olla 1–30 minuuttia.";
    return;
  }

  setRunning(true);
  message.textContent = "";

  // Tyhjennetään edellisen testiajon tiedot käyttöliittymästä
  testProgress.replaceChildren();
  resultsContainer.replaceChildren();

  progressBar.style.width = "0%";
  progressContainer.setAttribute("aria-valuenow", "0");
  progressText.textContent = "Testejä valmistellaan...";

  statusText.textContent = "Testejä valmistellaan...";
  currentTestText.textContent = "Valmistellaan testejä...";
  savedFileText.replaceChildren();
  delete savedFileText.dataset.runId;

  try {
    const response = await fetch("/api/start", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        selected_tests: selected,
        smart_device: selected.includes("smart")
          ? smartDevice.value
          : null,
        memory_loops: selected.includes("memory_stress")
          ? memoryLoopsValue
          : 4,
        memory_gib: memoryGibValue,
        cpu_duration_minutes: selected.includes("cpu_stress")
          ? cpuDurationValue
          : 5,
        gpu_duration_minutes: selected.includes("gpu_stress")
          ? gpuDurationValue
          : 5
      })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(
        data.error || "Testien käynnistys epäonnistui."
      );
    }

    message.textContent = data.message;

  } catch (error) {
    message.textContent = error.message;
  }

  await updateStatus();
}

// Näytetään yksittäisten testien eteneminen
function renderTestProgress(data) {
  testProgress.replaceChildren();

  // Käydään valitut testit läpi suoritusjärjestyksessä
  data.selected_tests.forEach((testId, index) => {
    const row = document.createElement("div");
    row.className = "progress-item";

    const name = document.createElement("span");
    name.textContent = getTestName(testId);

    const state = document.createElement("span");
    state.className = "progress-status";

    // Testimoottori palauttaa tulokset samassa järjestyksessä
    // kuin testit suoritetaan
    if (index < data.completed) {
      const result = data.results[index];

      state.textContent = result
        ? result.status
        : "Valmis";

    } else if (
      data.status === "running"
      && index === data.completed
    ) {
      state.textContent = "Käynnissä";

    } else if (data.status === "error") {
      state.textContent = "Ei suoritettu";

    } else {
      state.textContent = "Odottaa";
    }

    row.append(name, state);
    testProgress.appendChild(row);
  });
}

// Näytetään diagnoosi testihistoriassa
function appendDiagnosisList(container, title, items) {
  if (!Array.isArray(items) || items.length === 0) {
    return;
  }

  container.appendChild(
    createHistoryText("strong", title)
  )

  const list = document.createElement("ul")

  for (const item of items) {
    list.appendChild(
      createHistoryText("li", item)
    );
  }

  container.appendChild(list)
}

// Näytetään valmiiden testien tulokset
function renderResults(results) {
  resultsContainer.replaceChildren();

  if (results.length === 0) {
    resultsContainer.textContent = "Ei vielä tuloksia.";
    return;
  }

  for (const result of results) {
    const item = document.createElement("div");
    item.className = "result";

    if (["PASS", "WARNING", "FAIL", "UNKNOWN"]
      .includes(result.status)) {
      item.classList.add(result.status);
    }

    const title = document.createElement("strong");
    title.textContent =
      `${result.test_name}: ${result.status}`;

    const description = document.createElement("p");
    description.textContent = result.message || "";

    item.append(title, description);
    resultsContainer.appendChild(item);
  }
}

// Haetaan testien tila Flask-palvelimelta
async function updateStatus() {
  try {
    const response = await fetch("/api/status", {
      cache: "no-store"
    });

    if (!response.ok) {
      throw new Error("Tilatietoja ei saatu.");
    }

    const data = await response.json();

    if (
      data.status === "finished"
      && data.run_id
      && historyUpdatedForRun !== data.run_id
    ) {
      historyUpdatedForRun = data.run_id;
      await loadHistory();
    }

    // Päivitetään valmistuneiden testien prosenttiosuus
    const percentage = data.total > 0
      ? Math.round((data.completed / data.total) * 100)
      : 0;

    progressBar.style.width = percentage + "%";

    progressContainer.setAttribute(
      "aria-valuenow",
      String(percentage)
    );

    progressText.textContent =
      `${data.completed} / ${data.total} testiä valmis `
      + `(${percentage} %)`;
    
    // Näytetään muistitestin oma eteneminen
    if (data.current_test === "memory_stress" && data.current_progress) {
      const progress = data.current_progress

      currentTestText.textContent = "RAM-muistitesti käynnissä"
      progressText.textContent =
        `RAM-muistitesti: ${progress.loops_completed} / `
        + `${progress.loops_total} kierrosta (${progress.percent} %)`

      progressBar.style.width = progress.percent + "%"

      progressContainer.setAttribute("aria-valuenow", String(progress.percent))
    }

    // Päivitetään koko testiajon tila
    if (data.status === "running") {
      statusText.textContent = "Testejä suoritetaan...";

      if (
        data.current_test !== "memory_stress"
        || !data.current_progress
      ) {
        currentTestText.textContent = data.current_test
          ? "Käynnissä: " + getTestName(data.current_test)
          : "Valmistellaan testejä...";
      }

    } else if (data.status === "finished") {
      statusText.textContent =
        "Kaikki valitut testit on suoritettu.";

      currentTestText.textContent = "";

    } else if (data.status === "error") {
      statusText.textContent =
        "Testiajon suoritus epäonnistui.";

      currentTestText.textContent = data.error || "";

    } else {
      statusText.textContent =
        "Ei käynnissä olevia testejä.";

      currentTestText.textContent = "";
    }

    // Näytetään valmiin testiajon PDF-raportin latauspainike
    if (data.status === "finished" && data.run_id) {
      if (savedFileText.dataset.runId !== data.run_id) {
        savedFileText.replaceChildren();
        savedFileText.dataset.runId = data.run_id;

        if (data.database_saved) {
          const reportButton = document.createElement("button");
          reportButton.type = "button";
          reportButton.textContent = "Lataa PDF-raportti";

          reportButton.addEventListener("click", () => {
            window.location.href =
              `/api/history/${encodeURIComponent(data.run_id)}/report`;
          });

          savedFileText.appendChild(reportButton);

        } else {
          savedFileText.textContent =
            "PDF-raporttia ei voida muodostaa, koska testikertaa "
            + "ei tallennettu tietokantaan.";
        }
      }

    } else if (data.saved_file) {
      savedFileText.textContent =
        "Tulokset tallennettu: " + data.saved_file;
    }

    // Estetään painikkeiden käyttö testiajon aikana
    setRunning(data.status === "running");

    // Päivitetään testien eteneminen ja tulokset
    renderTestProgress(data);
    renderResults(data.results);

  } catch (error) {
    statusText.textContent =
      "Yhteyttä Flask-palvelimeen ei saatu.";

    currentTestText.textContent = "";
    message.textContent = error.message;

    // Painikkeet palautetaan käyttöön yhteysvirheessä.
    // Flask tarkistaa erikseen, ettei päällekkäisiä ajoja aloiteta.
    setRunning(false);
  }
}

// Yhdistetään painikkeet niiden toimintoihin
selectAllButton.addEventListener("click", selectAll);
clearAllButton.addEventListener("click", clearAll);
startButton.addEventListener("click", startTests);
smartCheckbox.addEventListener(
  "change",
  updateSmartVisibility
);

// Haetaan tietokoneen laitteistotiedot

async function loadHardwareInfo() {
  const hardwareInfo = document.getElementById("hardware-info");

  try {
    const response = await fetch("/api/hardware", { cache: "no-store" });
    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.error || "Laitteistotietoja ei saatu.");
    }

    // Yhdistetään tietokoneen valmistaja ja malli
    const computer = [
      data.computer?.manufacturer,
      data.computer?.model
    ].filter(Boolean).join(" ");

    // Yhdistetään emolevyn valmistaja ja malli
    const motherboard = [
      data.motherboard?.manufacturer,
      data.motherboard?.model
    ].filter(Boolean).join(" ");

    // Haetaan näytönohjaimet model-kentästä
    const graphics = (data.graphics_cards || [])
      .map(card => card.model)
      .filter(Boolean)
      .join(", ");

    // Haetaan tallennuslevyjen nimet ja kapasiteetit
    const storage = (data.storage_devices || [])
      .map(disk => {
        const name = disk.model || disk.name || "Tuntematon levy";

        const size = disk.size_gb != null
          ? `${disk.size_gb} GiB`
          : "Koko ei saatavilla";

        return `${name} (${size})`;
      })
      .join(", ");

    // Muodostetaan käyttöliittymässä näytettävät tiedot
    const hardware = [
      ["Tietokone: ", computer],
      ["Prosessori: ", data.cpu?.model],
      ["RAM-muisti: ", data.memory?.total_gb != null
        ? `${data.memory.total_gb} GiB`
        : null],
      ["Emolevy: ", motherboard],
      ["BIOS-versio: ", data.bios?.version],
      ["Näytönohjain: ", graphics],
      ["Tallennuslevyt: ", storage]
    ];

    // Tyhjennetään vanhat tiedot
    hardwareInfo.replaceChildren();

    // Lisätään laitteistotiedot sivulle
    for (const [name, value] of hardware) {
      const row = document.createElement("div");
      row.className = "hardware-row";

      const label = document.createElement("strong");
      label.textContent = name;

      const information = document.createElement("span");
      information.textContent = value || "Ei saatavilla";

      row.append(label, information);
      hardwareInfo.appendChild(row);
    }

    // Haetaan akun tiedot
    const battery = data.battery || {}

    // Muodostetaan akun tiedot
    const batteryDetails = [
      ["Akku: ", battery.detected === true
        ? `Tunnistettu (${battery.percent} %)`
        : "Ei tunnistettu"]
    ]

    // Lisätään akun tiedot käyttöliittymään
    for (const [name, value] of batteryDetails) {
      const row = document.createElement("div")
      row.className = "hardware-row"

      const label = document.createElement("strong")
      label.textContent = name

      const information = document.createElement("span")
      information.textContent = value

      row.append(label, information)
      hardwareInfo.appendChild(row)
    }

  } catch (error) {
    hardwareInfo.textContent = error.message;
  }
}

// haetaan tiedot
loadHardwareInfo()
updateSmartVisibility();
loadSmartDisks();

// Päivitetään testien tilanne kahden sekunnin välein
setInterval(updateStatus, 2000);

// Haetaan tilanne heti käyttöliittymän avautuessa
updateStatus();