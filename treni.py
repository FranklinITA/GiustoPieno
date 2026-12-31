"""Treni di tutta Italia (Trenitalia e Trenord) e metropolitana di Milano, dagli orari pubblici in formato GTFS. Solo libreria standard.
Se qualcosa non va restano pubblicati i dati precedenti, validi per GIORNI giorni; i carburanti non si fermano mai."""
import csv, gzip, heapq, io, json, math, re, statistics, subprocess, tempfile, unicodedata, zipfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

# Orari Trenitalia del Punto di accesso nazionale (Ministero dei Trasporti), convertiti in GTFS da Clement Desouche, CC BY 4.0
TRENITALIA = ["https://github.com/deryclem/trenitalia-gtfs/raw/main/gtfs-trenitalia.zip"]
TRENORD = ["https://www.dati.lombardia.it/download/3z4k-mxz9/application%2Fzip"]          # Regione Lombardia, CC BY 4.0
MILANO = ["https://dati.comune.milano.it/gtfs.zip"]                                       # Comune di Milano (AMAT), CC BY 4.0
GIORNI = 21       # giorni di orario pubblicati
ATTESA = 3        # minuti medi di attesa in metropolitana
CAMBIO = 4        # minuti a piedi per cambiare linea
# Trenord, 2a classe ordinaria, avviso 179/2026, in vigore dal 1/9/2026: (fino a km, euro)
TARIFFE_DEL = "2026-09-01"
TARIFFE = [(5, 1.6), (10, 2), (15, 2.5), (20, 2.9), (25, 3.3), (30, 3.8), (35, 4.1), (40, 4.6), (50, 5.4), (60, 6.3), (70, 6.9), (80, 7.7),
           (90, 8.4), (100, 9), (120, 10.5), (140, 12), (160, 13), (180, 14.5)]
# Altre regioni, 2a classe ordinaria: Trenitalia 39/13 Piemonte (dal 15/9/2026) e 39/14 Puglia (dall'11/2/2026). Si usa la media: e' una stima.
PIEMONTE = [(5, 1.8), (10, 2.3), (15, 2.6), (20, 3.3), (25, 3.8), (30, 4.4), (35, 4.7), (40, 5.1), (45, 5.4), (50, 5.7), (60, 6.5), (70, 7.1), (80, 7.8), (90, 8.6),
            (100, 9.6), (125, 10.7), (150, 11.4), (175, 13.1), (200, 14.9), (225, 16.5), (250, 18.1), (275, 19.6), (300, 21.2), (325, 22.7), (350, 24.2), (375, 25.8),
            (400, 27.3), (425, 28.9), (450, 30.4), (475, 31.9), (500, 33.5), (525, 35), (550, 36.6), (575, 38), (600, 39.6), (625, 41.2), (650, 42.7), (675, 44.2), (700, 45.8)]
PUGLIA = {5: 1.3, 10: 1.3, 15: 1.3, 20: 1.8, 25: 2.2, 30: 2.6, 35: 3.1, 40: 3.5, 45: 4, 50: 4.4, 60: 5.3, 70: 6.2, 80: 7, 90: 7.9, 100: 8.8, 125: 11.4, 150: 13.2, 175: 15.8,
          200: 17.6, 225: 20.2, 250: 22, 275: 24.6, 300: 26, 325: 29, 350: 31, 375: 33, 400: 35, 425: 38, 450: 40, 475: 42, 500: 44, 525: 47, 550: 48, 575: 51, 600: 53, 625: 55, 650: 57, 675: 60, 700: 62}
MEDIA = [(k, round((p + PUGLIA[k]) / 2, 1)) for k, p in PIEMONTE]
LIBERI = {"FR", "FA", "FB", "IC", "ICN", "EC", "EN", "EXP"}      # treni con prezzo variabile, non stimabile
CITTA = ("Milano", "Roma", "Torino", "Napoli", "Firenze")        # citta' con piu' stazioni usate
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
    linee = {r["route_id"]: r.get("route_short_name") or r["route_id"] for r in tabella(z, "routes.txt") if not tipi or r["route_type"] in tipi}
    info = {r["trip_id"]: (linee[r["route_id"]], r["service_id"], r.get("trip_short_name", "")) for r in tabella(z, "trips.txt") if r["route_id"] in linee}
    v = defaultdict(list)
    for r in tabella(z, "stop_times.txt"):
        if r["trip_id"] in info:
            a, p = minuti(r["arrival_time"]), minuti(r["departure_time"])
            f = (r.get("pickup_type") == "1") + 2 * (r.get("drop_off_type") == "1")          # 1: non si sale, 2: non si scende
            v[r["trip_id"]].append((int(r["stop_sequence"]), r["stop_id"], a if a is not None else p, p if p is not None else a, f))
    for c, x in v.items():                    # gli orari dopo mezzanotte devono continuare a crescere
        x.sort()
        ora, y = 0, []
        for n, s, a, p, f in x:
            if a is None:
                y.append((n, s, a, p, f))
                continue
            while a < ora - 600:
                a += 1440
            while p < a - 600:
                p += 1440
            ora = p
            y.append((n, s, a, p, f))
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
            v[r["stop_id"]] = (r["stop_name"], coord(r["stop_lat"]), coord(r["stop_lon"], True), r.get("parent_station", ""), r.get("stop_code", ""))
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
            punti[n].add(ff[x[1]][1:3])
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


