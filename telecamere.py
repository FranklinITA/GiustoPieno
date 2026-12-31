"""Telecamere dell'autostrada A22, dai dati aperti (CC0) dell'Open Data Hub Alto Adige. Le immagini restano sul sito di Autobrennero."""
import json, subprocess

URL = "https://tourism.api.opendatahub.com/v1/WebcamInfo?pagenumber=1&pagesize=200&source=a22&active=true&removenullvalues=true"


def scarica():
    p = subprocess.run(["curl", "-fsSL", "--retry", "3", "--retry-delay", "10", "--max-time", "90", URL], capture_output=True, check=True)
    return json.loads(p.stdout)


def main(out, dal_sito, scarica=scarica):
    errore, v = "", []
    try:
        for x in scarica()["Items"]:
            lic, g = x.get("LicenseInfo") or {}, (x.get("GpsPoints") or {}).get("position") or {}
            url, d = x.get("Webcamurl") or "", (x.get("Detail") or {}).get("it") or {}
            if lic.get("License") != "CC0" or lic.get("ClosedData") or not url.startswith("https://www.autobrennero.it/") or not (35 < g.get("Latitude", 0) < 48):
                continue
            verso = "verso Brennero" if "BRENNERO" in d.get("BaseText", "").upper() else "verso Modena" if "MODENA" in d.get("BaseText", "").upper() else ""
            kmt = ((x.get("Mapping") or {}).get("a22") or {}).get("km", "")
            v.append([d.get("Title") or x["Shortname"], kmt, verso, round(g["Latitude"], 5), round(g["Longitude"], 5), url])
        if not v:
            raise ValueError("nessuna telecamera")
    except Exception as e:
        errore = f"{type(e).__name__}: {e}"[:160]
        print(f"::warning::Telecamere non aggiornate: {errore}")
        try:
            b = dal_sito("telecamere.json")
            v = json.loads(b)["t"] if b else []
        except Exception:
            v = []
    (out / "telecamere.json").write_text(json.dumps({"t": v, "errore": errore}, ensure_ascii=False, separators=(",", ":")), "utf-8")
    print(f"Telecamere: {len(v)}")
