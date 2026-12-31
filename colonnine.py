"""Colonnine elettriche: legge la Piattaforma Unica Nazionale (MASE/GSE), al massimo una volta al giorno.
Solo libreria standard. Se qualcosa non va, i carburanti si aggiornano lo stesso e restano le colonnine precedenti."""
import gzip, hashlib, hmac, json, math, re, time, urllib.error, urllib.request
from collections import defaultdict
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

SITO = "https://www.piattaformaunicanazionale.it"
API = "https://api.pun.piattaformaunicanazionale.it"
AGENTE = "GiustoPieno/1.0 (+https://github.com/FranklinITA/GiustoPieno)"
CELLA = 0.5
VERSIONE = 2      # da aumentare quando cambia il modo di leggere i dati: obbliga a riscaricarli
ORE = 20          # sotto questa eta' si riusano i dati gia' pubblicati
MINIMO = 10000    # colonnine: sotto, i dati sono sospetti

# Listini a consumo senza abbonamento, in euro al kWh: si usano solo dove la colonnina non dichiara il prezzo.
# soglie: kW da cui una colonnina in continua passa da "dc" a "hpc". Enel: prezzi diurni.
# DA RICONTROLLARE OGNI TANTO: dopo LISTINI_FINO non vengono piu' mostrati.
LISTINI_DEL = "2026-12"
LISTINI_FINO = date(2027, 4, 30)
LISTINI = {
    "Enel": {"ac": .73, "dc": .79, "hpc": .82, "da": 100},        # enel.it, 1/12/2026
    "Ewiva": {"ac": .73, "dc": .79, "hpc": .82, "da": 100},       # stesso listino, con app Enel
    "Plenitude": {"ac": .65, "dc": .85, "hpc": .90, "da": 75},    # eniplenitude.com, vaielettrico.it
    "A2A": {"ac": .65, "dc": .72, "hpc": .90, "da": 150},         # newsauto.it, 19/12/2026
    "Ionity": {"hpc": .85, "da": 100},                            # senza registrazione, newsauto.it
}
NOMI = [("Enel", r"\bENEL\b|^ENX$"), ("Ewiva", r"EWIVA"), ("Plenitude", r"PLENITUDE|BE\s*CHARGE|^BEC$"), ("A2A", r"\bA2A\b"),
        ("Ionity", r"IONITY"), ("Tesla", r"\bTESLA\b"), ("Free To X", r"FREE\s*TO\s*X"), ("Atlante", r"\bATLANTE\b"),
        ("Electra", r"\bELECTRA\b"), ("Duferco", r"DUFERCO"), ("Neogy", r"NEOGY"), ("Powy", r"\bPOWY\b|THEF\s*CHARGING"), ("Repower", r"REPOWER")]
PRESE = {"IEC_62196_T2": "Tipo 2", "IEC_62196_T2_COMBO": "CCS", "CHADEMO": "CHAdeMO", "TESLA_S": "Tesla", "TESLA_R": "Tesla",
         "NACS": "Tesla", "IEC_62196_T1": "Tipo 1", "IEC_62196_T1_COMBO": "CCS 1", "IEC_62196_T3A": "Tipo 3A",
         "IEC_62196_T3C": "Tipo 3C", "DOMESTIC_F": "Schuko", "DOMESTIC_L": "presa italiana"}
CONTINUA = {"IEC_62196_T2_COMBO", "IEC_62196_T1_COMBO", "CHADEMO", "TESLA_S", "TESLA_R", "NACS"}


def http(url, dati=None, testate=None):
    r = urllib.request.Request(url, data=dati, headers={"User-Agent": AGENTE, **(testate or {})})
    with urllib.request.urlopen(r, timeout=60) as x:
        return x.read()


def firma(metodo, url, corpo, testate, cred, regione, servizio, quando):
    """Firma AWS Signature V4, quella usata dalla mappa pubblica."""
    u, sha = urlsplit(url), lambda b: hashlib.sha256(b).hexdigest()
    ora, giorno = quando.strftime("%Y%m%dT%H%M%SZ"), quando.strftime("%Y%m%d")
    t = {**{k.lower(): v for k, v in testate.items()}, "host": u.netloc, "x-amz-date": ora}
    if cred.get("token"):
        t["x-amz-security-token"] = cred["token"]
    nomi = ";".join(sorted(t))
    canon = "\n".join([metodo, u.path or "/", u.query, *(f"{k}:{t[k]}" for k in sorted(t)), "", nomi, sha(corpo)])
    ambito = f"{giorno}/{regione}/{servizio}/aws4_request"
    k = ("AWS4" + cred["segreta"]).encode()
    for p in (giorno, regione, servizio, "aws4_request"):
        k = hmac.new(k, p.encode(), hashlib.sha256).digest()
    f = hmac.new(k, "\n".join(["AWS4-HMAC-SHA256", ora, ambito, sha(canon.encode())]).encode(), hashlib.sha256).hexdigest()
    t["authorization"] = f"AWS4-HMAC-SHA256 Credential={cred['chiave']}/{ambito}, SignedHeaders={nomi}, Signature={f}"
    del t["host"]
    return t


