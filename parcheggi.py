"""Parcheggi pubblici in Italia, da OpenStreetMap (licenza ODbL): solo quelli di cui si sa se si paga o no.
Una richiesta a settimana. parcheggi_tutti.json serve solo a riusare l'elenco negli altri giorni; il sito legge parcheggi.json (indice) e i riquadri pk_*.json."""
import json, math, re
from collections import defaultdict
from datetime import date, timedelta
import bagni

OGNI, CELLA = 7, .5
LATI = ("both", "left", "right")
DOMANDA = """[out:json][timeout:280][maxsize:1000000000];
area["ISO3166-1"="IT"][admin_level=2]->.i;
(nwr[amenity=parking][fee](area.i);
 nwr[amenity=parking]["fee:conditional"](area.i);
""" + "".join(f' way[highway]["parking:{l}:fee"](area.i);\n way[highway]["parking:condition:{l}"](area.i);\n' for l in LATI) + """);
out center tags;"""
APERTI = ("", "yes", "public", "permissive", "destination", "designated")
ORARIO = re.compile(r"^(Mo|Tu|We|Th|Fr|Sa|Su|PH|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec|\d{1,2}:\d\d)")
UNITA = [(r"(h|hr|hour|ora|1 ?h|60 ?min)", " €/ora"), (r"(day|d|giorno|24 ?h|24 ?hours?)", " € al giorno"), (r"(month|mese)", " € al mese"), (r"(motorcar|car|auto|vehicle)|", " €")]


def prezzo(t):
    """'1.50 EUR/hour' -> ('1,50 €/ora', orari); ('', '') se non si capisce con certezza"""
    fuori, ore = [], ""
    for x in re.split(r"\s*;\s*", (t or "").strip()):
        m = re.fullmatch(r"(?:€|EUR)?\s*(\d{1,3})(?:[.,](\d{1,2}))?\s*(?:EURO?S?|€)?\s*(?:/\s*([A-Za-z0-9 ]+?))?\s*(?:@\s*\((.+)\))?", x, re.I)
        if not m or not re.search(r"€|EUR", x, re.I):
            return "", ""
        u = next((s for r, s in UNITA if re.fullmatch(r, (m[3] or "").strip(), re.I)), None)
        if u is None or not int(m[1]) and not int(m[2] or 0):
            return "", ""
        fuori.append(f"{m[1]},{(m[2] or '').ljust(2, '0')}{u}")
        ore = ore or m[4] or ""
    return ", ".join(fuori), ore if ORARIO.match(ore) else ""


def paga(fee, cond):
    """(1 si paga, 0 gratis, None non si sa; orari in cui si paga)"""
    m = re.fullmatch(r"\s*(yes|no)\s*@\s*\((.+)\)\s*", cond or "")
    si = m[2] if m and m[1] == "yes" and ORARIO.match(m[2]) else ""
    if fee in ("yes", "ticket"):
        return 1, si
    if ORARIO.match(fee or ""):
        return 1, fee
    if si:
        return 1, si
    return (0, "") if fee == "no" else (None, "")


def durata(v):
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*(min|minutes?|h|hr|hours?)", (v or "").strip())
    if not m:
        return ""
    n = float(m[1]) * (1 if m[2].startswith("min") else 60)
    return f"{int(n)} minuti" if n < 60 else "un’ora" if n == 60 else f"{n / 60:g} ore".replace(".", ",") if n <= 48 * 60 else ""


def riga(x):
    """[lat, lon, si paga, forma (0 area, 1 lungo la strada, 2 coperto), nome, orari, prezzo, posti, durata massima], senza i vuoti in fondo; None se non va mostrato"""
    t, c = x.get("tags", {}), x.get("center", x)
    if "lat" not in c or t.get("disused") == "yes":
        return None
    nome, posti = t.get("name", ""), 0
    if t.get("amenity") == "parking":
        if t.get("access", "") not in APERTI or t.get("motorcar") in ("no", "private") or t.get("parking_space") == "disabled":
            return None
        si, ore = paga(t.get("fee", ""), t.get("fee:conditional"))
        pr, ore2 = prezzo(t.get("charge"))
        forma = 1 if t.get("parking") in ("street_side", "lane", "on_kerb", "half_on_kerb", "layby") else 2 if t.get("parking") in ("underground", "multi-storey", "garage", "garages", "sheds") else 0
        posti, mx = int(t["capacity"]) if re.fullmatch(r"[1-9]\d{0,3}", t.get("capacity", "")) else 0, durata(t.get("maxstay"))
    else:
        v = []
        for l in LATI:
            if t.get(f"parking:{l}:access", "") not in APERTI or t.get(f"parking:{l}") in ("no", "separate"):
                continue                                          # "separate": il parcheggio e' gia' disegnato a parte
            co = t.get(f"parking:condition:{l}", "")
            s, o = paga(t.get(f"parking:{l}:fee", "") or {"ticket": "yes", "fee": "yes", "free": "no", "disc": "no"}.get(co, ""), t.get(f"parking:{l}:fee:conditional"))
            if s is not None:
                v.append((s, o, t.get(f"parking:{l}:charge"), durata(t.get(f"parking:{l}:maxstay") or t.get(f"parking:condition:{l}:maxstay"))))
        if not v:
            return None
        si, ore, ch, mx = max(v, key=lambda q: (q[0], q[1], q[2] or "", q[3]))
        pr, ore2 = prezzo(ch)
        forma = 1
    if si is None:
        return None
    r = [round(c["lat"], 5), round(c["lon"], 5), si, forma, nome[:60], (ore or ore2)[:90] if si else "", pr if si else "", posti, mx]
    while r[-1] in ("", 0) and len(r) > 4:
        r.pop()
    return r


def main(out, dal_sito, scarica=None, oggi=None, minimo=40000):
    oggi, prima, errore = oggi or date.today(), None, ""
    try:
        b = dal_sito("parcheggi_tutti.json")
        prima = json.loads(b) if b else None
    except Exception as x:
        print(f"Parcheggi gia' pubblicati non riletti: {x}")
    tutto = prima
    if not prima or not prima.get("p") or date.fromisoformat(prima["data"]) + timedelta(OGNI) <= oggi:
        try:
            v = sorted(r for r in map(riga, (scarica or (lambda: bagni.scarica(DOMANDA, "Parcheggi")))()["elements"]) if r)
            if len(v) < minimo:
                raise ValueError(f"solo {len(v)} parcheggi")
            tutto = {"data": oggi.isoformat(), "p": v}
        except Exception as x:
            errore = f"{type(x).__name__}: {x}"[:160]
            print(f"::warning::Parcheggi non aggiornati: {errore}")
    tutto = tutto or {"data": "", "p": []}
    scrivi = lambda n, x: (out / n).write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), "utf-8")
    celle = defaultdict(list)
    for r in tutto["p"]:
        celle[f"{math.floor(r[0] / CELLA)}_{math.floor(r[1] / CELLA)}"].append(r)
    for k, v in celle.items():
        scrivi(f"pk_{k}.json", v)
    scrivi("parcheggi_tutti.json", tutto)
    blu = sum(r[2] for r in tutto["p"])
    scrivi("parcheggi.json", {"data": tutto["data"], "celle": sorted(celle), "blu": blu, "bianche": len(tutto["p"]) - blu, "errore": errore})
    print(f"Parcheggi: {len(tutto['p'])}, {blu} a pagamento, elenco del {tutto['data']}")
