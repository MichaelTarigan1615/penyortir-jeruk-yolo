const btnCamera = document.getElementById("btnCamera");
const btnCameraText = document.getElementById("btnCameraText");
const btnCapture = document.getElementById("btnCapture");
const btnReset = document.getElementById("btnReset");
const btnSaveConfig = document.getElementById("btnSaveConfig");
const fileInput = document.getElementById("fileInput");
const viewport = document.getElementById("viewport");
const streamImg = document.getElementById("streamImg");
const emptyState = document.getElementById("emptyState");
const stageBadge = document.getElementById("stageBadge");
const blynkStatus = document.getElementById("blynkStatus");
const blynkStatusText = blynkStatus.querySelector(".status-text");

const countA = document.getElementById("countA");
const countB = document.getElementById("countB");
const countC = document.getElementById("countC");
const countR = document.getElementById("countR");
const barA = document.getElementById("barA");
const barB = document.getElementById("barB");
const barC = document.getElementById("barC");
const barR = document.getElementById("barR");

const rgbSwatch = document.getElementById("rgbSwatch");
const valKelas = document.getElementById("valKelas");
const valDetail = document.getElementById("valDetail");
const valR = document.getElementById("valR");
const valG = document.getElementById("valG");
const valB = document.getElementById("valB");
const valDiameter = document.getElementById("valDiameter");

const toggleAuto = document.getElementById("toggleAuto");
const inputRMin = document.getElementById("inputRMin");
const inputRGRatio = document.getElementById("inputRGRatio");
const inputSedang = document.getElementById("inputSedang");
const inputBesar = document.getElementById("inputBesar");
const inputScale = document.getElementById("inputScale");
const inputCamIndex = document.getElementById("inputCamIndex");
const historyCount = document.getElementById("historyCount");
const historyBody = document.getElementById("historyBody");

let cameraActive = false;
let initializedConfig = false;

function setStageState(mode) {
  if (mode === "live") {
    stageBadge.textContent = "LIVE";
    stageBadge.className = "stage-badge live";
    streamImg.classList.remove("hidden");
    emptyState.classList.add("hidden");
  } else if (mode === "image") {
    stageBadge.textContent = "FOTO";
    stageBadge.className = "stage-badge";
    streamImg.classList.remove("hidden");
    emptyState.classList.add("hidden");
  } else {
    stageBadge.className = "stage-badge hidden";
    streamImg.classList.add("hidden");
    emptyState.classList.remove("hidden");
  }
}

async function toggleCamera() {
  btnCamera.disabled = true;
  try {
    if (!cameraActive) {
      const res = await fetch("/api/camera/start", { method: "POST" });
      const data = await res.json();
      if (data.running) {
        cameraActive = true;
        streamImg.src = `/video_feed?t=${Date.now()}`;
        setStageState("live");
        btnCamera.classList.add("active");
        btnCameraText.textContent = "Hentikan Kamera";
        btnCapture.disabled = false;
      } else {
        alert(data.error || "Gagal membuka kamera");
      }
    } else {
      await fetch("/api/camera/stop", { method: "POST" });
      cameraActive = false;
      streamImg.src = "";
      setStageState("idle");
      btnCamera.classList.remove("active");
      btnCameraText.textContent = "Mulai Kamera";
      btnCapture.disabled = true;
    }
  } finally {
    btnCamera.disabled = false;
  }
}

async function uploadImageFile(file) {
  if (!file || !file.type.startsWith("image/")) return;

  if (cameraActive) {
    await toggleCamera();
  }

  const formData = new FormData();
  formData.append("file", file);

  const res = await fetch("/api/detect/image", {
    method: "POST",
    body: formData,
  });
  const data = await res.json();

  if (data.image) {
    streamImg.src = data.image;
    setStageState("image");
  }
  await refreshState();
}

async function handleImageUpload(event) {
  const file = event.target.files[0];
  fileInput.value = "";
  await uploadImageFile(file);
}