class Pun:
    """Accesso ospite, senza login: lo stesso che la mappa ufficiale da' a ogni visitatore."""

    def __init__(self):
        c = json.loads(http(SITO + "/config.json"))
        self.regione, self.gruppo, self.cred, self.fine = c["AWS_REGION"], c["AWS_IDENTITY_POOL_ID"], None, 0

    def entra(self):
        def cognito(azione, d):
            return json.loads(http(f"https://cognito-identity.{self.regione}.amazonaws.com/", json.dumps(d).encode(),
                                   {"Content-Type": "application/x-amz-json-1.1", "X-Amz-Target": "AWSCognitoIdentityService." + azione}))
        i = cognito("GetId", {"IdentityPoolId": self.gruppo})["IdentityId"]
        c = cognito("GetCredentialsForIdentity", {"IdentityId": i})["Credentials"]
        self.cred = {"chiave": c["AccessKeyId"], "segreta": c["SecretKey"], "token": c["SessionToken"]}
        self.fine = float(c["Expiration"])

    def chiedi(self, percorso, d):
        for n in range(4):
            try:
                if time.time() > self.fine - 120:
                    self.entra()
                corpo, t = json.dumps(d).encode(), {"Content-Type": "application/json"}
                return json.loads(http(API + percorso, corpo, firma("POST", API + percorso, corpo, t, self.cred, self.regione,
                                                                    "execute-api", datetime.now(timezone.utc))))
            except (OSError, ValueError) as x:
                # permesso negato: non si insiste
                if n == 3 or isinstance(x, urllib.error.HTTPError) and x.code in (400, 401, 403, 404):
                    raise
                time.sleep(10 * (n + 1))


def scarica():
    p, ids, pagina = Pun(), [], 0
    while True:
        d = p.chiedi("/v1/chargepoints/public/map/search", {"page": pagina, "size": 1000})
        ids += [x["evse_id"] for x in d.get("content") or [] if x.get("evse_id")]
        if d.get("last", True) or not d.get("content") or pagina > 300:
            break
        pagina += 1
    ids, punti = list(dict.fromkeys(ids)), []
    for i in range(0, len(ids), 100):
        punti += p.chiedi("/v1/chargepoints/group", ids[i:i + 100])
        time.sleep(.1)
    return punti


def num(x):
    try:
        return float(str(x).replace(",", "."))
    except ValueError:
        return None


def operatore(r):
    grezzo = (r.get("businessName") or "").strip()
    for nome, x in NOMI:
        if re.search(x, grezzo, re.I):
            return nome
    n = re.sub(r"[\s,.-]*\b(S\.?\s?R\.?\s?L\.?\s?S?|S\.?\s?P\.?\s?A|S\.?\s?A\.?\s?S|S\.?\s?N\.?\s?C|GMBH|SOCIET[AÀ]'?\s+BENEFIT|B\.?V)\b\.?.*$", "", grezzo, flags=re.I).strip()
    return n or grezzo or "Operatore non indicato"


def costo(r, kw, continua):
    """Prezzo dichiarato per la colonnina: (al kWh, attivazione, al minuto, sosta a pagamento)"""
    t = r.get("punTariffsDetails") or {}
    for voce in (["hpcTariff", "dcTariff"] if kw >= 100 else ["dcTariff", "hpcTariff"]) if continua else ["acTariff"]:
        v = t.get(voce) or {}
        e = num(v.get("energy"))
        if e and .05 <= e <= 2:
            a, m = num(v.get("activation")) or 0, num(v.get("time")) or 0
            return round(e, 3), round(a, 2) if 0 < a < 20 else 0, round(m, 3) if 0 < m < 5 else 0, int(bool(num(v.get("parking"))))
    return None


