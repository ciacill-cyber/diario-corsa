"""Scarica lo storico Garmin in data/ come JSON. Sola lettura.

Uso:
    python pull.py          -> ultimi 12 mesi (o solo il nuovo, se gia' scaricato)
    python pull.py --all    -> tutto lo storico

Rilanciarlo scarica solo il nuovo. Ogni finestra viene salvata subito, quindi
se lo script si ferma riparte da dove era. Stampa solo caratteri ASCII.
"""
import json
import sys
import time
from datetime import date, datetime, timedelta

from garmin_api import DATA, GarminError, get

PAUSE = 0.4  # pausa tra una chiamata e l'altra (secondi)
TODAY = date.today()
REFETCH_DAYS = 3  # riscarica sempre gli ultimi giorni (dati di oggi incompleti)

STATE_FILE = DATA / "state.json"


# ---------------------------------------------------------------- utilita'

def load(name, default):
    p = DATA / name
    if p.exists():
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    return default


def save(name, obj):
    DATA.mkdir(exist_ok=True)
    p = DATA / name
    tmp = p.with_suffix(".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    tmp.replace(p)


def d(s):
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def call(path):
    time.sleep(PAUSE)
    return get(path)


def progress(label, done, total):
    total = max(total, 1)
    width = 30
    filled = int(width * min(done, total) / total)
    sys.stdout.write("\r  %-14s [%s%s] %3d%%" % (label, "#" * filled, "." * (width - filled), 100 * min(done, total) // total))
    sys.stdout.flush()


# ---------------------------------------------------------------- finestre

def fetch_windows(label, key, start, window, build_path, extract, state):
    """Scarica [start, oggi] a finestre di `window` giorni.

    build_path(a, b) -> path; extract(resp) -> dict {data: elemento}.
    Su HTTP 500 dimezza la finestra e riprova. 204/vuoto = nessun dato.
    """
    store = load(key + ".json", {})
    last = state.get(key)
    cur = max(start, d(last) - timedelta(days=REFETCH_DAYS)) if last else start
    total_days = (TODAY - cur).days + 1
    first = cur
    win = window
    while cur <= TODAY:
        end = min(cur + timedelta(days=win - 1), TODAY)
        try:
            resp = call(build_path(cur.isoformat(), end.isoformat()))
        except GarminError as e:
            if e.status == 500 and win > 1:
                win = max(1, win // 2)
                continue
            if e.status in (400, 404) or (e.status == 500 and win == 1):
                resp = None  # giorno/intervallo senza dati utili: salta
            else:
                raise
        if resp:
            store.update(extract(resp))
        save(key + ".json", store)
        state[key] = end.isoformat()
        save("state.json", state)
        progress(label, (end - first).days + 1, total_days)
        cur = end + timedelta(days=1)
        win = window
    print("")
    return store


def by_date(items, field):
    out = {}
    for it in items or []:
        k = it.get(field) if isinstance(it, dict) else None
        if k:
            out[str(k)[:10]] = it
    return out


# ---------------------------------------------------------------- attivita'

def pull_activities(start, state):
    store = {str(a["activityId"]): a for a in load("activities.json", [])}
    # se le attivita' non sono mai state completate in questo intervallo, non fermarti alle gia' note
    known = set(store) if state.get("activities") else set()
    n = 0
    page = 0
    sys.stdout.write("  attivita'      ")
    while True:
        acts = call("/activitylist-service/activities/search/activities?start=%d&limit=20" % n) or []
        stop = False
        for a in acts:
            aid = str(a.get("activityId"))
            if aid in known:
                stop = True  # da qui in poi e' gia' tutto scaricato
            if d(a.get("startTimeLocal", "1900-01-01")) < start:
                stop = True
                continue
            store[aid] = a
        page += 1
        sys.stdout.write("\r  attivita'      pagina %d, %d attivita' in archivio" % (page, len(store)))
        sys.stdout.flush()
        save("activities.json", sorted(store.values(), key=lambda a: a.get("startTimeLocal", ""), reverse=True))
        if stop or len(acts) < 20:
            break
        n += 20
    print("")
    state["activities"] = TODAY.isoformat()
    save("state.json", state)
    return store


# ---------------------------------------------------------------- main

def main():
    state = load("state.json", {})
    want_all = "--all" in sys.argv
    if want_all and state.get("range") != "all":
        # passaggio a tutto lo storico: riparti dall'inizio
        state = {"range": "all"}
    state.setdefault("range", "12m")

    if state["range"] == "all":
        start = date(2000, 1, 1)
    else:
        start = TODAY - timedelta(days=365)

    print("Scarico i dati Garmin (%s)..." % ("tutto lo storico" if state["range"] == "all" else "ultimi 12 mesi"))

    acts = pull_activities(start, state)

    # per lo storico completo, i dati giornalieri partono dalla prima attivita'
    if state["range"] == "all" and acts:
        start = min(d(a["startTimeLocal"]) for a in acts.values())
    state["start"] = start.isoformat()
    save("state.json", state)

    fetch_windows(
        "giorni", "daily", start, 60,
        lambda a, b: "/usersummary-service/v2/dailysummaries?startDate=%s&endDate=%s" % (a, b),
        lambda r: by_date(r.get("data") if isinstance(r, dict) else r, "calendarDate"),
        state,
    )
    fetch_windows(
        "sonno", "sleep", start, 31,
        lambda a, b: "/sleep-service/sleep/dailySleepSummariesByDate?startDate=%s&endDate=%s" % (a, b),
        lambda r: by_date(r if isinstance(r, list) else (r.get("data") or r.get("dailySleepSummaries") or []), "calendarDate"),
        state,
    )
    fetch_windows(
        "hrv", "hrv", start, 365,
        lambda a, b: "/hrv-service/hrv/daily/%s/%s" % (a, b),
        lambda r: by_date(r.get("hrvSummaries"), "calendarDate"),
        state,
    )
    fetch_windows(
        "peso", "weight", start, 365,
        lambda a, b: "/weight-service/weight/range/%s/%s" % (a, b),
        lambda r: by_date(r.get("dailyWeightSummaries"), "summaryDate"),
        state,
    )

    # profilo: eta' fitness e zone cardiache (piccoli, sempre aggiornati)
    profile = load("profile.json", {})
    for k, path in (
        ("fitnessAge", "/fitnessage-service/fitnessage/v2/%s" % TODAY.isoformat()),
        ("hrZones", "/biometric-service/heartRateZones/v2"),
    ):
        try:
            v = call(path)
            if v is not None:
                profile[k] = v
        except GarminError:
            pass
    save("profile.json", profile)

    # ---- riepilogo
    days = load("daily.json", {})
    nights = {k: v for k, v in load("sleep.json", {}).items() if (v or {}).get("sleepTimeSeconds")}
    act_list = load("activities.json", [])
    hrv = load("hrv.json", {})
    all_dates = [a["startTimeLocal"][:10] for a in act_list] + list(days) + list(nights)
    print("")
    print("Fatto.")
    print("  Attivita': %d" % len(act_list))
    print("  Giorni:    %d" % len(days))
    print("  Notti:     %d" % len(nights))
    print("  HRV:       %d notti" % len(hrv))
    if all_dates:
        print("  Periodo:   dal %s al %s" % (min(all_dates), max(all_dates)))


if __name__ == "__main__":
    try:
        main()
    except GarminError as e:
        print("\nERRORE:", e)
        print("Rilancia pull.py: ripartira' da dove si e' fermato.")
        sys.exit(1)
