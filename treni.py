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
# Tariffari regionali, 2a classe ordinaria, letti il 31/12/2026 da trenitalia.com e trenitaliatper.it: regione|fino a km:euro|province.
# Quando una regione cambia i prezzi va aggiornata la sua riga. In Campania le fasce sono a zone: qui sono ricondotte ai km.
TARIFFARI_DEL = "2026-12-31"
TESTO = """Piemonte|5:1,80 10:2,30 15:2,60 20:3,30 25:3,80 30:4,40 35:4,70 40:5,10 45:5,40 50:5,70 60:6,50 70:7,10 80:7,80 90:8,60 100:9,60 125:10,70 150:11,40 175:13,10 200:14,90 225:16,50 250:18,10 275:19,60 300:21,20 325:22,70 350:24,20 375:25,80 400:27,30 425:28,90 450:30,40 475:31,90 500:33,50 525:35 550:36,60 575:38 600:39,60 625:41,20 650:42,70 675:44,20 700:45,80|AL AT BI CN NO TO VB VC
Valle d'Aosta|5:1,25 10:1,45 15:1,80 20:2,10 25:2,50 30:2,80 35:3,15 40:3,45 45:3,75 50:3,95 60:4,20 70:4,80 80:5,40 90:5,95 100:6,45 125:7,45 150:8,75 175:10,15 200:11,55 225:12,95 250:14,35 275:15,75 300:17,15 325:18,55 350:19,95 375:21,35 400:22,75 425:24,15 450:25,55 475:26,95 500:28,35 525:29,75 550:31,15 575:32,55 600:33,95 625:35,35 650:36,75 675:38,15 700:39,55|AO
Lombardia|LOMBARDIA|BG BS CO CR LC LO MB MI MN PV SO VA
Trento|4:1,10 7:1,30 11:1,80 15:2,20 20:2,50 25:2,90 30:3,10 35:3,30 40:3,50 45:3,70 50:4 60:4,40 70:4,70 80:5,10 90:5,50 100:5,80 110:6,10 120:6,40 130:6,70 140:7 150:7,30|TN
Bolzano|BOLZANO|BZ
Veneto|10:2,15 20:3,10 30:4,05 40:5,00 50:5,85 60:6,60 70:7,30 80:7,90 90:8,50 100:9,00 110:9,80 120:10,55 130:11,85 140:12,70 150:13,55 160:14,30 170:15,10 180:15,70 190:16,45 200:17,15 220:18,85 240:20,60 260:22,30 280:24,00 300:25,75 320:27,45 340:29,15 360:30,90 380:32,60 400:34,30 420:36,05 440:37,75 460:39,45 480:41,20 500:42,90 520:44,15 540:45,40 560:46,60 580:47,80 600:49,00 620:50,05 640:51,20 660:52,30 680:53,30 700:54,30|BL PD RO TV VE VI VR
Friuli Venezia Giulia|4:1,50 9:1,85 14:2,50 20:3,25 30:3,90 40:4,75 50:5,55 60:6,75 70:8,00 80:8,85 90:10,30 100:11,35 125:13,90 150:16,20 175:18,50 200:20,80 225:23,15 250:25,45 275:27,75 300:29,90 325:32,10 350:34,20 375:36,30 400:38,30 425:40,30 450:42,25 475:44,20 500:46,00 525:47,80 550:49,65 575:51,35 600:53,05 625:54,70 650:56,35 675:57,95 700:59,45|GO PN TS UD
Liguria|5:2,40 10:2,70 15:3,00 20:3,50 30:4,60 40:5,20 50:6,20 60:7,40 70:8,10 80:8,90 90:9,80 100:10,50 125:12,80 150:15,00 175:17,40 200:19,30 225:21,70 250:23,90 275:26,10 300:28,20 325:30,30 350:32,40 375:34,40 400:36,30 425:38,60 450:40,50 475:42,50 500:44,70 525:49,20 550:51,10 575:53,20 600:55,50 625:57,90 650:59,30 675:61,50 700:63,90|GE IM SP SV
Emilia-Romagna|10:1,60 20:2,70 30:3,70 40:4,50 50:5,50 60:6,30 70:7,20 80:7,70 90:8,50 100:9,30 125:11,30 150:13,30 175:15,20 200:16,80 225:18,80 250:20,60 275:22,60 300:24,60 325:26,40 350:28,20 375:29,50 400:30,50 425:32,30 450:34,10 475:35,90 500:37,80 525:39,50 550:41,20 575:43,00 600:44,70 625:46,40 650:48,10 675:49,90 700:51,60|BO FC FE MO PC PR RA RE RN
Toscana|10:1,70 20:3,00 30:4,10 40:5,30 50:6,60 60:7,30 70:8,00 80:8,90 90:9,80 100:10,80 110:11,40 120:12,40 130:13,30 140:14,30 150:15,10 160:15,90 170:16,80 180:17,50 190:18,40 200:19,10 210:20,00 220:20,50 230:21,40 240:22,20 250:22,80 260:23,50 270:24,20 280:25,00 290:25,80 300:26,60 310:27,40 320:28,20 330:29,00 340:29,80 350:30,60 360:31,40 370:32,20 380:33,00 390:33,70 400:34,50 420:36,10 440:37,70 460:39,20 480:40,80 500:42,30 520:43,90 540:45,20 560:46,50 580:47,80 600:49,00 620:50,30 640:51,60 660:53,00 680:54,10 700:55,50|AR FI GR LI LU MS PI PO PT SI
Umbria|7:1,60 10:2,25 15:2,75 20:3,40 25:4,00 30:4,50 35:5,15 40:5,65 45:6,25 50:6,90 60:7,40 70:8,05 80:8,55 90:9,15 100:9,80 110:10,30 130:11,90 150:13,35 170:14,80 190:16,25 210:17,70 230:19,15 250:20,60 270:22,35 290:23,95 310:25,60 330:27,35 350:28,95 370:30,60 390:32,30 410:33,90 430:35,60 450:37,25 470:38,90 490:40,50 510:42,15 530:43,90 550:45,50 570:47,15 590:48,80 610:50,45 630:52,15 650:53,80 670:55,45 690:57,05 700:57,95|PG TR
Marche|10:2,10 20:2,70 30:3,95 40:4,95 50:5,80 60:6,45 70:7,50 80:8,25 90:9,20 100:10,20 110:11,15 120:12,35 130:13,05 140:13,55 150:14,55 160:15,50 170:16,20 180:17,25 190:17,95 200:18,80 220:20,70 240:22,45 260:24,35 280:26,15 300:28,10 320:29,85 340:31,70 360:33,65 380:35,45 400:37,40 420:39,30 440:41,15 460:43,00 480:44,85 500:46,80 520:48,45 540:50,15 560:52,05 580:53,85 600:55,65 620:57,45 640:59,20 660:61,05 680:62,80 700:64,55|AN AP FM MC PU
Lazio|10:1,10 20:1,50 30:2,10 40:2,60 50:3,00 60:3,60 70:4,10 80:4,60 90:5,10 100:5,60 125:7,00 150:8,40 175:9,70 200:11,00 225:12,30 250:13,50 275:14,70 300:15,80 325:16,90 350:18,20 375:19,50 400:20,80 425:22,10 450:23,40 475:24,70 500:26,00 525:27,30 550:28,60 575:29,90 600:31,20 625:32,50 650:33,80 675:35,10 700:36,40|FR LT RI RM VT
Abruzzo|10:1,60 20:2,50 30:4,00 40:4,80 50:5,70 60:7,10 70:7,90 80:8,10 90:8,90 100:9,70 110:10,80 120:11,50 130:12,10 140:13,20 150:13,90 160:14,70 170:15,50 180:16,30 190:16,70 200:17,40 220:18,00 240:18,80 260:19,40 280:19,80 300:20,30 320:20,80 340:21,40 360:21,90 380:22,40 400:23,00 420:23,50 440:24,00 460:24,60 480:25,10 500:25,60 520:26,20 540:26,70 560:27,20 580:27,80 600:28,30 620:28,80 640:29,40 660:29,90 680:30,40 700:31,10|AQ CH PE TE
Molise|10:1,50 20:1,90 30:2,80 40:3,30 50:4,10 60:4,60 70:5,20 80:5,80 90:6,70 100:7,40 110:8,10 120:8,90 130:9,70 140:10,30 150:11,10 160:11,90 170:12,30 180:13,10 190:13,90 200:14,60 210:15,10 220:15,80 230:16,60 240:17,30 250:17,90 260:18,40 270:19,10 280:20,00 290:20,70 300:21,20 320:22,80 340:24,30 360:25,90 380:27,20 400:28,80 420:29,90 440:31,10 460:32,20 480:33,40 500:34,90 520:35,80 540:36,50 560:37,50 580:38,40 600:39,30 620:40,20 640:41,00 660:42,00 680:42,90 700:43,80|CB IS
Campania|10:1,60 20:2,50 30:3,00 40:3,60 50:4,20 60:5,00 70:5,60 80:6,10 90:6,60 100:7,00 125:8,60 150:9,70 175:10,90 200:11,80 225:14,00 250:15,80|AV BN CE NA SA
Puglia|15:1,30 20:1,80 25:2,20 30:2,60 35:3,10 40:3,50 45:4,00 50:4,40 60:5,30 70:6,20 80:7,00 90:7,90 100:8,80 110:9,70 120:10,60 130:11,40 140:12,30 150:13,20 160:14,10 170:15,00 180:15,80 190:16,70 200:17,60 210:18,50 220:19,30 230:20,20 240:21,10 250:22,00 260:22,90 270:23,70 280:24,60 300:26,00 310:27,00 320:28,00 330:29,00 340:30,00 350:31,00 360:32,00 380:33,00 390:34,00 400:35,00 420:37,00 440:39,00 460:40,00 480:42,00 500:44,00 520:46,00 540:47,00 560:49,00 580:51,00 600:53,00 620:55,00 640:56,00 660:58,00 680:60,00 700:62,00|BA BR BT FG LE TA
Basilicata|10:1,15 20:1,55 30:2,20 40:2,85 50:3,25 60:3,55 70:4,20 80:4,75 90:5,25 100:5,70 125:7,15 150:8,55 175:9,80 200:11,15 225:12,65 250:14,05 275:15,30 300:16,45 325:17,75 350:19,25 400:21,65 450:24,15 500:26,95 550:29,35 600:32,05 650:34,85 700:37,45|MT PZ
Calabria|10:1,40 20:2,10 30:2,70 40:3,40 50:4,00 60:4,70 70:5,40 80:6,00 90:6,70 100:7,40 125:8,50 150:10,20 175:11,90 200:13,50 225:15,20 250:16,80 275:18,50 300:20,20 325:21,80 350:23,50 375:25,20 400:26,80 425:28,50 450:30,10 475:31,80 500:33,50 525:35,10 550:36,80 575:38,40 600:40,10 625:41,80 650:43,40 675:45,10 700:46,80|CS CZ KR RC VV
Sicilia|10:2,20 20:3,30 30:3,90 40:4,80 50:5,50 60:6,50 70:7,10 80:7,90 90:8,80 100:9,70 110:10,10 120:10,50 130:11,10 140:11,40 150:11,70 160:11,90 170:12,60 180:12,90 190:13,40 200:14,30 220:15,10 240:16,30 260:17,20 280:18,20 300:19,10 320:20,00 340:21,00 360:22,10 380:23,00 400:24,20 420:25,20 440:26,30 460:27,20 480:28,10 500:29,30 520:30,50 540:31,60 560:32,80 580:33,90 600:35,30 620:36,50 640:37,80 660:39,10 680:40,30 700:41,70|AG CL CT EN ME PA RG SR TP
Sardegna|10:1,30 20:1,90 30:2,50 40:3,10 50:3,70 60:4,30 70:4,90 80:5,50 90:6,10 100:6,70 125:8,10 150:9,50 175:11,00 200:12,50 225:14,00 250:15,50 275:16,50 300:18,00 325:19,50 350:21,00|CA NU OR SS SU OT OG CI VS
Campania via Napoli|10:1,90 20:2,80 30:3,50 40:4,20 50:4,90 60:5,80 70:6,50 80:6,90 90:7,20 100:8,00 125:9,60 150:10,90 175:12,00 200:13,00 225:15,00 250:16,80|"""


