const btnCamera = document.getElementById("btnCamera");
const btnCameraText = document.getElementById("btnCameraText");
const btnFlipCamera = document.getElementById("btnFlipCamera");
const btnCapture = document.getElementById("btnCapture");
const btnReset = document.getElementById("btnReset");
const btnSaveConfig = document.getElementById("btnSaveConfig");
const fileInput = document.getElementById("fileInput");
const viewport = document.getElementById("viewport");
const cameraVideo = document.getElementById("cameraVideo");
const overlayCanvas = document.getElementById("overlayCanvas");
const overlayCtx = overlayCanvas.getContext("2d");
const streamImg = document.getElementById("streamImg");
const emptyState = document.getElementById("emptyState");
const stageBadge = document.getElementById("stageBadge");
const blynkStatus = document.getElementById("blynkStatus");
const blynkStatusText = blynkStatus.querySelector(".status-text");

const countMentah = document.getElementById("countMentah");
const countSetengah = document.getElementById("countSetengah");
const countMatang = document.getElementById("countMatang");
const barMentah = document.getElementById("barMentah");
const barSetengah = document.getElementById("barSetengah");
const barMatang = document.getElementById("barMatang");

const rgbSwatch = document.getElementById("rgbSwatch");
const valKategori = document.getElementById("valKategori");
const valStatus = document.getElementById("valStatus");
const valR = document.getElementById("valR");
const valG = document.getElementById("valG");
const valB = document.getElementById("valB");
const valDiameter = document.getElementById("valDiameter");

const toggleAuto = document.getElementById("toggleAuto");
const inputRMin = document.getElementById("inputRMin");
const inputRGMatang = document.getElementById("inputRGMatang");
const inputRGSetengah = document.getElementById("inputRGSetengah");
const inputSedang = document.getElementById("inputSedang");
const inputBesar = document.getElementById("inputBesar");
const inputScale = document.getElementById("inputScale");
const historyCount = document.getElementById("historyCount");
const historyBody = document.getElementById("historyBody");

const captureCanvas = document.createElement("canvas");
const captureCtx = captureCanvas.getContext("2d");

const CATEGORY_COLORS = {
  0: { stroke: "#16a34a", fill: "rgba(22, 163, 74, 0.24)" },
  1: { stroke: "#eab308", fill: "rgba(234, 179, 8, 0.24)" },
  2: { stroke: "#f97316", fill: "rgba(249, 115, 22, 0.24)" },
};

let mediaStream = null;
let cameraActive = false;
let facingMode = "environment";
let frameTimer = null;
let frameBusy = false;
let initializedConfig = false;

function setStageState(mode) {
  if (mode === "live") {
    stageBadge.textContent = "LIVE";
    stageBadge.className = "stage-badge live";
    cameraVideo.classList.remove("hidden");
    overlayCanvas.classList.remove("hidden");
    streamImg.classList.add("hidden");
    emptyState.classList.add("hidden");
    btnFlipCamera.classList.remove("hidden");
  } else if (mode === "image") {
    stageBadge.textContent = "FOTO";
    stageBadge.className = "stage-badge";
    cameraVideo.classList.add("hidden");
    overlayCanvas.classList.add("hidden");
    streamImg.classList.remove("hidden");
    emptyState.classList.add("hidden");
    btnFlipCamera.classList.add("hidden");
  } else {
    stageBadge.className = "stage-badge hidden";
    cameraVideo.classList.add("hidden");
    overlayCanvas.classList.add("hidden");
    streamImg.classList.add("hidden");
    emptyState.classList.remove("hidden");
    btnFlipCamera.classList.add("hidden");
  }
}

