import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import List

SETTINGS_FILE = Path("settings.json")


@dataclass
class AppConfig:
    model_path: str = "yolov8s-seg.pt"
    target_classes: List[int] = field(default_factory=lambda: [49, 47, 32])
    conf_threshold: float = 0.15
    r_min_matang: int = 135
    rg_ratio_matang: float = 1.15
    batas_sedang: float = 6.0
    batas_besar: float = 8.0
    px_per_cm: float = 28.0
    blynk_token: str = "GxavPebvcPfYF_pFVjaNjSti8aBqyDAi"
    auto_mode: bool = True
    record_interval: float = 2.5
    camera_index: int = 0

    def load(self):
        env_token = os.getenv("BLYNK_AUTH_TOKEN", "").strip()
        if env_token:
            self.blynk_token = env_token
        if not SETTINGS_FILE.exists():
            return
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        keys = (
            "r_min_matang",
            "rg_ratio_matang",
            "batas_sedang",
            "batas_besar",
            "px_per_cm",
            "blynk_token",
            "auto_mode",
            "camera_index",
        )
        for key in keys:
            if key in data:
                if key == "blynk_token" and env_token:
                    continue
                setattr(self, key, data[key])

    def save(self):
        data = asdict(self)
        payload = {
            "r_min_matang": data["r_min_matang"],
            "rg_ratio_matang": data["rg_ratio_matang"],
            "batas_sedang": data["batas_sedang"],
            "batas_besar": data["batas_besar"],
            "px_per_cm": data["px_per_cm"],
            "blynk_token": data["blynk_token"],
            "auto_mode": data["auto_mode"],
            "camera_index": data["camera_index"],
        }
        SETTINGS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")