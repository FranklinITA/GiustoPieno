"""Comuni italiani senza distributori: nell'elenco del Ministero non ci sono, ma servono come partenza e arrivo. Da OpenStreetMap (ODbL), una volta al mese.
La sigla della provincia si ricava dalle prime tre cifre del codice ISTAT, confrontando i comuni gia' noti."""
import json, re, unicodedata
from collections import Counter, defaultdict
from datetime import date, timedelta
import bagni

OGNI = 30
DOMANDA = """[out:json][timeout:280];
area["ISO3166-1"="IT"][admin_level=2]->.i;
rel[boundary=administrative][admin_level=8]["ref:ISTAT"](area.i)->.c;
.c out body;
node(r.c:"admin_centre");
out skel;"""
norma = lambda s: re.sub(r"[^A-Z0-9]+", " ", "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).upper()).strip()


def altri(j, noti):
    """[[nome, sigla, lat, lon]] dei comuni che non sono gia' in noti"""
    nodi = {x["id"]: (x["lat"], x["lon"]) for x in j["elements"] if x["type"] == "node"}
    osm = []
    for x in j["elements"]:
        t = x.get("tags", {})
        if x["type"] != "relation" or not re.fullmatch(r"\d{6}", t.get("ref:ISTAT", "")):
            continue
        c = next((nodi[m["ref"]] for m in x.get("members", []) if m.get("role") == "admin_centre" and m["ref"] in nodi), None)
        if c:
            osm.append((t.get("name:it") or t.get("name", ""), t["ref:ISTAT"][:3], *c))
    sigle, voti = defaultdict(set), defaultdict(Counter)
    for n, p, *_ in noti:
        sigle[norma(n)].add(p)
    for n, k, *_ in osm:
        if len(sigle.get(norma(n), ())) == 1:
            voti[k][next(iter(sigle[norma(n)]))] += 1
    prov = {k: v.most_common(1)[0][0] for k, v in voti.items()}
    gia = {(norma(n), p) for n, p, *_ in noti}
    return sorted([n, prov[k], round(a, 4), round(o, 4)] for n, k, a, o in osm if n and k in prov and (norma(n), prov[k]) not in gia), len(osm)


def main(out, dal_sito, noti, scarica=None, oggi=None, minimo=7000):
    oggi, prima, errore = oggi or date.today(), None, ""
    try:
        b = dal_sito("comuni.json")
        prima = json.loads(b) if b else None
    except Exception as x:
        print(f"Comuni gia' pubblicati non riletti: {x}")
    tutto = prima
    if not prima or not prima.get("c") or date.fromisoformat(prima["data"]) + timedelta(OGNI) <= oggi:
        try:
            v, n = altri((scarica or (lambda: bagni.scarica(DOMANDA, "Comuni")))(), noti)
            if n < minimo:
                raise ValueError(f"solo {n} comuni")
            tutto = {"data": oggi.isoformat(), "c": v}
        except Exception as x:
            errore = f"{type(x).__name__}: {x}"[:160]
            print(f"::warning::Comuni non aggiornati: {errore}")
    tutto = {**(tutto or {"data": "", "c": []}), "errore": errore}
    (out / "comuni.json").write_text(json.dumps(tutto, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Comuni senza distributori: {len(tutto['c'])}")