async function saveConfig() {
  const payload = {
    r_min_matang: parseInt(inputRMin.value, 10),
    rg_ratio_matang: parseFloat(inputRGRatio.value),
    batas_sedang: parseFloat(inputSedang.value),
    batas_besar: parseFloat(inputBesar.value),
    px_per_cm: parseFloat(inputScale.value),
    camera_index: parseInt(inputCamIndex.value, 10),
    auto_mode: toggleAuto.checked,
  };
  btnSaveConfig.disabled = true;
  try {
    await fetch("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    btnSaveConfig.textContent = "Tersimpan";
    setTimeout(() => {
      btnSaveConfig.textContent = "Simpan";
    }, 1400);
    await refreshState();
  } finally {
    btnSaveConfig.disabled = false;
  }
}

async function refreshState() {
  const res = await fetch("/api/state");
  const data = await res.json();

  const a = data.counts.A || 0;
  const b = data.counts.B || 0;
  const c = data.counts.C || 0;
  const r = data.counts.R || 0;
  const totalCount = a + b + c + r;

  countA.textContent = a;
  countB.textContent = b;
  countC.textContent = c;
  countR.textContent = r;

  if (totalCount > 0) {
    barA.style.width = `${(a / totalCount) * 100}%`;
    barB.style.width = `${(b / totalCount) * 100}%`;
    barC.style.width = `${(c / totalCount) * 100}%`;
    barR.style.width = `${(r / totalCount) * 100}%`;
  } else {
    barA.style.width = "0%";
    barB.style.width = "0%";
    barC.style.width = "0%";
    barR.style.width = "0%";
  }

  if (data.latest) {
    valKelas.textContent = `Kelas ${data.latest.kelas} · ${data.latest.kelas_nama}`;
    valDetail.textContent = `${data.latest.kematangan} · ${data.latest.ukuran}`;
    valR.textContent = data.latest.r;
    valG.textContent = data.latest.g;
    valB.textContent = data.latest.b;
    valDiameter.textContent = `${data.latest.diameter.toFixed(1)} cm`;
    rgbSwatch.style.backgroundColor = `rgb(${data.latest.r}, ${data.latest.g}, ${data.latest.b})`;
  } else {
    valKelas.textContent = "-";
    valDetail.textContent = "-";
    valR.textContent = "-";
    valG.textContent = "-";
    valB.textContent = "-";
    valDiameter.textContent = "-";
    rgbSwatch.style.backgroundColor = "#e2e8f0";
  }

  if (data.blynk_connected) {
    blynkStatusText.textContent = "Blynk Online";
    blynkStatus.className = "status-pill online";
  } else {
    blynkStatusText.textContent = "Blynk Offline";
    blynkStatus.className = "status-pill offline";
  }

  if (!initializedConfig) {
    inputRMin.value = data.config.r_min_matang;
    inputRGRatio.value = data.config.rg_ratio_matang;
    inputSedang.value = data.config.batas_sedang;
    inputBesar.value = data.config.batas_besar;
    inputScale.value = data.config.px_per_cm;
    inputCamIndex.value = data.config.camera_index;
    toggleAuto.checked = data.config.auto_mode;
    initializedConfig = true;
  }

  historyCount.textContent = data.total;

  if (data.history.length === 0) {
    historyBody.innerHTML = '<tr><td colspan="4" class="muted">Belum ada data</td></tr>';
  } else {
    historyBody.innerHTML = data.history
      .map(
        (item) => `
        <tr>
          <td class="mono">${item.waktu}</td>
          <td class="mono">${item.r},${item.g},${item.b}</td>
          <td class="mono">${item.diameter.toFixed(1)}</td>
          <td><span class="tag tag-${item.kelas}">Kelas ${item.kelas}</span></td>
        </tr>`
      )
      .join("");
  }
}

btnCamera.addEventListener("click", toggleCamera);
fileInput.addEventListener("change", handleImageUpload);
btnSaveConfig.addEventListener("click", saveConfig);

viewport.addEventListener("dragover", (e) => {
  e.preventDefault();
  viewport.classList.add("dragover");
});

viewport.addEventListener("dragleave", () => {
  viewport.classList.remove("dragover");
});

viewport.addEventListener("drop", async (e) => {
  e.preventDefault();
  viewport.classList.remove("dragover");
  const file = e.dataTransfer.files[0];
  await uploadImageFile(file);
});

toggleAuto.addEventListener("change", async () => {
  await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ auto_mode: toggleAuto.checked }),
  });
});

btnCapture.addEventListener("click", async () => {
  await fetch("/api/capture", { method: "POST" });
  await refreshState();
});

btnReset.addEventListener("click", async () => {
  await fetch("/api/reset", { method: "POST" });
  await refreshState();
});

refreshState();
setInterval(refreshState, 1000);
setInterval(() => {
  fetch("/api/blynk/sync", { method: "POST" })
    .then((r) => r.json())
    .then((d) => {
      toggleAuto.checked = d.auto_mode;
    })
    .catch(() => {});
}, 4000);