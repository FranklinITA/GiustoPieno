"""Autovelox fissi in Italia, da OpenStreetMap (licenza ODbL). Una sola richiesta a settimana; negli altri giorni si riusa l'elenco gia' pubblicato.
Il registro del Ministero (velox.mit.gov.it) non ha le coordinate e non risponde ai server di GitHub: il sito lo linka e basta."""
import json, re
from datetime import date, timedelta
import bagni

OGNI = 7
DOMANDA = """[out:json][timeout:240];
area["ISO3166-1"="IT"][admin_level=2]->.i;
rel[type=enforcement][enforcement~"^(maxspeed|average_speed|traffic_signals)$"](area.i)->.r;
(node[highway=speed_camera](area.i);
 node(r.r:"device"););
out body;
.r out body;"""


def limite(v):
    m = re.fullmatch(r"(\d{2,3})(?: ?km/h)?", (v or "").strip())
    return int(m[1]) if m and 20 <= int(m[1]) <= 150 else 0


def righe(j):
    """[lat, lon, limite (0 = non noto), tipo]; tipo 0 autovelox, 1 tutor, 2 semaforo"""
    rel = {}
    for x in j["elements"]:
        if x["type"] == "relation":
            for m in x.get("members", []):
                if m["type"] == "node" and m.get("role") == "device":
                    rel.setdefault(m["ref"], []).append(x.get("tags", {}))
    v = set()
    for x in j["elements"]:
        t = x.get("tags", {})
        if x["type"] != "node" or "lat" not in x or t.get("disused") == "yes" or any(k.startswith(("disused:", "abandoned:", "removed:")) for k in t):
            continue
        rr = rel.get(x["id"], [])
        tipi = {r.get("enforcement") for r in rr} | set(re.split(r"\s*;\s*", t.get("enforcement", "")))
        tipo = 1 if "average_speed" in tipi else 2 if "traffic_signals" in tipi and "maxspeed" not in tipi and not limite(t.get("maxspeed")) else 0
        lim = limite(t.get("maxspeed")) or next((l for l in (limite(r.get("maxspeed")) for r in rr) if l), 0)
        v.add((round(x["lat"], 5), round(x["lon"], 5), lim, tipo))
    return [list(r) for r in sorted(v)]


def main(out, dal_sito, scarica=None, oggi=None, minimo=1000):
    oggi, prima, errore = oggi or date.today(), None, ""
    try:
        b = dal_sito("autovelox.json")
        prima = json.loads(b) if b else None
    except Exception as x:
        print(f"Autovelox gia' pubblicati non riletti: {x}")
    tutto = prima
    if not prima or not prima.get("v") or date.fromisoformat(prima["data"]) + timedelta(OGNI) <= oggi:
        try:
            v = righe((scarica or (lambda: bagni.scarica(DOMANDA, "Autovelox")))())
            if len(v) < minimo:
                raise ValueError(f"solo {len(v)} autovelox")
            tutto = {"data": oggi.isoformat(), "v": v}
        except Exception as x:
            errore = f"{type(x).__name__}: {x}"[:160]
            print(f"::warning::Autovelox non aggiornati: {errore}")
    tutto = {**(tutto or {"data": "", "v": []}), "errore": errore}
    (out / "autovelox.json").write_text(json.dumps(tutto, separators=(",", ":")), "utf-8")
    print(f"Autovelox: {len(tutto['v'])}, elenco del {tutto['data']}")