function drawDetections(detections, frameW, frameH) {
  if (overlayCanvas.width !== frameW || overlayCanvas.height !== frameH) {
    overlayCanvas.width = frameW;
    overlayCanvas.height = frameH;
  }
  overlayCtx.clearRect(0, 0, frameW, frameH);
  overlayCtx.font = "600 13px 'Plus Jakarta Sans', sans-serif";

  detections.forEach((det) => {
    const palette = CATEGORY_COLORS[det.kategori] || CATEGORY_COLORS[0];
    const [x1, y1, x2, y2] = det.box;

    if (det.polygon && det.polygon.length >= 3) {
      overlayCtx.beginPath();
      overlayCtx.moveTo(det.polygon[0][0], det.polygon[0][1]);
      for (let i = 1; i < det.polygon.length; i++) {
        overlayCtx.lineTo(det.polygon[i][0], det.polygon[i][1]);
      }
      overlayCtx.closePath();
      overlayCtx.fillStyle = palette.fill;
      overlayCtx.fill();
      overlayCtx.lineWidth = 2.5;
      overlayCtx.strokeStyle = palette.stroke;
      overlayCtx.stroke();
    } else {
      overlayCtx.lineWidth = 2.5;
      overlayCtx.strokeStyle = palette.stroke;
      overlayCtx.strokeRect(x1, y1, x2 - x1, y2 - y1);
    }

    const label = det.caption || det.short_label;
    const textWidth = overlayCtx.measureText(label).width;
    const boxH = 22;
    const boxY = Math.max(0, y1 - boxH);

    overlayCtx.fillStyle = palette.stroke;
    overlayCtx.fillRect(x1, boxY, textWidth + 12, boxH);
    overlayCtx.fillStyle = "#ffffff";
    overlayCtx.fillText(label, x1 + 6, boxY + 15);
  });
}

async function sendCurrentFrame(forceRecord = false) {
  if (!cameraActive || frameBusy || cameraVideo.readyState < 2) return;
  const vw = cameraVideo.videoWidth;
  const vh = cameraVideo.videoHeight;
  if (!vw || !vh) return;

  frameBusy = true;
  try {
    const scale = Math.min(1, 640 / Math.max(vw, vh));
    const cw = Math.round(vw * scale);
    const ch = Math.round(vh * scale);
    captureCanvas.width = cw;
    captureCanvas.height = ch;
    captureCtx.drawImage(cameraVideo, 0, 0, cw, ch);

    const blob = await new Promise((resolve) =>
      captureCanvas.toBlob(resolve, "image/jpeg", 0.78)
    );
    if (!blob || !cameraActive) return;

    const formData = new FormData();
    formData.append("file", blob, "frame.jpg");

    const url = forceRecord
      ? "/api/detect/frame?force_record=true"
      : "/api/detect/frame";
    const res = await fetch(url, { method: "POST", body: formData });
    const data = await res.json();

    if (cameraActive && data.detections) {
      drawDetections(data.detections, data.frame_w, data.frame_h);
      if (data.recorded || forceRecord) {
        await refreshState();
      }
    }
  } catch {
  } finally {
    frameBusy = false;
  }
}

async function startBrowserCamera() {
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    alert("Browser tidak mendukung akses kamera.");
    return;
  }
  try {
    mediaStream = await navigator.mediaDevices.getUserMedia({
      video: { facingMode: { ideal: facingMode } },
      audio: false,
    });
  } catch {
    try {
      mediaStream = await navigator.mediaDevices.getUserMedia({
        video: true,
        audio: false,
      });
    } catch {
      alert("Izin kamera ditolak atau kamera tidak tersedia.");
      return;
    }
  }

  cameraVideo.srcObject = mediaStream;
  await cameraVideo.play();
  cameraActive = true;
  setStageState("live");
  btnCamera.classList.add("active");
  btnCameraText.textContent = "Hentikan Kamera";
  btnCapture.disabled = false;

  if (frameTimer) clearInterval(frameTimer);
  frameTimer = setInterval(() => sendCurrentFrame(false), 500);
}

