"""Treni Trenord verso Milano e metropolitana ATM, dagli orari pubblici in formato GTFS. Solo libreria standard.
Se qualcosa non va restano pubblicati i dati precedenti, validi per GIORNI giorni; i carburanti non si fermano mai."""
import csv, gzip, heapq, io, json, math, re, statistics, subprocess, tempfile, zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

TRENORD = ["https://www.dati.lombardia.it/download/3z4k-mxz9/application%2Fzip"]          # Regione Lombardia, CC BY 4.0
MILANO = ["https://dati.comune.milano.it/gtfs.zip"]                                       # Comune di Milano (AMAT), CC BY 4.0
GIORNI = 21       # giorni di orario pubblicati
ATTESA = 3        # minuti medi di attesa in metropolitana
CAMBIO = 4        # minuti a piedi per cambiare linea
# Trenord, 2a classe ordinaria, avviso 179/2026, in vigore dal 1/9/2026: (fino a km, euro)
TARIFFE_DEL = "2026-09-01"
TARIFFE = [(5, 1.6), (10, 2), (15, 2.5), (20, 2.9), (25, 3.3), (30, 3.8), (35, 4.1), (40, 4.6), (50, 5.4), (60, 6.3), (70, 6.9), (80, 7.7),
           (90, 8.4), (100, 9), (120, 10.5), (140, 12), (160, 13), (180, 14.5)]
METRO, METRO4 = 2.2, 2.6    # biglietti Mi1-Mi3 e Mi1-Mi4 (Rho Fiera)


def scarica(urls):
    for u in urls:
        f = tempfile.NamedTemporaryFile(suffix=".zip", delete=False).name
        p = subprocess.run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "15", "--max-time", "400", "-o", f, u], capture_output=True, text=True)
        if p.returncode == 0 and zipfile.is_zipfile(f):
            return f
        print(f"Orari non scaricati da {u}: {p.stderr.strip()[:200]}")
    raise RuntimeError("orari non scaricabili")


def tabella(z, nome):
    n = next((x for x in z.namelist() if x.rsplit("/", 1)[-1] == nome), None)
    if not n:
        return
    with z.open(n) as f:
        for r in csv.DictReader(io.TextIOWrapper(f, "utf-8-sig", errors="replace")):
            yield {(k or "").strip(): (v or "").strip() for k, v in r.items() if not isinstance(v, list)}


def coord(t, lon=False):
    """Alcune versioni pubblicano le coordinate con la virgola, o senza separatore."""
    t = t.replace(",", ".")
    v = float(t)
    if abs(v) > 90:
        d = re.sub(r"\D", "", t)
        n = 1 if lon and d[0] != "1" else 2
        v = float(d[:n] + "." + d[n:])
    return round(v, 5)


def minuti(t):
    if not t:
        return None
    h, m, *s = t.split(":")
    return int(h) * 60 + int(m) + (int(s[0]) >= 30 if s else 0)


def dist(a, b):
    r = math.pi / 180
    x = math.sin((b[0] - a[0]) * r / 2) ** 2 + math.cos(a[0] * r) * math.cos(b[0] * r) * math.sin((b[1] - a[1]) * r / 2) ** 2
    return 12742 * math.asin(math.sqrt(x))


def a_piedi(km):
    return math.ceil(km * 1.3 * 1000 / 75)


def corse(z, tipi):
    """{corsa: [(ordine, fermata, arrivo, partenza)]} delle sole linee richieste, e {corsa: (linea, servizio)}"""
    linee = {r["route_id"]: r.get("route_short_name") or r["route_id"] for r in tabella(z, "routes.txt") if r["route_type"] in tipi}
    info = {r["trip_id"]: (linee[r["route_id"]], r["service_id"]) for r in tabella(z, "trips.txt") if r["route_id"] in linee}
    v = defaultdict(list)
    for r in tabella(z, "stop_times.txt"):
        if r["trip_id"] in info:
            a, p = minuti(r["arrival_time"]), minuti(r["departure_time"])
            v[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], a if a is not None else p, p if p is not None else a))
    for c, x in v.items():                    # gli orari dopo mezzanotte devono continuare a crescere
        x.sort()
        ora, y = 0, []
        for n, s, a, p in x:
            if a is None:
                y.append((n, s, a, p))
                continue
            while a < ora - 600:
                a += 1440
            while p < a - 600:
                p += 1440
            ora = p
            y.append((n, s, a, p))
        v[c] = y
    return v, info


