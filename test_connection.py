"""Prova la connessione: mostra le ultime 5 attivita'."""
from garmin_api import GarminError, get

try:
    acts = get("/activitylist-service/activities/search/activities?start=0&limit=5") or []
except GarminError as e:
    print("ERRORE:", e)
    raise SystemExit(1)

print("Connessione OK. Ultime %d attivita':" % len(acts))
for a in acts:
    km = (a.get("distance") or 0) / 1000
    print("  %s  %-20s %7.2f km" % (
        (a.get("startTimeLocal") or "")[:16],
        (a.get("activityType") or {}).get("typeKey", "?"),
        km,
    ))
