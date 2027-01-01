"""Scarica i prezzi ufficiali MIMIT e prepara i file letti dal sito. Solo libreria standard."""
import csv, gzip, json, math, os, re, shutil, statistics, subprocess, sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BASE = "https://www.mimit.gov.it/images/exportCSV/"
FILES = ("anagrafica_impianti_attivi.csv", "prezzo_alle_8.csv")
# Archivio pubblico degli stessi file MIMIT: serve una volta sola, per recuperare i giorni passati
PASSATO = "https://raw.githubusercontent.com/LucaDDDD/benzina-data/main/data/{0:%Y}/{0:%m}/prezzo_alle_8-{0:%Y%m%d}.csv.gz"
EPOCA = date(2026, 1, 1)
OUT = Path(__file__).parent / "sito" / "dati"
GIORNI_STORICO = 90   # medie giornaliere conservate
MAX_GIORNI = 30      # prezzi comunicati prima di cosi' vengono scartati
CELLA = 0.5          # gradi: deve coincidere con CELLA in index.html


def testo(nome, cartella):
    if cartella:
        b = (Path(cartella) / nome).read_bytes()
    else:
        b = subprocess.run(["curl", "-fsSL", "--retry", "5", "--retry-delay", "20", "--retry-all-errors",
                            "--max-time", "180", BASE + nome], check=True, capture_output=True).stdout
    try:
        return b.decode("utf-8-sig")
    except UnicodeDecodeError:
        return b.decode("latin-1")


def righe(t):
    linee = t.splitlines()
    i = next((n for n, l in enumerate(linee[:5]) if l.lower().lstrip('"').startswith("idimpianto")), None)
    if i is None:
        sys.exit("Formato inatteso: intestazione idImpianto non trovata")
    sep = "|" if "|" in linee[i] else ";"
    n = len(linee[i].split(sep))
    for r in csv.reader(linee[i + 1:], delimiter=sep, quoting=csv.QUOTE_NONE):
        if len(r) == n:
            yield [c.strip().strip('"') for c in r]


def tipo(d):
    d = d.lower().strip()
    if d in ("benzina", "gasolio", "gpl", "metano"):
        return d
    return "hvo" if "hvo" in d else None


def scarica(url):
    """Contenuto di url, oppure None se non esiste."""
    p = subprocess.run(["curl", "-sSL", "--retry", "4", "--retry-delay", "10", "--max-time", "120",
                        "-w", "\\n%{http_code}", url], check=True, capture_output=True)
    corpo, codice = p.stdout.rsplit(b"\n", 1)
    if codice == b"404":
        return None
    if codice != b"200":
        raise RuntimeError(f"errore {codice.decode()} su {url}")
    return corpo