def servizi(z, da):
    """{servizio: maschera dei giorni attivi a partire da `da`}"""
    m = defaultdict(int)
    gg = [da + timedelta(i) for i in range(GIORNI)]
    nomi = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    for r in tabella(z, "calendar.txt") or ():
        for i, g in enumerate(gg):
            if r["start_date"] <= g.strftime("%Y%m%d") <= r["end_date"] and r[nomi[g.weekday()]] == "1":
                m[r["service_id"]] |= 1 << i
    dove = {g.strftime("%Y%m%d"): i for i, g in enumerate(gg)}
    for r in tabella(z, "calendar_dates.txt") or ():
        i = dove.get(r["date"])
        if i is not None:
            m[r["service_id"]] = m[r["service_id"]] | 1 << i if r["exception_type"] == "1" else m[r["service_id"]] & ~(1 << i)
    return m


def fermate(z):
    v = {}
    for r in tabella(z, "stops.txt"):
        try:
            v[r["stop_id"]] = (r["stop_name"], coord(r["stop_lat"]), coord(r["stop_lon"], True))
        except (ValueError, IndexError):
            continue
    return v


def metro(z):
    """Stazioni della metropolitana [(nome, linee, lat, lon)] e archi {(stazione, linea): {(stazione, linea): minuti}}"""
    v, info = corse(z, {"1"})
    ff = fermate(z)
    pulisci = lambda n: re.sub(r"\s+", " ", re.sub(r"\(.*?\)|\bM[1-5]\b|\bMM\b", " ", n)).strip(" -,")
    tempi, punti, linee = defaultdict(list), defaultdict(set), defaultdict(set)
    for c, s in v.items():
        m = re.search(r"([1-5])", info[c][0])
        l = "M" + m[1] if m else info[c][0]
        s = [x for x in s if x[1] in ff]
        for x in s:
            n = pulisci(ff[x[1]][0]).upper()
            punti[n].add(ff[x[1]][1:])
            linee[n].add(l)
        for x, y in zip(s, s[1:]):
            if x[3] is not None and y[2] is not None and 0 <= y[2] - x[3] < 20:
                a, b = (pulisci(ff[q[1]][0]).upper() for q in (x, y))
                if a != b:
                    tempi[(a, l), (b, l)].append(y[2] - x[3])
    archi = defaultdict(dict)
    for (a, b), t in tempi.items():
        archi[a][b] = max(1, statistics.mean(t))
    staz = {n: (" ".join(sorted(linee[n])), round(statistics.mean(p[0] for p in ps), 5), round(statistics.mean(p[1] for p in ps), 5)) for n, ps in punti.items()}
    for n in staz:
        for l in linee[n]:
            for m_ in staz:
                for k in linee[m_]:
                    if l != k and (n == m_ or dist(staz[n][1:], staz[m_][1:]) < .2):
                        archi[n, l][m_, k] = CAMBIO + ATTESA
    return staz, archi, linee


def percorsi(porta, staz, archi, linee):
    """Minuti e linee dalla stazione dei treni `porta` a ogni stazione della metropolitana."""
    coda, fatto, esito = [], set(), {}
    for n, (_, la, lo) in staz.items():
        km = dist(porta, (la, lo))
        if km < 1.2:
            esito[n] = (a_piedi(km), "")
        if km < .5:
            for l in linee[n]:
                heapq.heappush(coda, (a_piedi(km) + 2 + ATTESA, n, l, l))
    while coda:
        t, n, l, via = heapq.heappop(coda)
        if (n, l) in fatto:
            continue
        fatto.add((n, l))
        if n not in esito or t + 1 < esito[n][0]:
            esito[n] = (math.ceil(t + 1), via)
        for (m, k), w in archi[n, l].items():
            if (m, k) not in fatto:
                heapq.heappush(coda, (t + w, m, k, via if k == l else via + "+" + k))
    return esito


def titolo(n):
    return re.sub(r"(^|[\s'.\-/])([a-zàèéìòù])", lambda m: m[1] + m[2].upper(), n.lower())


