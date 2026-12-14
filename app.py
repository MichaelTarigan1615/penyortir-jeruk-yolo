import base64
import csv
import io
import threading
import time
from datetime import datetime
from typing import List, Optional

import cv2
import numpy as np
from fastapi import FastAPI, File, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from blynk_client import BlynkClient
from config import AppConfig
from detector import OrangeDetector

app = FastAPI()
config = AppConfig()
config.load()
detector = OrangeDetector(config)
blynk = BlynkClient(config.blynk_token)

state_lock = threading.Lock()
camera_lock = threading.Lock()
camera_capture: Optional[cv2.VideoCapture] = None
camera_running = False

state = {
    "latest": None,
    "latest_batch": [],
    "counts": {"A": 0, "B": 0, "C": 0, "R": 0},
    "history": [],
    "last_record_ts": 0.0,
}


class ConfigUpdate(BaseModel):
    r_min_matang: Optional[int] = None
    rg_ratio_matang: Optional[float] = None
    batas_sedang: Optional[float] = None
    batas_besar: Optional[float] = None
    px_per_cm: Optional[float] = None
    blynk_token: Optional[str] = None
    auto_mode: Optional[bool] = None
    camera_index: Optional[int] = None


def record_batch(detections: List[dict]):
    if not detections:
        return
    now_str = datetime.now().strftime("%H:%M:%S")
    with state_lock:
        for det in detections:
            kelas = det["kelas"]
            if kelas in state["counts"]:
                state["counts"][kelas] += 1

            entry = {
                "waktu": now_str,
                "r": det["r"],
                "g": det["g"],
                "b": det["b"],
                "diameter": det["diameter"],
                "ukuran": det["ukuran"],
                "kematangan": det["kematangan"],
                "kelas": kelas,
                "kelas_nama": det["kelas_nama"],
            }
            state["history"].insert(0, entry)

        state["history"] = state["history"][:300]
        state["last_record_ts"] = time.time()
        total_count = sum(state["counts"].values())

    primary = detections[0]
    blynk.push_async(
        primary["r"],
        primary["g"],
        primary["b"],
        primary["diameter"],
        f"Kelas {primary['kelas']}",
        total_count,
    )


def generate_stream():
    global camera_running
    while True:
        with camera_lock:
            if not camera_running or camera_capture is None:
                break
            ok, frame = camera_capture.read()
        if not ok:
            time.sleep(0.05)
            continue

        annotated, detections = detector.process_frame(frame)

        with state_lock:
            state["latest"] = detections[0] if detections else None
            state["latest_batch"] = detections
            elapsed = time.time() - state["last_record_ts"]

        if detections and config.auto_mode and elapsed >= config.record_interval:
            record_batch(detections)

        ok_enc, buffer = cv2.imencode(".jpg", annotated)
        if not ok_enc:
            continue
        payload = buffer.tobytes()
        yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + payload + b"\r\n"


@app.get("/")
def root():
    return FileResponse("static/index.html")


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.post("/api/camera/start")
def start_camera():
    global camera_capture, camera_running
    with camera_lock:
        if camera_running:
            return {"running": True}
        cap = cv2.VideoCapture(config.camera_index)
        if not cap.isOpened():
            return {"running": False, "error": "Kamera tidak ditemukan"}
        camera_capture = cap
        camera_running = True
    return {"running": True}


@app.post("/api/camera/stop")
def stop_camera():
    global camera_capture, camera_running
    with camera_lock:
        camera_running = False
        if camera_capture is not None:
            camera_capture.release()
            camera_capture = None
    with state_lock:
        state["latest"] = None
        state["latest_batch"] = []
    return {"running": False}


@app.get("/video_feed")
def video_feed():
    return StreamingResponse(
        generate_stream(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )


@app.post("/api/capture")
def capture_current():
    with state_lock:
        batch = list(state["latest_batch"])
    if not batch:
        return {"recorded": False}
    record_batch(batch)
    return {"recorded": True, "count": len(batch)}


@app.post("/api/detect/image")
async def detect_image(file: UploadFile = File(...)):
    raw = await file.read()
    arr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        return {"error": "File gambar tidak valid"}

    h, w = frame.shape[:2]
    max_dim = max(h, w)
    if max_dim > 640:
        scale = 640.0 / max_dim
        frame = cv2.resize(frame, (int(w * scale), int(h * scale)))

    annotated, detections = detector.process_frame(frame)
    with state_lock:
        state["latest"] = detections[0] if detections else None
        state["latest_batch"] = detections

    if detections:
        record_batch(detections)

    _, buf = cv2.imencode(".jpg", annotated)
    encoded = base64.b64encode(buf.tobytes()).decode("utf-8")
    return {
        "image": f"data:image/jpeg;base64,{encoded}",
        "detections": detections,
    }


@app.get("/api/state")
def get_state():
    with state_lock:
        return {
            "camera_running": camera_running,
            "blynk_connected": blynk.connected,
            "latest": state["latest"],
            "counts": state["counts"],
            "history": state["history"][:50],
            "total": sum(state["counts"].values()),
            "config": {
                "r_min_matang": config.r_min_matang,
                "rg_ratio_matang": config.rg_ratio_matang,
                "batas_sedang": config.batas_sedang,
                "batas_besar": config.batas_besar,
                "px_per_cm": config.px_per_cm,
                "auto_mode": config.auto_mode,
                "camera_index": config.camera_index,
            },
        }


@app.post("/api/config")
def update_config(payload: ConfigUpdate):
    if payload.r_min_matang is not None:
        config.r_min_matang = payload.r_min_matang
    if payload.rg_ratio_matang is not None:
        config.rg_ratio_matang = max(0.5, payload.rg_ratio_matang)
    if payload.batas_sedang is not None:
        config.batas_sedang = max(1.0, payload.batas_sedang)
    if payload.batas_besar is not None:
        config.batas_besar = max(config.batas_sedang + 0.5, payload.batas_besar)
    if payload.px_per_cm is not None:
        config.px_per_cm = max(1.0, payload.px_per_cm)
    if payload.camera_index is not None:
        config.camera_index = payload.camera_index
    if payload.blynk_token is not None:
        config.blynk_token = payload.blynk_token.strip() or "AUTH_TOKEN"
        blynk.set_token(config.blynk_token)
        blynk.fetch_mode()
    if payload.auto_mode is not None:
        config.auto_mode = payload.auto_mode
        blynk.update_mode_async(config.auto_mode)
    config.save()
    return {"ok": True}


@app.post("/api/blynk/sync")
def sync_blynk_mode():
    remote_mode = blynk.fetch_mode()
    if remote_mode is not None and remote_mode != config.auto_mode:
        config.auto_mode = remote_mode
        config.save()
    return {"auto_mode": config.auto_mode, "blynk_connected": blynk.connected}


@app.post("/api/reset")
def reset_state():
    with state_lock:
        state["counts"] = {"A": 0, "B": 0, "C": 0, "R": 0}
        state["history"] = []
        state["latest"] = None
        state["latest_batch"] = []
    return {"ok": True}


@app.get("/api/export")
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["waktu", "R", "G", "B", "diameter_cm", "ukuran", "kematangan", "kelas"])
    with state_lock:
        for row in reversed(state["history"]):
            writer.writerow(
                [
                    row["waktu"],
                    row["r"],
                    row["g"],
                    row["b"],
                    row["diameter"],
                    row["ukuran"],
                    row["kematangan"],
                    row["kelas"],
                ]
            )
    return PlainTextResponse(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=dataset_jeruk.csv"},
    )


app.mount("/static", StaticFiles(directory="static"), name="static")