def dal_sito(nome):
    """Lo storico sta nel sito gia' pubblicato: si rilegge da li'. Se il sito non risponde ci si ferma, per non perderlo."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return None
    utente, progetto = repo.split("/")
    return scarica(f"https://{utente.lower()}.github.io/{progetto}/dati/{nome}")


def leggi_prezzi(pre):
    """Data di estrazione e prezzi {impianto: {(carburante, self): (prezzo, data)}} di un file prezzi."""
    m = re.search(r"(\d{4}-\d{2}-\d{2})", pre.splitlines()[0])
    estr = datetime.strptime(m[1], "%Y-%m-%d") if m else datetime.now()
    prezzi, grezzi = defaultdict(dict), []
    for r in righe(pre):
        f = tipo(r[1])
        try:
            p, d = float(r[2].replace(",", ".")), datetime.strptime(r[4][:10], "%d/%m/%Y")
        except ValueError:
            continue
        if f and p > 0 and (estr - d).days <= MAX_GIORNI:
            grezzi.append((r[0], f, p, int(r[3] == "1"), d.strftime("%Y-%m-%d")))
    med = {f: statistics.median(g[2] for g in grezzi if g[1] == f) for f in {g[1] for g in grezzi}}
    for i, f, p, s, d in grezzi:
        if not .6 * med[f] <= p <= 1.7 * med[f]:
            continue                       # errore di battitura del gestore
        k = (f, s)
        if k not in prezzi[i] or p < prezzi[i][k][0]:
            prezzi[i][k] = (p, d)
    return estr, prezzi


def registra(arch, n, prezzi):
    """Aggiunge il giorno n. Di ogni prezzo si salvano solo i cambiamenti: [giorno, prezzo, giorno, prezzo...]"""
    for i, pp in prezzi.items():
        for (f, s), (p, _) in pp.items():
            x = arch["s"].setdefault(i, {}).setdefault(f"{f}{s}", [])
            if x and x[-2] == n:           # stesso giorno rielaborato
                del x[-2:]
            if not x or x[-1] != p:
                x += [n, p]


def accorcia(arch, primo):
    """Tiene solo i giorni da primo in poi, riportando li' l'ultimo prezzo precedente."""
    arch["da"] = max(arch["da"], primo)
    for i in list(arch["s"]):
        for k, x in list(arch["s"][i].items()):
            j = max((j for j in range(0, len(x), 2) if x[j] <= primo), default=0)
            x = x[j:]
            x[0] = max(x[0], primo)
            arch["s"][i][k] = x


def medie_di(prezzi, dove):
    somme = defaultdict(lambda: defaultdict(list))
    for i, pp in prezzi.items():
        if i in dove:
            for f in {k[0] for k in pp}:
                m = min(v[0] for k, v in pp.items() if k[0] == f)
                somme["IT"][f].append(m)
                somme[dove[i]][f].append(m)
    return {z: {f: round(statistics.mean(v), 4) for f, v in d.items()} for z, d in somme.items()}


def recupera(oggi, dove, prendi):
    """Prima volta: ricostruisce i giorni passati dall'archivio pubblico."""
    arch, storico = {"da": (oggi - EPOCA).days, "ok": 0, "s": {}}, {}
    for g in range(GIORNI_STORICO - 1, 0, -1):
        try:
            b = prendi(PASSATO.format(oggi - timedelta(g)))
            if not b:
                continue
            t = gzip.decompress(b)
            estr, prezzi = leggi_prezzi(t.decode("utf-8-sig", "replace"))
        except (Exception, SystemExit) as x:
            print(f"Giorno saltato ({oggi - timedelta(g)}): {x}")
            continue
        if estr.date() >= oggi:
            continue
        n = (estr.date() - EPOCA).days
        registra(arch, n, prezzi)
        arch["da"] = min(arch["da"], n)
        arch["ok"] += 1
        storico[estr.strftime("%Y-%m-%d")] = medie_di(prezzi, dove)
    print(f"Recuperati {arch['ok']} giorni passati")
    return arch, storico


def aggiungi(storico, giorno, medie):
    s = {**storico, giorno: medie}
    return {g: s[g] for g in sorted(s)[-GIORNI_STORICO:]}