def chiave(n):
    return re.sub(r"[^A-Z0-9]+", " ", unicodedata.normalize("NFD", n).encode("ascii", "ignore").decode().upper()).strip()


class Rete:
    """Stazioni e corse di piu' gestori, unite in un'unica rete."""

    def __init__(self):
        self.staz, self.nomi, self.codici, self.zone = [], defaultdict(list), {}, defaultdict(list)
        self.corse, self.passaggi = {}, defaultdict(int)

    def vicine(self, p, km):
        a, b = int(p[0] * 20), int(p[1] * 20)
        return sorted((d, i) for x in (a - 1, a, a + 1) for y in (b - 1, b, b + 1) for i in self.zone[x, y] if (d := dist(p, self.staz[i][1:])) < km)

    def stazione(self, nome, p, codice, nuova=True):
        c = codice[-5:] if re.search(r"\d{5}$", codice) else ""
        for i in ([self.codici[c]] if c in self.codici else []) + self.nomi[chiave(nome)]:
            if dist(p, self.staz[i][1:]) < 2:
                return i
        v = self.vicine(p, .08 if nuova else .5)
        if v or not nuova:
            return v[0][1] if v else None
        i = len(self.staz)
        self.staz.append((titolo(nome) if nome.isupper() else nome, *p))
        self.nomi[chiave(nome)].append(i)
        self.zone[int(p[0] * 20), int(p[1] * 20)].append(i)
        if c:
            self.codici[c] = i
        return i

    def aggiungi(self, f, da, trenord):
        z = zipfile.ZipFile(f)
        v, info = corse(z, None)
        ff, att = fermate(z), servizi(z, da)
        bus = lambda c: "bus" in info[c][0].lower()
        dove, prima = {}, len(self.corse)
        for c in sorted(v, key=bus):                       # prima i treni: i bus si agganciano solo alle loro stazioni
            linea, serv, num = info[c]
            g = att.get(serv, 0)
            if not g:
                continue
            cat = "BUS" if bus(c) else re.sub(r"^\d+_", "", linea).replace(" ", "")
            tipo = 3 if cat == "BUS" else 2 if cat in LIBERI or re.search("mxp|malpensa", cat, re.I) else 1 if trenord else 0
            s = []
            for _, x, a, p, fl in v[c]:
                if x not in ff or a is None:
                    continue
                if (x, cat == "BUS") not in dove:
                    m = ff.get(ff[x][3]) or ff[x]          # la stazione, non il singolo binario
                    dove[x, cat == "BUS"] = self.stazione(m[0], m[1:3], m[4] or x, cat != "BUS")
                i = dove[x, cat == "BUS"]
                if i is not None and not (s and s[-1][0] == i):
                    s.append((i, a, p, fl))
            if len(s) < 2:
                continue
            tempi = [t - u for x, y in zip(s, s[1:]) for t, u in ((y[1], x[2]), (y[2], y[1]))][:-1]
            k = (tuple(x[0] for x in s), "".join(str(x[3]) for x in s).rstrip("0"), tuple(tempi), s[0][2], cat, tipo)
            n = self.corse.get(k, (0, ""))
            self.corse[k] = (n[0] | g, n[1] or ("" if trenord else num))
            for x in s:
                self.passaggi[x[0]] += bin(g).count("1") * (tipo != 3)
        print(f"{'Trenord' if trenord else 'Trenitalia'}: {len(self.corse) - prima} corse, {len(self.staz)} stazioni in tutto")
        return len(self.corse) - prima


