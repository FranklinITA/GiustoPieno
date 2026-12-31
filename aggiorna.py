"""Scarica i prezzi ufficiali MIMIT e prepara i file letti dal sito. Solo libreria standard."""
import csv, json, math, os, re, shutil, statistics, subprocess, sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

BASE = "https://www.mimit.gov.it/images/exportCSV/"
FILES = ("anagrafica_impianti_attivi.csv", "prezzo_alle_8.csv")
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


def storico_online():
    """Le medie dei giorni scorsi stanno nel sito gia' pubblicato: si rileggono da li'."""
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not repo:
        return {}
    utente, nome = repo.split("/")
    url = f"https://{utente.lower()}.github.io/{nome}/dati/storico.json"
    p = subprocess.run(["curl", "-sSL", "--retry", "4", "--retry-delay", "10", "--max-time", "60",
                        "-w", "\n%{http_code}", url], check=True, capture_output=True, text=True)
    corpo, codice = p.stdout.rsplit("\n", 1)
    if codice == "404":
        return {}                          # prima volta
    if codice != "200":
        sys.exit(f"Storico non leggibile (errore {codice}): non aggiorno per non perderlo")
    return json.loads(corpo)


def aggiungi(storico, giorno, medie):
    s = {**storico, giorno: medie}
    return {g: s[g] for g in sorted(s)[-GIORNI_STORICO:]}


def main(cartella=None, minimo=5000):
    ana, pre = (testo(f, cartella) for f in FILES)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", pre.splitlines()[0])
    estr = datetime.strptime(m[1], "%Y-%m-%d") if m else datetime.now()

    prezzi = defaultdict(dict)
    grezzi = []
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

    celle, comuni, n = defaultdict(list), defaultdict(list), 0
    somme = defaultdict(lambda: defaultdict(list))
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
        if "autostrad" not in r[3].lower():
            for f in {x[0] for x in pp}:
                m = min(x[1] for x in pp if x[0] == f)
                somme["IT"][f].append(m)
                somme[r[7].upper()][f].append(m)
    if n < minimo:
        sys.exit(f"Solo {n} distributori: dati sospetti, non aggiorno")

    medie = {z: {f: round(statistics.mean(v), 4) for f, v in d.items()} for z, d in somme.items()}
    storico = aggiungi({} if cartella else storico_online(), estr.strftime("%Y-%m-%d"), medie)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    scrivi = lambda nome, x: (OUT / nome).write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), "utf-8")
    for k, v in celle.items():
        scrivi(k + ".json", v)
    scrivi("storico.json", storico)
    for z in medie:                        # un file piccolo per provincia, letto dalla pagina
        scrivi(f"zona_{re.sub('[^A-Z]', '', z)}.json", [[g, m[z]] for g, m in storico.items() if z in m])
    scrivi("indice.json", {
        "data": estr.strftime("%Y-%m-%d"), "n": n, "medie": medie["IT"], "celle": sorted(celle),
        "comuni": sorted([c, p, round(statistics.median(x[0] for x in v), 4), round(statistics.median(x[1] for x in v), 4)]
                         for (c, p), v in comuni.items())})
    print(f"{n} distributori, {len(comuni)} comuni, dati del {estr:%d/%m/%Y}")


if __name__ == "__main__":
    main(*( [sys.argv[1], 1] if len(sys.argv) > 1 else [] ))