function stopBrowserCamera() {
  if (frameTimer) {
    clearInterval(frameTimer);
    frameTimer = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((track) => track.stop());
    mediaStream = null;
  }
  cameraVideo.srcObject = null;
  overlayCtx.clearRect(0, 0, overlayCanvas.width, overlayCanvas.height);
  cameraActive = false;
  setStageState("idle");
  btnCamera.classList.remove("active");
  btnCameraText.textContent = "Mulai Kamera";
  btnCapture.disabled = true;
}

async function toggleCamera() {
  btnCamera.disabled = true;
  try {
    if (!cameraActive) {
      await startBrowserCamera();
    } else {
      stopBrowserCamera();
    }
  } finally {
    btnCamera.disabled = false;
  }
}

async function flipCamera() {
  if (!cameraActive) return;
  facingMode = facingMode === "environment" ? "user" : "environment";
  stopBrowserCamera();
  await startBrowserCamera();
}

async function uploadImageFile(file) {
  if (!file || !file.type.startsWith("image/")) return;

  if (cameraActive) {
    stopBrowserCamera();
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
    rg_ratio_matang: parseFloat(inputRGMatang.value),
    rg_ratio_setengah: parseFloat(inputRGSetengah.value),
    batas_sedang: parseFloat(inputSedang.value),
    batas_besar: parseFloat(inputBesar.value),
    px_per_cm: parseFloat(inputScale.value),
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

  const mentah = data.counts.mentah || 0;
  const setengah = data.counts.setengah || 0;
  const matang = data.counts.matang || 0;
  const totalCount = mentah + setengah + matang;

  countMentah.textContent = mentah;
  countSetengah.textContent = setengah;
  countMatang.textContent = matang;

  if (totalCount > 0) {
    barMentah.style.width = `${(mentah / totalCount) * 100}%`;
    barSetengah.style.width = `${(setengah / totalCount) * 100}%`;
    barMatang.style.width = `${(matang / totalCount) * 100}%`;
  } else {
    barMentah.style.width = "0%";
    barSetengah.style.width = "0%";
    barMatang.style.width = "0%";
  }

  if (data.latest) {
    valKategori.textContent = `${data.latest.kematangan} (${data.latest.ukuran})`;
    valStatus.textContent = data.latest.status_sortir;
    valR.textContent = data.latest.r;
    valG.textContent = data.latest.g;
    valB.textContent = data.latest.b;
    valDiameter.textContent = `${data.latest.diameter.toFixed(1)} cm`;
    rgbSwatch.style.backgroundColor = `rgb(${data.latest.r}, ${data.latest.g}, ${data.latest.b})`;
  } else {
    valKategori.textContent = "-";
    valStatus.textContent = "-";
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
    inputRGMatang.value = data.config.rg_ratio_matang;
    inputRGSetengah.value = data.config.rg_ratio_setengah;
    inputSedang.value = data.config.batas_sedang;
    inputBesar.value = data.config.batas_besar;
    inputScale.value = data.config.px_per_cm;
    toggleAuto.checked = data.config.auto_mode;
    initializedConfig = true;
  }

  historyCount.textContent = data.total;

  if (data.history.length === 0) {
    historyBody.innerHTML = '<tr><td colspan="4" class="muted">Belum ada data</td></tr>';
  } else {
    historyBody.innerHTML = data.history
      .map((item) => {
        const suffix = item.kategori === 2 ? ` · ${item.grade.slice(-1)}` : "";
        return `
        <tr>
          <td class="mono">${item.waktu}</td>
          <td class="mono">${item.r},${item.g},${item.b}</td>
          <td class="mono">${item.diameter.toFixed(1)}</td>
          <td><span class="tag tag-${item.kategori}">${item.short_label}${suffix}</span></td>
        </tr>`;
      })
      .join("");
  }
}

btnCamera.addEventListener("click", toggleCamera);
btnFlipCamera.addEventListener("click", flipCamera);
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
  if (cameraActive) {
    await sendCurrentFrame(true);
  } else {
    await fetch("/api/capture", { method: "POST" });
    await refreshState();
  }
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