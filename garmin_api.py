"""Client minimo, in sola lettura, per la Garmin Personal API.

Usa solo la libreria standard di Python. La chiave sta in .env.local (o nella variabile GARMIN_PERSONAL_API_KEY), il token
di accesso (valido 24 ore) in data/token.json. Niente viene mai stampato.
"""
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env.local"
DATA = ROOT / "data"
TOKEN_FILE = DATA / "token.json"

BASE = "https://personal.connectapi.garmin.com"
TOKEN_URL = BASE + "/personalapitoken-service/personal-api/personal-api-key/token"
TOKEN_MAX_AGE = 20 * 3600  # chiede un token nuovo dopo 20 ore
UA = "personal-garmin-dashboard/1.0"


class GarminError(Exception):
    def __init__(self, status, message=""):
        super().__init__(f"HTTP {status} {message}".strip())
        self.status = status


def _api_key():
    # su GitHub la chiave arriva dai segreti (variabile d'ambiente)
    value = os.environ.get("GARMIN_PERSONAL_API_KEY", "").strip()
    if value:
        return value
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith("GARMIN_PERSONAL_API_KEY="):
                value = line.split("=", 1)[1].strip()
                if value:
                    return value
    raise GarminError(0, "chiave mancante in .env.local")


def _new_token():
    req = urllib.request.Request(
        TOKEN_URL,
        data=b"",
        method="POST",
        headers={"Authorization": "ApiKey " + _api_key(), "User-Agent": UA},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            token = r.read().decode("utf-8").strip().strip('"')
    except urllib.error.HTTPError as e:
        raise GarminError(e.code, "richiesta del token rifiutata (chiave mancante, sbagliata o scaduta)") from None
    if not token:
        raise GarminError(0, "token vuoto")
    DATA.mkdir(exist_ok=True)
    TOKEN_FILE.write_text(json.dumps({"token": token, "created": time.time()}), encoding="utf-8")
    TOKEN_FILE.chmod(0o600)
    return token


def _token(force=False):
    if not force and TOKEN_FILE.exists():
        try:
            saved = json.loads(TOKEN_FILE.read_text(encoding="utf-8"))
            if time.time() - saved.get("created", 0) < TOKEN_MAX_AGE and saved.get("token"):
                return saved["token"]
        except (ValueError, OSError):
            pass
    return _new_token()


def get(path, accept="application/json", raw=False):
    """GET in sola lettura. Ritorna il JSON (o None se 204/vuoto), oppure i byte se raw=True.

    Su 401 chiede un token nuovo e riprova una volta.
    Su 429/502/503 aspetta qualche secondo e riprova.
    """
    url = BASE + path
    forced = False
    retries = 0
    while True:
        req = urllib.request.Request(
            url,
            headers={"Authorization": "Bearer " + _token(forced), "Accept": accept, "User-Agent": UA},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                body = r.read()
                if raw:
                    return body
                if r.status == 204 or not body.strip():
                    return None
                return json.loads(body.decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 401 and not forced:
                forced = True
                continue
            if e.code in (429, 502, 503) and retries < 4:
                retries += 1
                time.sleep(5 * retries)
                continue
            raise GarminError(e.code, path.split("?")[0]) from None
        except urllib.error.URLError as e:
            if retries < 3:
                retries += 1
                time.sleep(5)
                continue
            raise GarminError(0, "rete: " + str(e.reason)) from None