def prepara(f_treni, f_metro, oggi, comuni):
    z = zipfile.ZipFile(f_treni)
    v, info = corse(z, {"2", "3", "100", "106", "109"})     # 3: bus sostitutivi
    ff, att = fermate(z), servizi(z, oggi)
    staz, archi, linee = {}, defaultdict(dict), {}
    if f_metro:
        try:
            staz, archi, linee = metro(zipfile.ZipFile(f_metro))
        except Exception as x:
            print(f"::warning::Metropolitana non letta: {type(x).__name__}: {x}")
    usate = {q[1] for s in v.values() for q in s if q[1] in ff}
    vicina = lambda s: any(dist(ff[s][1:], q[1:]) < .5 for q in staz.values())
    porte = sorted((s for s in usate if ff[s][0].lower().startswith("milano ") or vicina(s)), key=lambda s: ff[s][0])
    np = {s: i for i, s in enumerate(porte)}
    # mete: stazioni della metro, piu' quelle dei treni in citta' che non ne hanno una vicina
    mete = [[titolo(n), *staz[n]] for n in sorted(staz)]
    chiavi = sorted(staz)
    extra = [s for s in porte if not vicina(s)]
    mete += [[ff[s][0], "treno", *ff[s][1:]] for s in extra]
    pm = []
    for s in porte:
        e = percorsi(ff[s][1:], staz, archi, linee)
        riga = [list(e[n]) if n in e else None for n in chiavi]
        for x in extra:
            km = dist(ff[s][1:], ff[x][1:])
            riga.append([0, ""] if x == s else [a_piedi(km), ""] if km < 1.2 else None)
        pm.append(riga)
    prov = lambda p: min(comuni, key=lambda c: dist(p, (c[2], c[3])))[1] if comuni else ""
    dati = defaultdict(lambda: {"a": {}, "r": {}, "km": {}})
    for c, s in v.items():
        linea, serv = info[c]
        linea = "BUS" if "bus" in linea.lower() else linea.replace(" ", "")
        g = att.get(serv, 0)
        if not g:
            continue
        s = [x for x in s if x[1] in ff and x[2] is not None]
        km = [0]
        for x, y in zip(s, s[1:]):
            km.append(km[-1] + dist(ff[x[1]][1:], ff[y[1]][1:]) * 1.02)
        for i, x in enumerate(s):
            if ff[x[1]][0].lower().startswith("milano "):
                continue
            d = dati[x[1]]
            dopo = [(j, y) for j, y in enumerate(s) if j > i and y[1] in np]
            prima = [(j, y) for j, y in enumerate(s) if j < i and y[1] in np]
            for j, y in dopo + prima:
                k = np[y[1]]
                d["km"][k] = min(d["km"].get(k, 9e9), round(abs(km[j] - km[i]), 1))
            if dopo:
                k = (x[3], linea, tuple((np[y[1]], y[2]) for _, y in dopo))
                d["a"][k] = d["a"].get(k, 0) | g
            if prima:
                k = (x[2], linea, tuple((np[y[1]], y[3]) for _, y in prima))
                d["r"][k] = d["r"].get(k, 0) | g
    file, elenco = {}, []
    for s, d in sorted(dati.items(), key=lambda x: ff[x[0]][0]):
        if d["a"] and d["r"]:
            file[s] = {v_: [[*k, g] for k, g in sorted(d[v_].items())] for v_ in "ar"} | {"km": d["km"]}
            elenco.append([s, *ff[s], int(prov(ff[s][1:]) in ("MI", "MB"))])
    return {"da": oggi.isoformat(), "giorni": GIORNI, "tariffe": TARIFFE, "tariffe_del": TARIFFE_DEL, "metro": METRO, "metro4": METRO4, "staz": elenco,
            "mete": mete, "porte": [ff[s][0] for s in porte], "pm": pm}, file


def main(out, dal_sito, comuni=(), scarica=scarica, oggi=None, minimo=100):
    errore, tutto = "", None
    try:
        t = scarica(TRENORD)
        try:
            m = scarica(MILANO)
        except Exception as x:
            print(f"::warning::Metropolitana non aggiornata: {x}")
            m = None
        i, f = prepara(t, m, oggi or date.today(), comuni)
        if len(f) < minimo:
            raise ValueError(f"solo {len(f)} stazioni")
        tutto = {"i": i, "f": f}
        if not m:
            errore = "metropolitana non aggiornata"
    except Exception as x:
        errore = f"{type(x).__name__}: {x}"[:160]
        print(f"::warning::Treni non aggiornati: {errore}")
    if errore:                               # meglio i dati di prima, se ci sono
        try:
            b = dal_sito("tm_tutto.json.gz")
            tutto = json.loads(gzip.decompress(b)) if b else tutto
        except Exception as x:
            print(f"Treni gia' pubblicati non riletti: {x}")
    testo = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    if tutto:
        for s, x in tutto["f"].items():
            (out / f"tr_{s}.json").write_text(testo(x), "utf-8")
        (out / "tm_tutto.json.gz").write_bytes(gzip.compress(testo(tutto).encode(), 9))
    i = tutto["i"] if tutto else {"staz": [], "mete": []}
    (out / "tm_indice.json").write_text(testo({**i, "errore": errore}), "utf-8")
    print(f"Treni: {len(i['staz'])} stazioni verso Milano, {len(i['mete'])} mete, {len(i.get('porte', []))} stazioni di arrivo")
