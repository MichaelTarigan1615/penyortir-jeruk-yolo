import base64
import csv
import io
import threading
import time
from datetime import datetime
from typing import List, Optional

import cv2
import numpy as np
from fastapi import FastAPI, File, Query, UploadFile
from fastapi.responses import FileResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from blynk_client import BlynkClient
from config import AppConfig
from detector import OrangeDetector

app = FastAPI()
config = AppConfig()
config.load()
detector = OrangeDetector(config)
blynk = BlynkClient(config.blynk_token, config.blynk_base_url)

state_lock = threading.Lock()

state = {
    "latest": None,
    "latest_batch": [],
    "counts": {"mentah": 0, "setengah": 0, "matang": 0},
    "history": [],
    "last_record_ts": 0.0,
}


class ConfigUpdate(BaseModel):
    r_min_matang: Optional[int] = None
    rg_ratio_matang: Optional[float] = None
    rg_ratio_setengah: Optional[float] = None
    batas_sedang: Optional[float] = None
    batas_besar: Optional[float] = None
    px_per_cm: Optional[float] = None
    blynk_token: Optional[str] = None
    auto_mode: Optional[bool] = None


def resize_frame(frame: np.ndarray, max_side: int = 640) -> np.ndarray:
    h, w = frame.shape[:2]
    max_dim = max(h, w)
    if max_dim > max_side:
        scale = max_side / float(max_dim)
        return cv2.resize(frame, (int(w * scale), int(h * scale)))
    return frame


def record_batch(detections: List[dict]):
    if not detections:
        return
    now_str = datetime.now().strftime("%H:%M:%S")
    with state_lock:
        for det in detections:
            kat = det["kategori"]
            if kat == 0:
                state["counts"]["mentah"] += 1
            elif kat == 1:
                state["counts"]["setengah"] += 1
            else:
                state["counts"]["matang"] += 1

            entry = {
                "waktu": now_str,
                "r": det["r"],
                "g": det["g"],
                "b": det["b"],
                "diameter": det["diameter"],
                "ukuran": det["ukuran"],
                "kategori": kat,
                "kematangan": det["kematangan"],
                "short_label": det["short_label"],
                "grade": det["grade"],
                "status_sortir": det["status_sortir"],
            }
            state["history"].insert(0, entry)

        state["history"] = state["history"][:300]
        state["last_record_ts"] = time.time()
        c_mentah = state["counts"]["mentah"]
        c_setengah = state["counts"]["setengah"]
        c_matang = state["counts"]["matang"]

    primary = detections[0]
    kategori_ukuran = f"{primary['kematangan']} ({primary['ukuran']})"
    blynk.push_async(
        primary["r"],
        primary["g"],
        primary["b"],
        primary["diameter"],
        kategori_ukuran,
        c_mentah,
        c_setengah,
        c_matang,
        primary["status_sortir"],
    )


@app.get("/")
def root():
    return FileResponse("static/index.html")


@app.get("/favicon.ico")
def favicon():
    return Response(status_code=204)


@app.post("/api/detect/frame")
async def detect_frame(
    file: UploadFile = File(...),
    force_record: bool = Query(default=False),
):
    raw = await file.read()
    arr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        return {"error": "Frame tidak valid"}

    frame = resize_frame(frame, 640)
    h, w = frame.shape[:2]
    _, detections = detector.process_frame(frame, draw=False)

    recorded = False
    with state_lock:
        state["latest"] = detections[0] if detections else None
        state["latest_batch"] = detections
        elapsed = time.time() - state["last_record_ts"]

    if detections and (force_record or (config.auto_mode and elapsed >= config.record_interval)):
        record_batch(detections)
        recorded = True

    return {
        "frame_w": w,
        "frame_h": h,
        "detections": detections,
        "recorded": recorded,
    }


@app.post("/api/detect/image")
async def detect_image(file: UploadFile = File(...)):
    raw = await file.read()
    arr = np.frombuffer(raw, np.uint8)
    frame = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if frame is None:
        return {"error": "File gambar tidak valid"}

    frame = resize_frame(frame, 640)
    annotated, detections = detector.process_frame(frame, draw=True)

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


@app.post("/api/capture")
def capture_current():
    with state_lock:
        batch = list(state["latest_batch"])
    if not batch:
        return {"recorded": False}
    record_batch(batch)
    return {"recorded": True, "count": len(batch)}


@app.get("/api/state")
def get_state():
    with state_lock:
        latest = state["latest"]
        safe_latest = None
        if latest:
            safe_latest = {
                "r": latest["r"],
                "g": latest["g"],
                "b": latest["b"],
                "diameter": latest["diameter"],
                "ukuran": latest["ukuran"],
                "kategori": latest["kategori"],
                "kematangan": latest["kematangan"],
                "short_label": latest["short_label"],
                "grade": latest["grade"],
                "status_sortir": latest["status_sortir"],
            }
        return {
            "blynk_connected": blynk.connected,
            "latest": safe_latest,
            "counts": state["counts"],
            "history": state["history"][:50],
            "total": sum(state["counts"].values()),
            "config": {
                "r_min_matang": config.r_min_matang,
                "rg_ratio_matang": config.rg_ratio_matang,
                "rg_ratio_setengah": config.rg_ratio_setengah,
                "batas_sedang": config.batas_sedang,
                "batas_besar": config.batas_besar,
                "px_per_cm": config.px_per_cm,
                "auto_mode": config.auto_mode,
            },
        }


@app.post("/api/config")
def update_config(payload: ConfigUpdate):
    if payload.r_min_matang is not None:
        config.r_min_matang = payload.r_min_matang
    if payload.rg_ratio_matang is not None:
        config.rg_ratio_matang = max(0.5, payload.rg_ratio_matang)
    if payload.rg_ratio_setengah is not None:
        config.rg_ratio_setengah = max(0.5, min(payload.rg_ratio_setengah, config.rg_ratio_matang))
    if payload.batas_sedang is not None:
        config.batas_sedang = max(1.0, payload.batas_sedang)
    if payload.batas_besar is not None:
        config.batas_besar = max(config.batas_sedang + 0.5, payload.batas_besar)
    if payload.px_per_cm is not None:
        config.px_per_cm = max(1.0, payload.px_per_cm)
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
        state["counts"] = {"mentah": 0, "setengah": 0, "matang": 0}
        state["history"] = []
        state["latest"] = None
        state["latest_batch"] = []
    return {"ok": True}


@app.get("/api/export")
def export_csv():
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "waktu",
            "R",
            "G",
            "B",
            "diameter_cm",
            "ukuran",
            "kategori",
            "kematangan",
            "grade",
            "status_sortir",
        ]
    )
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
                    row["kategori"],
                    row["kematangan"],
                    row["grade"],
                    row["status_sortir"],
                ]
            )
    return PlainTextResponse(
        content=output.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": "attachment; filename=dataset_jeruk.csv"},
    )


app.mount("/static", StaticFiles(directory="static"), name="static")