def prepara(files, f_metro, oggi, comuni):
    """files: [(file, e' Trenord)]"""
    q = Rete()
    for f, tn in files:
        q.aggiungi(f, oggi, tn)
    staz, archi, linee = {}, defaultdict(dict), {}
    if f_metro:
        try:
            staz, archi, linee = metro(zipfile.ZipFile(f_metro))
        except Exception as x:
            print(f"::warning::Metropolitana non letta: {type(x).__name__}: {x}")
    ordine = sorted(range(len(q.staz)), key=lambda i: q.staz[i][0])
    nuovo = {i: n for n, i in enumerate(ordine)}
    ss = [q.staz[i] for i in ordine]
    metri = sorted(staz)
    porte = [i for i, s in enumerate(ss) if any(dist(s[1:], staz[n][1:]) < 1.2 for n in metri)]
    # a piedi fra stazioni vicine, in metropolitana fra le stazioni di Milano
    piedi = {(nuovo[i], nuovo[j]): (a_piedi(d) + 2, "") for i, s in enumerate(q.staz) for d, j in q.vicine(s[1:], .7) if i != j}
    pm = {}
    for i in porte:
        e = percorsi(ss[i][1:], staz, archi, linee)
        pm[i] = [list(e[n]) if n in e else None for n in metri]
        for j in porte:
            for n in metri:
                if i != j and n in e and (d := dist(staz[n][1:], ss[j][1:])) < .5:
                    m = (e[n][0] + a_piedi(d) + 2, e[n][1])
                    if m[1] and m[0] < piedi.get((i, j), (999,))[0]:
                        piedi[i, j] = m
    prov = lambda p: min(comuni, key=lambda c: (p[0] - c[2]) ** 2 + ((p[1] - c[3]) * .7) ** 2)[1] if comuni else ""
    pat, prof, cat, cor = {}, {}, {}, []
    n = lambda d, k: d.setdefault(k, len(d))
    for (st, fl, tempi, dep, c, tipo), (g, num) in sorted(q.corse.items(), key=lambda x: x[0][3]):
        cor.append([n(pat, (tuple(nuovo[i] for i in st), fl)), n(prof, tempi), dep, n(cat, (c, tipo)), num, g])
    peso = [q.passaggi[i] for i in ordine]
    citta = []
    for c in CITTA:
        v = [i for i, s in enumerate(ss) if s[0].startswith(c + " ") and peso[i]]
        if len(v) > 1:
            citta.append([c, max(v, key=lambda i: (bool(re.search("Centrale|Termini|Maria Novella|Porta Nuova", ss[i][0])), peso[i])), v])
    indice = {"da": oggi.isoformat(), "giorni": GIORNI, "tariffe": TARIFFE, "media": MEDIA, "metro": METRO, "metro4": METRO4,
              "staz": [[*s, round(p / GIORNI), int(prov(s[1:]) in ("MI", "MB"))] for s, p in zip(ss, peso)], "citta": citta,
              "mete": [[titolo(x), *staz[x]] for x in metri], "pm": pm}
    return indice, {"pat": [[list(a), b] if b else [list(a)] for a, b in pat], "prof": [list(x) for x in prof], "cat": [list(x) for x in cat], "cor": cor,
                    "piedi": [[a, b, *m] for (a, b), m in sorted(piedi.items())]}


def main(out, dal_sito, comuni=(), scarica=scarica, oggi=None, minimo=1000):
    oggi = oggi or date.today()
    guai, tutto, file = [], None, {}
    for nome, u in (("Trenitalia", TRENITALIA), ("Trenord", TRENORD), ("metropolitana", MILANO)):
        try:
            file[nome] = scarica(u)
        except Exception as x:
            guai.append(nome)
            print(f"::warning::{nome}: orari non aggiornati: {type(x).__name__}: {x}"[:300])
    try:
        i, r = prepara([(file[n], n == "Trenord") for n in ("Trenitalia", "Trenord") if n in file], file.get("metropolitana"), oggi, comuni)
        if len(r["cor"]) < minimo:
            raise ValueError(f"solo {len(r['cor'])} corse")
        tutto = {"i": i, "r": r}
    except Exception as x:
        guai.append(f"{type(x).__name__}: {x}"[:160])
        print(f"::warning::Treni non aggiornati: {guai[-1]}")
    if guai:                               # meglio i dati completi di prima, finche' coprono ancora una settimana
        try:
            b = dal_sito("tm_italia.json.gz")
            v = json.loads(gzip.decompress(b)) if b else None
            if v and (not tutto or date.fromisoformat(v["i"]["da"]) + timedelta(GIORNI - 8) >= oggi and len(v["r"]["cor"]) > len(tutto["r"]["cor"])):
                tutto = v
        except Exception as x:
            print(f"Treni gia' pubblicati non riletti: {x}")
    testo = lambda x: json.dumps(x, ensure_ascii=False, separators=(",", ":"))
    i, r = (tutto["i"], tutto["r"]) if tutto else ({"staz": [], "mete": []}, {"cor": []})
    if tutto:
        (out / "tm_rete.json").write_text(testo(r), "utf-8")
        (out / "tm_italia.json.gz").write_bytes(gzip.compress(testo(tutto).encode(), 9))
    (out / "tm_indice.json").write_text(testo({**i, "corse": len(r["cor"]), "errore": ", ".join(guai)}), "utf-8")
    print(f"Treni: {len(i['staz'])} stazioni, {len(r['cor'])} corse, {len(i['mete'])} fermate della metropolitana di Milano")