def main(cartella=None, minimo=5000, prendi=scarica, ev=None, tr=None, tc=None, bg=None, vx=None, pk=None, cm=None):
    ana, pre = (testo(f, cartella) for f in FILES)
    estr, prezzi = leggi_prezzi(pre)
    oggi = estr.date()

    celle, comuni, n = defaultdict(list), defaultdict(list), 0
    dove, posto = {}, {}
    for r in righe(ana):
        try:
            la, lo = float(r[8].replace(",", ".")), float(r[9].replace(",", "."))
        except ValueError:
            continue
        if not (35 <= la <= 47.5 and 6 <= lo <= 19) or r[0] not in prezzi:
            continue
        pp = [[f, p, s, d] for (f, s), (p, d) in prezzi[r[0]].items()]
        if not pp:
            continue
        celle[f"{math.floor(la / CELLA)}_{math.floor(lo / CELLA)}"].append(
            [r[4], r[2], re.sub(r"[\s,-]*\b\d{5}$", "", r[5]), r[6], r[7], round(la, 5), round(lo, 5), int("autostrad" in r[3].lower()), pp])
        comuni[r[6].upper(), r[7].upper()].append((la, lo))
        n += 1
        posto[r[0]] = (f"{math.floor(la / CELLA)}_{math.floor(lo / CELLA)}",
                       "_".join(str(round(v, 5)).removesuffix(".0") for v in (la, lo)))
        if "autostrad" not in r[3].lower():
            dove[r[0]] = r[7].upper()
    if n < minimo:
        sys.exit(f"Solo {n} distributori: dati sospetti, non aggiorno")

    vecchio = dal_sito("archivio.json.gz")
    arch = json.loads(gzip.decompress(vecchio)) if vecchio else None
    storico = json.loads(dal_sito("storico.json") or b"{}")
    if not arch or not arch["ok"]:
        arch, passato = recupera(oggi, dove, prendi)
        storico = {**passato, **storico}
    n_oggi = (oggi - EPOCA).days
    registra(arch, n_oggi, prezzi)
    arch["a"] = n_oggi
    accorcia(arch, n_oggi - GIORNI_STORICO + 1)
    medie = medie_di(prezzi, dove)
    storico = aggiungi(storico, estr.strftime("%Y-%m-%d"), medie)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    scrivi = lambda nome, x: (OUT / nome).write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), "utf-8")
    for k, v in celle.items():
        scrivi(k + ".json", v)
    (OUT / "archivio.json.gz").write_bytes(gzip.compress(json.dumps(arch, separators=(",", ":")).encode(), 9))
    zone = defaultdict(dict)
    for i, (cella, chiave) in posto.items():
        if i in arch["s"]:
            zone[cella][chiave] = arch["s"][i]
    for cella, x in zone.items():          # letto dalla pagina solo quando si sceglie un distributore
        scrivi(f"storia_{cella}.json", {"da": arch["da"], "a": n_oggi, "s": x})
    scrivi("storico.json", storico)
    for z in medie:                        # un file piccolo per provincia, letto dalla pagina
        scrivi(f"zona_{re.sub('[^A-Z]', '', z)}.json", [[g, m[z]] for g, m in storico.items() if z in m])
    quanti, punti = defaultdict(lambda: defaultdict(int)), defaultdict(list)
    for i, z in dove.items():
        for f in {k[0] for k in prezzi[i]} if i in prezzi else ():
            quanti[z][f] += 1
    for (c, z), v in comuni.items():
        punti[z] += v
    # classifica delle province: [sigla, lat, lon, {carburante: [prezzo medio, distributori]}]
    scrivi("province.json", {"data": estr.strftime("%Y-%m-%d"), "p": [
        [z, round(statistics.median(x[0] for x in punti[z]), 3), round(statistics.median(x[1] for x in punti[z]), 3), {f: [m, quanti[z][f]] for f, m in medie[z].items()}]
        for z in sorted(medie) if z != "IT" and punti.get(z)]})
    scrivi("indice.json", {
        "data": estr.strftime("%Y-%m-%d"), "n": n, "medie": medie["IT"], "celle": sorted(celle),
        "comuni": sorted([c, p, round(statistics.median(x[0] for x in v), 4), round(statistics.median(x[1] for x in v), 4)]
                         for (c, p), v in comuni.items())})
    print(f"{n} distributori, {len(comuni)} comuni, dati del {estr:%d/%m/%Y}")
    try:
        import colonnine
        colonnine.main(OUT, dal_sito, **(ev or {}))
    except Exception as x:                 # le colonnine non devono mai bloccare i carburanti
        print(f"::warning::Colonnine saltate: {x}")
    try:
        import treni
        treni.main(OUT, dal_sito, json.loads((OUT / "indice.json").read_text("utf-8"))["comuni"], **(tr or {}))
    except Exception as x:
        print(f"::warning::Treni saltati: {x}")
    try:
        import telecamere
        telecamere.main(OUT, dal_sito, **(tc or {}))
    except Exception as x:
        print(f"::warning::Telecamere saltate: {x}")
    try:
        import bagni
        bagni.main(OUT, dal_sito, **(bg or {}))
    except Exception as x:
        print(f"::warning::Bagni saltati: {x}")
    try:
        import autovelox
        autovelox.main(OUT, dal_sito, **(vx or {}))
    except Exception as x:
        print(f"::warning::Autovelox saltati: {x}")
    try:
        import parcheggi
        parcheggi.main(OUT, dal_sito, **(pk or {}))
    except Exception as x:
        print(f"::warning::Parcheggi saltati: {x}")
    try:
        import comuni as altri_comuni
        altri_comuni.main(OUT, dal_sito, json.loads((OUT / "indice.json").read_text("utf-8"))["comuni"], **(cm or {}))
    except Exception as x:
        print(f"::warning::Comuni saltati: {x}")


if __name__ == "__main__":
    main(*( [sys.argv[1], 1] if len(sys.argv) > 1 else [] ))
