"""Bagni pubblici in Italia, da OpenStreetMap (licenza ODbL). Una sola richiesta a settimana; negli altri giorni si riusa l'elenco gia' pubblicato."""
import json, re, subprocess
from datetime import date, timedelta

SERVER = ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]      # il secondo solo se il primo non risponde
CHI_SIAMO = "GiustoPieno/1.0 (+https://github.com/FranklinITA/GiustoPieno)"
OGNI = 7
DOMANDA = """[out:json][timeout:240];
area["ISO3166-1"="IT"][admin_level=2]->.i;
(nwr[amenity=toilets](area.i);
 nwr[amenity=fuel][toilets=yes](area.i);
 nwr[highway=services][toilets=yes](area.i);
 nwr[highway=rest_area][toilets=yes](area.i););
out center tags;"""


def scarica(domanda=DOMANDA, cosa="Bagni"):
    for u in SERVER:
        p = subprocess.run(["curl", "-fsS", "--max-time", "300", "-A", CHI_SIAMO, "--data-urlencode", "data=" + domanda, u], capture_output=True)
        try:
            if p.returncode == 0:
                j = json.loads(p.stdout)
                if j.get("elements") and "error" not in str(j.get("remark", "")).lower():
                    return j
        except ValueError:
            pass
        print(f"{cosa} non scaricati da {u}: {p.stderr.decode(errors='replace').strip()[:150]}")
    raise RuntimeError("elenco non scaricabile")


def riga(x):
    """[lat, lon, nome, tipo, pagamento, prezzo, carrozzina, fasciatoio, orari, solo clienti] oppure None"""
    t, c = x.get("tags", {}), x.get("center", x)
    if "lat" not in c:
        return None
    tipo = 0 if t.get("amenity") == "toilets" else 1 if t.get("amenity") == "fuel" else 2
    p = "" if tipo == 0 else "toilets:"                       # nei distributori contano solo i dati del bagno, non quelli della pompa
    acc = t.get(p + "access", "")
    if acc in ("private", "no") or any(k.startswith(("disused:", "abandoned:")) for k in t) or t.get("disused") == "yes":
        return None
    si = lambda v: 1 if v in ("yes", "designated") else 0 if v == "no" else 2 if v == "limited" else -1
    v = [round(c["lat"], 5), round(c["lon"], 5), (t.get("name") or (t.get("brand") if tipo else "") or "")[:60], tipo, si(t.get(p + "fee", "")), t.get(p + "charge", "")[:20],
         si(t.get("toilets:wheelchair") or (t.get("wheelchair", "") if tipo == 0 else "")), si(t.get("changing_table", "")), t.get(p + "opening_hours", "")[:90],
         int(acc in ("customers", "permissive;customers"))]
    return v


def main(out, dal_sito, scarica=scarica, oggi=None, minimo=1000):
    oggi, prima, errore = oggi or date.today(), None, ""
    try:
        b = dal_sito("bagni.json")
        prima = json.loads(b) if b else None
    except Exception as x:
        print(f"Bagni gia' pubblicati non riletti: {x}")
    tutto = prima
    if not prima or not prima.get("b") or date.fromisoformat(prima["data"]) + timedelta(OGNI) <= oggi:
        try:
            v = sorted(r for r in map(riga, scarica()["elements"]) if r)
            if len(v) < minimo:
                raise ValueError(f"solo {len(v)} bagni")
            tutto = {"data": oggi.isoformat(), "b": v}
        except Exception as x:
            errore = f"{type(x).__name__}: {x}"[:160]
            print(f"::warning::Bagni non aggiornati: {errore}")
    tutto = {**(tutto or {"data": "", "b": []}), "errore": errore}
    (out / "bagni.json").write_text(json.dumps(tutto, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Bagni: {len(tutto['b'])}, elenco del {tutto['data']}")