def listino(nome, kw, continua, oggi):
    x = LISTINI.get(nome)
    if not x or oggi > LISTINI_FINO:
        return None
    return x.get(("hpc" if kw >= x["da"] else "dc") if continua else "ac")


def prepara(punti, oggi):
    """[operatore, indirizzo, comune, lat, lon, forse autostrada, [[kW, continua, presa, posti, guasti, prezzo, fonte, attivazione, al minuto, sosta]]]
    fonte: 1 dichiarato per la colonnina, 2 listino dell'operatore, 0 sconosciuto"""
    siti = {}
    for r in punti:
        stato, co, lo = str(r.get("status")).upper(), r.get("coordinates") or {}, r.get("location") or {}
        la, ln = num(co.get("latitude")), num(co.get("longitude"))
        if stato in ("REMOVED", "PLANNED") or la is None or ln is None or not (35 <= la <= 47.5 and 6 <= ln <= 19):
            continue
        nome, ind = operatore(r), re.sub(r"\s+", " ", lo.get("address") or "").strip()
        s = siti.setdefault((round(la, 5), round(ln, 5), nome), [nome, ind, (lo.get("city") or "").strip(), round(la, 5), round(ln, 5),
                            int(nome == "Free To X" or bool(re.search(r"autostrad|\bA\d{1,2}\b.*\bkm\b", ind, re.I))), {}])
        visti = set()
        for c in r.get("connectors") or []:
            std, w = str(c.get("standard")).upper(), num(c.get("max_electric_power")) or 0
            kw = round(w / 1000 if w > 1000 else w)
            continua = int(std in CONTINUA or str(c.get("power_type")).upper().startswith("DC"))
            k = (kw, continua, PRESE.get(std, "altra presa"))
            if not 1 <= kw <= 1500 or k in visti:
                continue
            visti.add(k)
            g = s[6].setdefault(k, [*k, 0, 0, None, 0, 0, 0, 0])
            g[3] += 1
            g[4] += stato in ("OUTOFORDER", "INOPERATIVE", "BLOCKED")
            p = costo(r, kw, continua)
            if p and (g[6] != 1 or p[0] < g[5]):
                g[5:] = [p[0], 1, *p[1:]]
            elif not g[6]:
                p = listino(nome, kw, continua, oggi)
                if p:
                    g[5:7] = [p, 2]
    return [[*s[:6], sorted(s[6].values(), key=lambda g: -g[0])] for s in siti.values() if s[6]]


def main(out, dal_sito, scarica=scarica, minimo=MINIMO, adesso=None):
    adesso = adesso or datetime.now(timezone.utc)
    errore, dati = "", None
    try:
        b = dal_sito("ev_tutte.json.gz")
        dati = json.loads(gzip.decompress(b)) if b else None
    except Exception as x:
        print(f"Colonnine gia' pubblicate non rilette: {x}")
    if not dati or dati.get("v") != VERSIONE or adesso.timestamp() - dati["t"] > ORE * 3600:
        try:
            siti = prepara(scarica(), adesso.date())
            if len(siti) < minimo:
                raise ValueError(f"solo {len(siti)} colonnine")
            dati = {"v": VERSIONE, "t": int(adesso.timestamp()), "data": adesso.strftime("%Y-%m-%d"), "siti": siti}
        except Exception as x:
            errore = f"{type(x).__name__}: {x}"[:160]
            print(f"::warning::Colonnine non aggiornate: {errore}")
    celle = defaultdict(list)
    for s in dati["siti"] if dati else []:
        celle[f"{math.floor(s[3] / CELLA)}_{math.floor(s[4] / CELLA)}"].append(s)
    scrivi = lambda n, x: (out / n).write_text(json.dumps(x, ensure_ascii=False, separators=(",", ":")), "utf-8")
    for k, v in celle.items():
        scrivi(f"ev_{k}.json", v)
    if dati:
        (out / "ev_tutte.json.gz").write_bytes(gzip.compress(json.dumps(dati, ensure_ascii=False, separators=(",", ":")).encode(), 9))
    con = lambda f: sum(any(g[6] == f for g in s[6]) for v in celle.values() for s in v)
    i = {"data": dati["data"] if dati else None, "n": sum(map(len, celle.values())), "dichiarati": con(1), "listino": con(2),
         "listini": LISTINI_DEL, "celle": sorted(celle), "errore": errore}
    scrivi("ev_indice.json", i)
    print(f"Colonnine: {i['n']}, con prezzo dichiarato {i['dichiarati']}, da listino {i['listino']}")
