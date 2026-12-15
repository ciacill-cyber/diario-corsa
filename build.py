"""Legge data/ e produce dashboard.html (un solo file, dati incorporati).

Nella pagina finiscono solo numeri gia' calcolati: niente chiave, niente token,
niente coordinate GPS.
"""
import json
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
TODAY = date.today()

RUN_KEYS = ("running", "treadmill_running", "trail_running", "street_running",
            "track_running", "virtual_run", "indoor_running", "ultra_run")


def load(name, default):
    p = DATA / name
    if not p.exists():
        return default
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def d(s):
    return datetime.strptime(s[:10], "%Y-%m-%d").date()


def sport(type_key):
    t = type_key or ""
    if t in RUN_KEYS or t.endswith("_running") or t == "running":
        return "Corsa"
    if "cycl" in t or "bik" in t or "ride" in t:
        return "Bici"
    return "Altro"


def num(x, nd=1):
    return None if x is None else round(float(x), nd)


def avg(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def monday(x):
    return x - timedelta(days=x.weekday())


# ------------------------------------------------------------------ attivita'

acts = load("activities.json", [])
runs = []
for a in acts:
    tk = (a.get("activityType") or {}).get("typeKey", "")
    a["_sport"] = sport(tk)
    a["_d"] = d(a["startTimeLocal"])
    if a["_sport"] == "Corsa" and (a.get("distance") or 0) > 500 and (a.get("duration") or 0) > 0:
        km = a["distance"] / 1000
        runs.append({
            "d": a["startTimeLocal"][:10],
            "h": a["startTimeLocal"][11:16],
            "n": a.get("activityName") or "",
            "ty": tk,
            "km": round(km, 2),
            "s": round(a["duration"]),
            "p": round(a["duration"] / km, 1),
            "hr": num(a.get("averageHR"), 0),
            "mhr": num(a.get("maxHR"), 0),
            "el": num(a.get("elevationGain"), 0),
            "ld": num(a.get("activityTrainingLoad"), 0),
            "te": num(a.get("aerobicTrainingEffect")),
            "ta": num(a.get("anaerobicTrainingEffect")),
            "lb": a.get("trainingEffectLabel"),
            "cad": num(a.get("averageRunningCadenceInStepsPerMinute"), 0),
            "st": num(a.get("avgStrideLength"), 0),
            "gct": num(a.get("avgGroundContactTime"), 0),
            "vo": num(a.get("avgVerticalOscillation")),
            "pw": num(a.get("avgPower"), 0),
            "bb": a.get("differenceBodyBattery"),
            "f1": num(a.get("fastestSplit_1000"), 0),
            "f5": num(a.get("fastestSplit_5000"), 0),
            "f10": num(a.get("fastestSplit_10000"), 0),
            "f21": num(a.get("fastestSplit_21098"), 0),
            "f42": num(a.get("fastestSplit_42195"), 0),
        })
runs.sort(key=lambda r: r["d"] + r["h"])

# ------------------------------------------------------------------ settimane

weeks = defaultdict(lambda: {
    "km": {"Corsa": 0, "Bici": 0, "Altro": 0},
    "h": {"Corsa": 0, "Bici": 0, "Altro": 0},
    "n": {"Corsa": 0, "Bici": 0, "Altro": 0},
    "z": [0, 0, 0, 0, 0], "lb": defaultdict(int), "ld": 0,
})
for a in acts:
    w = weeks[monday(a["_d"]).isoformat()]
    s = a["_sport"]
    w["km"][s] += (a.get("distance") or 0) / 1000
    w["h"][s] += (a.get("duration") or 0) / 3600
    w["n"][s] += 1
    for i in range(5):
        w["z"][i] += (a.get("hrTimeInZone_%d" % (i + 1)) or 0) / 3600
    if a.get("trainingEffectLabel"):
        w["lb"][a["trainingEffectLabel"]] += 1
    w["ld"] += a.get("activityTrainingLoad") or 0

week_list = []
if acts:
    wk = monday(min(a["_d"] for a in acts))
    while wk <= TODAY:
        w = weeks.get(wk.isoformat())
        if w:
            week_list.append({
                "w": wk.isoformat(),
                "rk": round(w["km"]["Corsa"], 2), "bk": round(w["km"]["Bici"], 2), "ok": round(w["km"]["Altro"], 2),
                "rh": round(w["h"]["Corsa"], 2), "bh": round(w["h"]["Bici"], 2), "oh": round(w["h"]["Altro"], 2),
                "rn": w["n"]["Corsa"], "bn": w["n"]["Bici"], "on": w["n"]["Altro"],
                "z": [round(x, 2) for x in w["z"]], "lb": dict(w["lb"]), "ld": round(w["ld"]),
            })
        else:
            week_list.append({"w": wk.isoformat(), "rk": 0, "bk": 0, "ok": 0, "rh": 0, "bh": 0, "oh": 0,
                              "rn": 0, "bn": 0, "on": 0, "z": [0] * 5, "lb": {}, "ld": 0})
        wk += timedelta(days=7)

# ------------------------------------------------------------------ mesi (corsa)

months = defaultdict(list)
for r in runs:
    months[r["d"][:7]].append(r)
month_list = []
for m in sorted(months):
    rs = months[m]
    long_ = [r for r in rs if r["km"] >= 3]
    eff = [r["km"] * 1000 / (r["s"] / 60) / r["hr"] for r in rs if r["hr"]]
    f5 = [r["f5"] for r in rs if r["f5"]]
    f1 = [r["f1"] for r in rs if r["f1"]]
    f10 = [r["f10"] for r in rs if r["f10"]]
    month_list.append({
        "m": m + "-15",
        "km": round(sum(r["km"] for r in rs), 1),
        "n": len(rs),
        "p": round(sum(r["s"] for r in long_) / sum(r["km"] for r in long_), 1) if long_ else None,
        "eff": round(avg(eff), 3) if eff else None,
        "hr": num(avg([r["hr"] for r in rs]), 0),
        "cad": num(avg([r["cad"] for r in rs]), 0),
        "st": num(avg([r["st"] for r in rs]), 0),
        "gct": num(avg([r["gct"] for r in rs]), 0),
        "vo": num(avg([r["vo"] for r in rs]), 1),
        "pw": num(avg([r["pw"] for r in rs]), 0),
        "b1": min(f1) if f1 else None,
        "b5": round(min(f5) / 5, 1) if f5 else None,
        "b10": round(min(f10) / 10, 1) if f10 else None,
    })

# ------------------------------------------------------------------ giorni

daily = load("daily.json", {})
sleep = load("sleep.json", {})
hrv = load("hrv.json", {})
weight = load("weight.json", {})

load_by_day = defaultdict(float)
for a in acts:
    load_by_day[a["_d"].isoformat()] += a.get("activityTrainingLoad") or 0

all_days = sorted(set(daily) | set(sleep) | set(hrv) | set(load_by_day))
first_day = d(all_days[0]) if all_days else TODAY
days = []
x = first_day
loads = []
while x <= TODAY:
    k = x.isoformat()
    dy = daily.get(k) or {}
    sl = sleep.get(k) or {}
    hv = hrv.get(k) or {}
    wt = weight.get(k) or {}
    hr = dy.get("heartRate") or {}
    bb = dy.get("bodyBattery") or {}
    st = dy.get("stress") or {}
    mv = (dy.get("movement") or {}).get("steps") or {}
    im = dy.get("intensityMinutes") or {}
    loads.append(load_by_day.get(k, 0))
    acute = sum(loads[-7:])
    chronic = sum(loads[-28:]) / 4
    sleep_s = sl.get("sleepTimeSeconds")
    base = hv.get("baseline") or {}
    lw = (wt.get("latestWeight") or {}).get("weight") if isinstance(wt.get("latestWeight"), dict) else None
    days.append([
        k,
        hr.get("restingValue"),
        hv.get("lastNightAvg"), hv.get("weeklyAvg"), base.get("balancedLow"), base.get("balancedUpper"),
        round(sleep_s / 3600, 2) if sleep_s else None,
        round((sl.get("deepSleepSeconds") or 0) / 3600, 2) if sleep_s else None,
        round((sl.get("lightSleepSeconds") or 0) / 3600, 2) if sleep_s else None,
        round((sl.get("remSleepSeconds") or 0) / 3600, 2) if sleep_s else None,
        round((sl.get("awakeSleepSeconds") or 0) / 3600, 2) if sleep_s else None,
        ((sl.get("sleepScores") or {}).get("overall") or {}).get("value") if sleep_s else None,
        bb.get("maxValue"), bb.get("minValue"),
        st.get("avgLevel") if (st.get("avgLevel") or -1) >= 0 else None,
        mv.get("value"),
        (im.get("moderate") or 0) + 2 * (im.get("vigorous") or 0) if im else None,
        round(acute) if chronic > 0 else None,
        round(chronic) if chronic > 0 else None,
        round(lw / 1000, 1) if lw else None,
        hv.get("status"),
    ])
    x += timedelta(days=1)
DAY_COLS = ["d", "rhr", "hrv", "hrvW", "hrvLo", "hrvHi", "sl", "deep", "light", "rem", "awake", "slSc",
            "bbMax", "bbMin", "stress", "steps", "im", "acute", "chronic", "kg", "hrvSt"]


def day_col(name):
    i = DAY_COLS.index(name)
    return [r[i] for r in days]


def last_val(name, within=3):
    i = DAY_COLS.index(name)
    for r in reversed(days[-within:]):
        if r[i] is not None:
            return r[i], r[0]
    return None, None


def mean_last(name, n, skip=0):
    i = DAY_COLS.index(name)
    sel = days[-(n + skip):len(days) - skip] if skip else days[-n:]
    return avg([r[i] for r in sel])


# ------------------------------------------------------------------ KPI

this_mon = monday(TODAY)
wk_idx = {w["w"]: w for w in week_list}
cur = wk_idx.get(this_mon.isoformat(), {"rk": 0, "rh": 0, "rn": 0, "bk": 0, "bh": 0, "bn": 0, "ok": 0, "oh": 0, "on": 0})
prev_weeks = [wk_idx.get((this_mon - timedelta(days=7 * i)).isoformat()) for i in range(1, 9)]
prev_weeks = [w for w in prev_weeks if w] or [{"rk": 0, "rh": 0, "rn": 0, "bk": 0, "bh": 0, "bn": 0, "ok": 0, "oh": 0, "on": 0}]


def runs_between(a, b):
    return [r for r in runs if a <= d(r["d"]) <= b]


def pace_of(rs):
    rs = [r for r in rs if r["km"] >= 3]
    km = sum(r["km"] for r in rs)
    return round(sum(r["s"] for r in rs) / km, 1) if km else None


def eff_of(rs):
    e = [r["km"] * 1000 / (r["s"] / 60) / r["hr"] for r in rs if r["hr"]]
    return round(avg(e), 3) if e else None


def best(rs, key):
    v = [(r[key], r["d"]) for r in rs if r.get(key)]
    return min(v) if v else (None, None)


r28 = runs_between(TODAY - timedelta(days=27), TODAY)
r28p = runs_between(TODAY - timedelta(days=55), TODAY - timedelta(days=28))
r90 = runs_between(TODAY - timedelta(days=89), TODAY)
r90y = runs_between(TODAY - timedelta(days=365 + 89), TODAY - timedelta(days=365))
r365 = runs_between(TODAY - timedelta(days=364), TODAY)

zones28 = [0] * 5
for a in acts:
    if (TODAY - a["_d"]).days < 28:
        for i in range(5):
            zones28[i] += a.get("hrTimeInZone_%d" % (i + 1)) or 0
ztot = sum(zones28) or 1

hrv_last, hrv_last_d = last_val("hrv")
hrv_status = None
for r in reversed(days[-3:]):
    if r[-1]:
        hrv_status = r[-1]
        break
acute_v, _ = last_val("acute", 1)
chronic_v, _ = last_val("chronic", 1)
rhr_v, rhr_d = last_val("rhr")
sl_v, sl_d = last_val("slSc", 2)
slh_v, _ = last_val("sl", 2)
bb_v, _ = last_val("bbMax", 2)

profile = load("profile.json", {})
fa = profile.get("fitnessAge") or {}
zones_cfg = (profile.get("hrZones") or [{}])[0] if isinstance(profile.get("hrZones"), list) else {}

kpi = {
    "weekKm": round(cur["rk"], 1), "weekRuns": cur["rn"],
    "weekKmAvg": round(avg([w["rk"] for w in prev_weeks[:4]]) or 0, 1),
    "pace28": pace_of(r28), "pace28p": pace_of(r28p),
    "km28": round(sum(r["km"] for r in r28), 1),
    "hrv": hrv_last, "hrvDate": hrv_last_d, "hrvStatus": hrv_status,
    "hrv7": num(mean_last("hrv", 7), 0),
    "hrvLo": last_val("hrvLo")[0], "hrvHi": last_val("hrvHi")[0],
    "acute": acute_v, "chronic": chronic_v,
    "acwr": round(acute_v / chronic_v, 2) if acute_v is not None and chronic_v else None,
    "rhr": rhr_v, "rhr30": num(mean_last("rhr", 30), 0),
    "sleepScore": sl_v, "sleepH": slh_v, "sleep7": num(mean_last("sl", 7), 1),
    "bb": bb_v,
    "fitAge": num(fa.get("fitnessAge"), 1), "age": fa.get("chronologicalAge"),
    "z": [round(100 * z / ztot) for z in zones28], "zHours": round(sum(zones28) / 3600, 1),
    "goal": {
        "pace90": pace_of(r90), "pace90y": pace_of(r90y),
        "eff90": eff_of(r90), "eff90y": eff_of(r90y),
        "b5_90": best(r90, "f5"), "b5_y": best(r90y, "f5"),
        "b1_90": best(r90, "f1"), "b10_90": best(r90, "f10"),
        "b5_365": best(r365, "f5"), "b10_365": best(r365, "f10"),
    },
    "hrZones": [zones_cfg.get("zone%dFloor" % i) for i in range(1, 6)] + [zones_cfg.get("maxHeartRateUsed")],
}

week_cmp = {
    "cur": {s: [round(cur[k + "k"], 1), round(cur[k + "h"], 1), cur[k + "n"]] for s, k in (("Corsa", "r"), ("Bici", "b"), ("Altro", "o"))},
    "avg": {s: [round(avg([w[k + "k"] for w in prev_weeks]) or 0, 1), round(avg([w[k + "h"] for w in prev_weeks]) or 0, 1),
                round(avg([w[k + "n"] for w in prev_weeks]) or 0, 1)] for s, k in (("Corsa", "r"), ("Bici", "b"), ("Altro", "o"))},
    "nWeeks": len(prev_weeks),
    "dayOfWeek": TODAY.weekday() + 1,
}

# ------------------------------------------------------------------ record

records = []
for key, label, dist in (("f1", "1 km", 1), ("f5", "5 km", 5), ("f10", "10 km", 10), ("f21", "Mezza maratona", 21.0975), ("f42", "Maratona", 42.195)):
    b_all = best(runs, key)
    b_yr = best(r365, key)
    if b_all[0]:
        records.append({"k": label, "t": b_all[0], "d": b_all[1], "p": round(b_all[0] / dist, 1),
                        "ty": b_yr[0], "dy": b_yr[1]})

big = []
if runs:
    lr = max(runs, key=lambda r: r["km"])
    big.append({"k": "Corsa più lunga", "v": "%.1f km" % lr["km"], "d": lr["d"], "n": lr["n"]})
    er = max(runs, key=lambda r: r["el"] or 0)
    big.append({"k": "Più dislivello", "v": "%d m D+" % (er["el"] or 0), "d": er["d"], "n": er["n"]})
    hr_ = max((r for r in runs if r["ld"]), key=lambda r: r["ld"], default=None)
    if hr_:
        big.append({"k": "Carico più alto", "v": "%d" % hr_["ld"], "d": hr_["d"], "n": hr_["n"]})
    bw = max(week_list, key=lambda w: w["rk"])
    big.append({"k": "Settimana più grande", "v": "%.1f km" % bw["rk"], "d": bw["w"], "n": "%d corse" % bw["rn"]})
    bm = max(month_list, key=lambda m: m["km"])
    big.append({"k": "Mese più grande", "v": "%.1f km" % bm["km"], "d": bm["m"][:7], "n": "%d corse" % bm["n"]})

years = defaultdict(lambda: [0, 0, 0])
for r in runs:
    y = years[r["d"][:4]]
    y[0] += r["km"]
    y[1] += 1
    y[2] += r["s"] / 3600
year_list = [{"y": y, "km": round(v[0]), "n": v[1], "h": round(v[2])} for y, v in sorted(years.items())]
if year_list:
    by = max(year_list, key=lambda y: y["km"])
    big.append({"k": "Anno più grande", "v": "%d km" % by["km"], "d": by["y"], "n": "%d corse" % by["n"]})

# calendario ultimi 365 giorni
cal = defaultdict(float)
for r in r365:
    cal[r["d"]] += r["km"]

# ------------------------------------------------------------------ output

payload = {
    "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
    "today": TODAY.isoformat(),
    "kpi": kpi,
    "weekCmp": week_cmp,
    "weeks": week_list,
    "months": month_list,
    "dayCols": DAY_COLS,
    "days": days,
    "runs": runs,
    "records": records,
    "big": big,
    "years": year_list,
    "cal": [[k, round(v, 1)] for k, v in sorted(cal.items())],
    "counts": {"acts": len(acts), "runs": len(runs), "first": runs[0]["d"] if runs else None},
}

blob = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
html = (ROOT / "template.html").read_text(encoding="utf-8").replace("/*__DATA__*/null", blob)
(ROOT / "dashboard.html").write_text(html, encoding="utf-8")
# versione per l'artifact privato (stessi numeri, senza scheletro HTML proprio)
art = html
for tag in ("<!doctype html>", '<html lang="it">', "<head>", "</head>", "<body>", "</body>", "</html>",
            '<meta charset="utf-8">', '<meta name="viewport" content="width=device-width, initial-scale=1">'):
    art = art.replace(tag, "")
(DATA / "artifact.html").write_text(art.strip() + "\n", encoding="utf-8")
print("dashboard.html creata (%d KB, %d corse, %d giorni)" % (len(html) // 1024, len(runs), len(days)))
