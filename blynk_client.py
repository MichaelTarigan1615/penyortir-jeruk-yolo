import threading
import requests


class BlynkClient:
    def __init__(self, token: str, base_url: str = "https://sgp1.blynk.cloud/external/api"):
        self.token = token
        self.base_url = base_url.rstrip("/")
        self.connected = False

    def set_token(self, token: str):
        self.token = token.strip()
        if not self._is_valid_token():
            self.connected = False

    def _is_valid_token(self) -> bool:
        return bool(self.token) and self.token != "AUTH_TOKEN"

    def push_async(
        self,
        r_val: int,
        g_val: int,
        b_val: int,
        diameter: float,
        kategori_ukuran: str,
        count_mentah: int,
        count_setengah: int,
        count_matang: int,
        status_sortir: str,
    ):
        if not self._is_valid_token():
            self.connected = False
            return
        thread = threading.Thread(
            target=self._push_worker,
            args=(
                r_val,
                g_val,
                b_val,
                diameter,
                kategori_ukuran,
                count_mentah,
                count_setengah,
                count_matang,
                status_sortir,
            ),
            daemon=True,
        )
        thread.start()

    def _push_worker(
        self,
        r_val: int,
        g_val: int,
        b_val: int,
        diameter: float,
        kategori_ukuran: str,
        count_mentah: int,
        count_setengah: int,
        count_matang: int,
        status_sortir: str,
    ):
        try:
            url = f"{self.base_url}/batch/update"
            params = {
                "token": self.token,
                "v0": r_val,
                "v1": g_val,
                "v2": b_val,
                "v3": round(diameter, 2),
                "v4": kategori_ukuran,
                "v5": count_mentah,
                "v6": count_setengah,
                "v7": count_matang,
                "v8": status_sortir,
            }
            resp = requests.get(url, params=params, timeout=3)
            self.connected = resp.status_code == 200
            if resp.status_code != 200:
                print("Blynk push error:", resp.status_code, resp.text)
        except requests.RequestException as exc:
            self.connected = False
            print("Blynk push exception:", exc)

    def update_mode_async(self, auto_mode: bool):
        if not self._is_valid_token():
            self.connected = False
            return
        thread = threading.Thread(
            target=self._update_mode_worker,
            args=(auto_mode,),
            daemon=True,
        )
        thread.start()

    def _update_mode_worker(self, auto_mode: bool):
        try:
            url = f"{self.base_url}/update"
            params = {"token": self.token, "v9": 1 if auto_mode else 0}
            resp = requests.get(url, params=params, timeout=3)
            self.connected = resp.status_code == 200
        except requests.RequestException:
            self.connected = False

    def fetch_mode(self):
        if not self._is_valid_token():
            self.connected = False
            return None
        try:
            url = f"{self.base_url}/get?token={self.token}&v9"
            resp = requests.get(url, timeout=3)
            if resp.status_code == 200:
                self.connected = True
                raw = resp.text.strip()
                if raw.startswith("{"):
                    val = str(resp.json().get("v9", "")).strip()
                else:
                    val = raw.strip('[]" ')
                return val == "1"
            self.connected = False
            return None
        except requests.RequestException:
            self.connected = False
            return None