def tariffari():
    """[[regione, [[km, euro], ...]], ...] e {provincia: numero della regione}"""
    v, pr = [], {}
    for n, riga in enumerate(TESTO.splitlines()):
        nome, f, pp = riga.split("|")
        if f == "LOMBARDIA":
            f = [list(x) for x in TARIFFE]
        elif f == "BOLZANO":                 # 0,20 euro al km, arrotondati al mezzo euro superiore
            f = [[k / 2, k / 10] for k in range(5, 505, 5)]
        else:
            f = [[int(a), float(b.replace(",", "."))] for a, b in (x.split(":") for x in f.split())]
        v.append([nome, f])
        pr |= {p: n for p in pp.split()}
    return v, pr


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
            m = max(v, key=lambda i: (bool(re.search("Centrale|Termini|Maria Novella|Porta Nuova", ss[i][0])), peso[i]))
            citta.append([c, m, [i for i in v if dist(ss[i][1:], ss[m][1:]) < 5]])       # solo le stazioni in citta', non quelle di periferia
    reg = tariffari()[1]
    indice = {"da": oggi.isoformat(), "giorni": GIORNI, "tariffe": tariffari()[0], "tariffe_del": TARIFFARI_DEL, "metro": METRO, "metro4": METRO4,
              "staz": [[*s, round(p / GIORNI), int(v in ("MI", "MB")), reg.get(v, 2)] for s, p, v in zip(ss, peso, (prov(s[1:]) for s in ss))], "citta": citta,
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
