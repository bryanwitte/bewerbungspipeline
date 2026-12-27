"""Lokale Web-Oberfläche (FastAPI). Start: python -m cvpipe"""
from __future__ import annotations

import platform
import subprocess
import threading
import webbrowser
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from pydantic import BaseModel, ValidationError

from . import (ablauf_lauf, anschreiben, db, diktat, dokumente, eckdaten, einrichtung, interview, jobs, llm, logos, mailentwurf, pdf,
               formular_fenster, pipeline, prompts, render, schutz, server_ablauf, server_einrichtung, server_formular, server_suche, statistik, suchprofil, vorschau, warteschlange)
from .jobs import JOBS
from .jobs import starten as _job

app = FastAPI(title="Lebenslauf-Pipeline")
app.add_middleware(schutz.LokalerSchutz)
app.include_router(server_suche.router)
app.include_router(server_ablauf.router)
app.include_router(server_formular.router)
app.include_router(server_einrichtung.router)
STATIC = Path(__file__).parent / "static"


@app.exception_handler(pipeline.BewerbungFehlt)
def bewerbung_fehlt(_: Request, __: Exception) -> JSONResponse:
    return JSONResponse({"detail": "Bewerbung nicht gefunden"}, status_code=404)


class NeuAnfrage(BaseModel):
    url: str = ""
    text: str = ""
    sprache: str = "auto"
    lead_art: str = "portal"
    lead_details: str = ""
    hinweise: str = ""
    anschreiben: bool = True
    art: str = "auto"
    typ: str = "auto"
    anrede: str = "auto"


class LeadAnfrage(BaseModel):
    art: str = "portal"
    details: str = ""
    hinweise: str = ""
    typ: Optional[str] = None
    anrede: Optional[str] = None
    verfuegbarkeit: Optional[str] = None


class AnschreibenAnfrage(BaseModel):
    art: str = "auto"


class MappeAnfrage(BaseModel):
    anlagen: List[str] = []
    mit_anschreiben: bool = True
    mit_lebenslauf: bool = True
    cv_version: Optional[int] = None           # None = aktuelle Version
    anschreiben_version: Optional[int] = None
    anlagenzeile: Optional[bool] = None        # None = wie im Anschreiben gespeichert


class StatusAnfrage(BaseModel):
    status: str
    notiz: str = ""


class AnmerkungenAnfrage(BaseModel):
    anmerkungen: List[Dict[str, Any]]


class AenderungenAnfrage(BaseModel):
    cv: str = ""
    anschreiben: str = ""
    email: str = ""


class GruppenAnfrage(BaseModel):
    gruppen: List[Dict[str, Any]]


class Kommentar(BaseModel):
    ziel: str = "allgemein"
    text: str


class FeedbackAnfrage(BaseModel):
    kommentare: List[Kommentar]


class EinordnungAnfrage(BaseModel):
    feedback_id: str
    einordnung: List[Dict[str, Any]]


class TextAnfrage(BaseModel):
    text: str


class StationAnfrage(BaseModel):
    yaml: str
    alte_id: Optional[str] = None


class StationObjAnfrage(BaseModel):
    obj: Dict[str, Any]
    alte_id: Optional[str] = None
    basis: Optional[Dict[str, Any]] = None  # Stand, auf dem ein Vorschlag beruht (Konfliktprüfung)


class AendernAnfrage(BaseModel):
    station: Dict[str, Any]
    anweisung: str


class ErgaenzenAnfrage(BaseModel):
    text: str
    station_id: Optional[str] = None


class InterviewStart(BaseModel):
    station_id: Optional[str] = None
    antwort: str = ""
    ueberspringen: bool = False


class EntwurfAnfrage(BaseModel):
    key: str
    text: str = ""


class InterviewAntwort(BaseModel):
    antwort: str = ""
    ueberspringen: bool = False


class InterviewKorrektur(BaseModel):
    index: int
    antwort: str


class KenntnisseAnfrage(BaseModel):
    kenntnisse: List[Dict[str, Any]]


@app.get("/")
def index() -> RedirectResponse:
    """Einstieg ist die neue Oberfläche. Der Browser behält dabei das #-Ziel, alte Links wie /#b/… landen also in /app/#b/…."""
    return RedirectResponse("/app/")


@app.get("/klassisch", response_class=HTMLResponse)
def klassisch() -> str:
    """Alte Oberfläche, solange sie noch gebraucht wird."""
    return (STATIC / "index.html").read_text(encoding="utf-8")


APP_MEDIEN = {".js": "text/javascript", ".css": "text/css", ".woff2": "font/woff2", ".woff": "font/woff", ".svg": "image/svg+xml",
              ".png": "image/png", ".html": "text/html"}


@app.get("/app")
def neue_oberflaeche_umleiten() -> RedirectResponse:
    return RedirectResponse("/app/")


@app.get("/app/{pfad:path}")
def neue_oberflaeche(pfad: str = "") -> FileResponse:
    """Neue Oberfläche (React, gebaut aus web/ nach static/app). Dateien unter assets/ tragen einen Hash im Namen."""
    wurzel = (STATIC / "app").resolve()
    p = (wurzel / (pfad or "index.html")).resolve()
    if not p.is_relative_to(wurzel) or p.suffix not in APP_MEDIEN or not p.is_file():
        if pfad and not pfad.startswith("assets/"):
            p = wurzel / "index.html"
        if not p.is_file():
            raise HTTPException(404, "Neue Oberfläche nicht gebaut (cd web && npm run build)")
    dauerhaft = p.parent.name == "assets"
    return FileResponse(p, media_type=APP_MEDIEN[p.suffix],
                        headers={"Cache-Control": "public, max-age=31536000, immutable" if dauerhaft else "no-cache"})


@app.get("/static/{name}")
def statisch(name: str) -> FileResponse:
    """Zusätzliche Scripte der Oberfläche (z. B. suche.js). Nur .js direkt aus static/."""
    p = STATIC / name
    if "/" in name or ".." in name or p.suffix != ".js" or not p.is_file():
        raise HTTPException(404, "Datei nicht gefunden")
    return FileResponse(p, media_type="text/javascript", headers={"Cache-Control": "no-cache"})


@app.get("/api/status")
def status() -> Dict[str, Any]:
    cfg = db.config()
    return {"claude": llm.pruefen(), "pdf": pdf.motor(), "modelle": {r: db.modell(r) for r in db.MODELL_STANDARD}, "max_seiten": cfg.get("max_seiten")}


@app.get("/api/jobs/{jid}")
def job(jid: str) -> Dict[str, Any]:
    if jid not in JOBS:
        raise HTTPException(404, "Job unbekannt")
    return JOBS[jid]


@app.get("/api/ki/anbieter")
def ki_anbieter() -> Dict[str, Any]:
    # Änderungen auch zwischen Tabs erkennen, ohne bei jedem Poll alle Bewerbungen einzulesen.
    stand = []
    for name in ("ablauf.json", "kontakte.json", "warteschlange.json"):
        try:
            stand.append(str((suchprofil.SUCHE / name).stat().st_mtime_ns))
        except FileNotFoundError:
            stand.append("")
    return {**llm.anbieterstatus(), "jobs": jobs.aktiv(), "firmen": ablauf_lauf.aktiv(), "stand": "/".join(stand)}


@app.get("/api/bewerbungen")
def bewerbungen() -> List[Dict[str, Any]]:
    return pipeline.liste()


@app.post("/api/bewerbungen", dependencies=[Depends(einrichtung.bereit)])
def neu(a: NeuAnfrage) -> Dict[str, str]:
    if not a.url.strip() and len(a.text.strip()) < 100:
        raise HTTPException(400, "Bitte einen Link oder den Text der Stellenanzeige angeben.")
    lead = {"art": a.lead_art, "details": a.lead_details.strip()}
    return {"job": _job(lambda fp: pipeline.neue_bewerbung(a.url.strip(), a.text, a.sprache, fp, lead=lead,
                                                         hinweise=a.hinweise.strip(), anschreiben=a.anschreiben, art=a.art,
                                                         stil={"typ": a.typ, "anrede": a.anrede}))}


@app.get("/api/lead-arten")
def lead_arten() -> Dict[str, str]:
    return prompts.LEAD_ARTEN


@app.get("/api/unternehmenstypen")
def unternehmenstypen() -> Dict[str, str]:
    return prompts.TYP_NAMEN


@app.put("/api/bewerbungen/{bid}/lead")
def lead(bid: str, a: LeadAnfrage) -> Dict[str, Any]:
    stil = {"typ": a.typ or "auto", "anrede": a.anrede or "auto"} if (a.typ or a.anrede) else None
    return pipeline.lead_aendern(bid, {"art": a.art, "details": a.details.strip()}, a.hinweise.strip(), stil,
                                 None if a.verfuegbarkeit is None else a.verfuegbarkeit[:200])


@app.post("/api/bewerbungen/{bid}/anschreiben")
def anschreiben_erstellen(bid: str, a: AnschreibenAnfrage) -> Dict[str, str]:
    pipeline.ordner(bid)
    return {"job": _job(lambda fp: anschreiben.erstellen(bid, a.art, fp))}


@app.post("/api/bewerbungen/{bid}/anschreiben/feedback")
def anschreiben_feedback(bid: str, a: FeedbackAnfrage) -> Dict[str, str]:
    kom = [k.model_dump() for k in a.kommentare]
    return {"job": _job(lambda fp: anschreiben.feedback(bid, kom, fp))}


@app.post("/api/bewerbungen/{bid}/mappe")
def mappe(bid: str, a: MappeAnfrage) -> Dict[str, str]:
    pipeline.ordner(bid)
    return {"job": _job(lambda fp: anschreiben.mappe_erstellen(bid, a.anlagen, a.mit_anschreiben, fp,
                                                             mit_lebenslauf=a.mit_lebenslauf, cv_version=a.cv_version,
                                                             anschreiben_version=a.anschreiben_version,
                                                             anlagenzeile=a.anlagenzeile))}


@app.put("/api/bewerbungen/{bid}/status")
def status_setzen(bid: str, a: StatusAnfrage) -> Dict[str, Any]:
    try:
        ergebnis = pipeline.status_setzen(bid, a.status, a.notiz)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if a.status == "abgeschickt":
        try:
            formular_fenster.lernen(bid)
        except Exception as e:  # noqa: BLE001 – Lernen darf das Abschicken nie verhindern
            print(f"  Formular-Antworten nicht gelernt ({bid}): {e}")
    return ergebnis


@app.delete("/api/bewerbungen/{bid}")
def bewerbung_loeschen(bid: str) -> Dict[str, bool]:
    try:
        pipeline.loeschen(bid)
    except FileNotFoundError:
        raise HTTPException(404, "Bewerbung nicht gefunden")
    return {"ok": True}


@app.put("/api/bewerbungen/{bid}/anmerkungen")
def anmerkungen(bid: str, a: AnmerkungenAnfrage) -> List[Dict[str, Any]]:
    return pipeline.anmerkungen_speichern(bid, a.anmerkungen)


@app.post("/api/bewerbungen/{bid}/aenderungen")
def aenderungen(bid: str, a: AenderungenAnfrage) -> Dict[str, str]:
    pipeline.ordner(bid)
    allgemein = a.model_dump()
    return {"job": _job(lambda fp: pipeline.aenderungen_anwenden(bid, allgemein, fp))}


@app.post("/api/bewerbungen/{bid}/pdf")
def pdf_wiederholen(bid: str) -> Dict[str, Any]:
    """PDF neu versuchen (z. B. nachdem Word-Automation in macOS erlaubt wurde)."""
    from . import anschreiben as ans
    pipeline.neu_rendern(bid)
    m = pipeline.meta(bid)
    o = pipeline.ordner(bid)
    av = m.get("anschreiben_version")
    if av and not (o / f"anschreiben_v{av}.pdf").exists() and (o / f"anschreiben_v{av}.docx").exists():
        try:
            pdf.erzeugen(o / f"anschreiben_v{av}.docx", o / f"anschreiben_v{av}.pdf")
        except Exception:  # noqa: BLE001
            pass
    return {"ok": not m.get("pdf_fehler"), "fehler": m.get("pdf_fehler", ""), "seiten": m.get("seiten")}


@app.get("/api/bewerbungen/{bid}/logo")
def bewerbung_logo(bid: str) -> FileResponse:
    """Firmenlogo als PNG (aus suche/cache/logos, beim ersten Mal von der Website geholt). 404, wenn es keins gibt."""
    try:
        p = logos.logo(bid)
    except FileNotFoundError:
        raise HTTPException(404, "Bewerbung nicht gefunden")
    if p is None:
        raise HTTPException(404, "Kein Logo gefunden")
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.get("/api/bewerbungen/{bid}/vorschau")
def vorschau_daten(bid: str, dok: str = "cv", version: Optional[int] = None) -> Dict[str, Any]:
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    if dok == "anschreiben":
        v = m.get("anschreiben_version")
        datei = o / f"anschreiben_v{v}.pdf" if v else None
    else:
        datei = o / f"v{version or m.get('version', 0)}.pdf"
    if not datei or not datei.exists():
        return {"pdf": None, "seiten": [], "fehler": m.get("pdf_fehler", ""), "motor": pdf.motor()}
    if not vorschau.verfuegbar():
        return {"pdf": datei.name, "seiten": [], "fehler": "", "motor": pdf.motor()}
    return {"pdf": datei.name, **vorschau.seiten(datei), "fehler": "", "motor": pdf.motor()}


@app.get("/vorschau/{bid}/{name}")
def vorschau_bild(bid: str, name: str) -> FileResponse:
    o = pipeline.ordner(bid) / "_vorschau"
    p = (o / name).resolve()
    if p.parent != o.resolve() or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "max-age=86400"})


@app.get("/api/gruppen")
def gruppen() -> Dict[str, Any]:
    return db.gruppen()


@app.put("/api/gruppen")
def gruppen_speichern(a: GruppenAnfrage) -> Dict[str, Any]:
    try:
        db.gruppen_speichern(a.gruppen)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return db.gruppen()


@app.get("/api/bewerbungen/{bid}")
def bewerbung(bid: str, version: Optional[int] = None) -> Dict[str, Any]:
    try:
        return pipeline.details(bid, version)
    except FileNotFoundError:
        raise HTTPException(404, "Bewerbung nicht gefunden")


class VersionAnfrage(BaseModel):
    version: int


@app.put("/api/bewerbungen/{bid}/version")
def version_waehlen(bid: str, a: VersionAnfrage) -> Dict[str, Any]:
    try:
        return pipeline.version_waehlen(bid, a.version)
    except FileNotFoundError:
        raise HTTPException(404, "Bewerbung nicht gefunden")
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/bewerbungen/{bid}/feedback")
def feedback(bid: str, a: FeedbackAnfrage) -> Dict[str, str]:
    kom = [k.model_dump() for k in a.kommentare]
    return {"job": _job(lambda fp: pipeline.feedback_anwenden(bid, kom, fp))}


@app.post("/api/bewerbungen/{bid}/einordnung")
def einordnung(bid: str, a: EinordnungAnfrage) -> Dict[str, Any]:
    try:
        return {"protokoll": pipeline.einordnung_bestaetigen(bid, a.feedback_id, a.einordnung)}
    except ValueError as e:
        raise HTTPException(400, str(e))


class FotoAnfrage(BaseModel):
    foto: Optional[bool] = None


@app.put("/api/bewerbungen/{bid}/foto")
def foto(bid: str, a: FotoAnfrage) -> Dict[str, Any]:
    def lauf(fp: Callable[[str], None]) -> str:
        pipeline.foto_setzen(bid, a.foto, fp)
        fp("Fertig.")
        return bid
    return {"job": _job(lauf)}


class WarteschlangeAnfrage(BaseModel):
    text: str = ""


class AbarbeitenAnfrage(BaseModel):
    anschreiben: Optional[str] = None   # auto = nur wenn die Anzeige eins verlangt · immer · nie; leer = aus den Einstellungen


@app.get("/api/warteschlange")
def ws_holen() -> Dict[str, Any]:
    return warteschlange.laden()


@app.post("/api/warteschlange")
def ws_hinzufuegen(a: WarteschlangeAnfrage) -> Dict[str, Any]:
    return warteschlange.hinzufuegen(a.text)


class EinzelAnfrage(BaseModel):
    url: str = ""
    text: str = ""
    sprache: str = "auto"
    lead_art: str = "portal"
    lead_details: str = ""
    hinweise: str = ""
    anschreiben: bool = True
    verfuegbarkeit: str = ""


@app.post("/api/warteschlange/einzeln")
def ws_einzeln(a: EinzelAnfrage) -> Dict[str, Any]:
    """Eine Stelle aus „Neue Bewerbung“ einreihen statt sofort zu erstellen (ohne KI)."""
    if a.lead_art not in prompts.LEAD_ARTEN:
        raise HTTPException(400, "Unbekannte Art des Kontakts.")
    try:
        return warteschlange.einzeln(a.url, a.text, {"art": a.lead_art, "details": a.lead_details}, a.hinweise, a.sprache,
                                     "immer" if a.anschreiben else "", a.verfuegbarkeit)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e


@app.post("/api/warteschlange/start", dependencies=[Depends(einrichtung.bereit)])
def ws_start(a: AbarbeitenAnfrage) -> Dict[str, str]:
    if warteschlange.LAEUFT.is_set():
        raise HTTPException(409, "Die Warteschlange läuft schon.")
    anschreiben = a.anschreiben or db.einstellung("warteschlange.anschreiben")
    if anschreiben not in ("auto", "immer", "nie"):
        raise HTTPException(400, "Anschreiben muss auto, immer oder nie sein.")
    return {"job": _job(lambda fp: warteschlange.abarbeiten(fp, anschreiben), "warteschlange")}


@app.delete("/api/warteschlange/{eid}")
def ws_entfernen(eid: str) -> Dict[str, bool]:
    warteschlange.entfernen(eid)
    return {"ok": True}


@app.post("/api/warteschlange/erneut")
def ws_alle_erneut() -> Dict[str, int]:
    return {"anzahl": warteschlange.alle_erneut()}


@app.post("/api/warteschlange/{eid}/erneut")
def ws_erneut(eid: str) -> Dict[str, bool]:
    warteschlange.erneut(eid)
    return {"ok": True}


@app.get("/api/statistik")
def statistik_holen() -> Dict[str, Any]:
    return statistik.berechnen()


class EinstellungenAnfrage(BaseModel):
    werte: Dict[str, Any]


@app.get("/api/einstellungen")
def einstellungen_holen() -> List[Dict[str, Any]]:
    return db.einstellungen()


@app.put("/api/einstellungen")
def einstellungen_aendern(a: EinstellungenAnfrage) -> List[Dict[str, Any]]:
    try:
        return db.einstellungen_speichern(a.werte)
    except ValueError as e:
        raise HTTPException(400, str(e))


class SpracheAnfrage(BaseModel):
    sprache: str


@app.put("/api/bewerbungen/{bid}/sprache")
def sprache(bid: str, a: SpracheAnfrage) -> Dict[str, Any]:
    pipeline.ordner(bid)
    return {"job": _job(lambda fp: (pipeline.sprache_wechseln(bid, a.sprache, fp), bid)[1])}


@app.post("/api/bewerbungen/{bid}/neu-erstellen")
def neu_erstellen(bid: str) -> Dict[str, str]:
    pipeline.ordner(bid)
    return {"job": _job(lambda fp: pipeline.neu_erstellen(bid, fp))}


@app.post("/api/bewerbungen/{bid}/neu-rendern")
def neu_rendern(bid: str) -> Dict[str, bool]:
    from . import anschreiben as ans
    pipeline.neu_rendern(bid)
    ans.neu_rendern(bid)  # z. B. geänderte Dokumenttitel in der Anlagenzeile
    return {"ok": True}


@app.post("/api/bewerbungen/{bid}/oeffnen")
def oeffnen(bid: str) -> Dict[str, bool]:
    o = pipeline.ordner(bid)
    cmd = {"Darwin": ["open"], "Windows": ["explorer"]}.get(platform.system(), ["xdg-open"])
    subprocess.Popen(cmd + [str(o)])
    return {"ok": True}


@app.post("/api/bewerbungen/{bid}/mail")
def mail_erstellen(bid: str) -> Dict[str, str]:
    """Mappe und Mail-Entwurf (.eml) aus der aktuellen Anschreiben-Version neu bauen, Empfänger bleibt."""
    pipeline.ordner(bid)
    return {"job": _job(lambda fp: mailentwurf.erstellen(bid, fp))}


@app.post("/api/bewerbungen/{bid}/mail/oeffnen")
def mail_oeffnen(bid: str) -> Dict[str, bool]:
    try:
        mailentwurf.oeffnen(bid)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/dateien/{bid}/{name}")
def datei(bid: str, name: str) -> FileResponse:
    o = pipeline.ordner(bid)
    p = (o / name).resolve()
    if p.parent != o or not p.exists():
        raise HTTPException(404)
    if p.suffix == ".pdf":
        return FileResponse(p, media_type="application/pdf", headers={"Cache-Control": "no-store"})
    return FileResponse(p, filename=p.name)


@app.get("/api/daten")
def daten() -> Dict[str, Any]:
    st = db.stationen()
    # abgeschlossenes + übernommenes Interview zählt als „gut erfasst“
    fertig = {i["station"] for i in interview.liste() if i.get("modus") == "station" and i.get("fertig") and i.get("uebernommen")}

    def vs(sid: str, s: Dict[str, Any]) -> Dict[str, Any]:
        v = db.vollstaendigkeit(s)
        if sid in fertig and v["stufe"] != "gut":
            v = {**v, "score": max(v["score"], 85), "stufe": "gut", "hinweis": "Interview abgeschlossen"}
        return v

    return {
        "person": db.PERSON.read_text(encoding="utf-8"),
        "stationen": [{"id": sid, "kategorie": s.get("kategorie"), "titel": (s.get("titel") or {}).get("de", sid),
                       "aktiv": s.get("aktiv", True), "start": s.get("start"), "ende": s.get("ende"),
                       "fakten": len(s.get("fakten") or []), "yaml": db.station_rohtext(sid), "obj": db.station_obj(sid),
                       "eckdaten": eckdaten.lesen(s), "fehlt": eckdaten.fehlt(s),
                       "lebenslauf": " · ".join(t for t in (render.untertitel(s, "de"), render.datum(s, "de")) if t),
                       "vollstaendigkeit": vs(sid, s)}
                      for sid, s in sorted(st.items(), key=lambda x: (x[1].get("kategorie") or "", -int((x[1].get("start") or "0").replace("-", "").ljust(6, "0")[:6])))],
    }


@app.put("/api/daten/stationen")
def station_speichern(a: StationAnfrage) -> Dict[str, str]:
    try:
        return {"id": db.station_speichern(a.yaml, a.alte_id)}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Nicht gespeichert: {e}")


@app.put("/api/daten/stationen/obj")
def station_obj_speichern(a: StationObjAnfrage) -> Dict[str, str]:
    if a.basis is not None and a.alte_id and a.alte_id in db.stationen():
        if db.station_obj(a.alte_id) != db._json_tauglich(a.basis):
            raise HTTPException(409, "Diese Station wurde inzwischen geändert (z. B. durch ein anderes Interview). "
                                     "Der Vorschlag beruht auf dem älteren Stand und würde diese Änderungen überschreiben.")
    try:
        return {"id": db.station_speichern_obj(a.obj, a.alte_id)}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"Nicht gespeichert: {e}")


@app.put("/api/daten/stationen/{sid}/eckdaten")
def station_eckdaten(sid: str, a: Dict[str, Any]) -> Dict[str, bool]:
    if sid not in db.stationen():
        raise HTTPException(404, "Station nicht gefunden")
    try:
        eckdaten.speichern(sid, eckdaten.Eckdaten(**a))
    except ValidationError as e:
        raise HTTPException(400, e.errors()[0]["msg"].removeprefix("Value error, "))
    return {"ok": True}


@app.post("/api/daten/stationen/aendern")
def station_aendern(a: AendernAnfrage) -> Dict[str, str]:
    if not a.anweisung.strip():
        raise HTTPException(400, "Bitte eine Anweisung eingeben.")
    return {"job": _job(lambda fp: pipeline.station_aendern(a.station, a.anweisung, fp))}


@app.put("/api/daten/person")
def person_speichern(a: TextAnfrage) -> Dict[str, bool]:
    import yaml
    try:
        yaml.safe_load(a.text)
    except yaml.YAMLError as e:
        raise HTTPException(400, f"Kein gültiges YAML: {e}")
    db.PERSON.write_text(a.text, encoding="utf-8")
    return {"ok": True}


@app.post("/api/daten/ergaenzen")
def ergaenzen(a: ErgaenzenAnfrage) -> Dict[str, str]:
    return {"job": _job(lambda fp: pipeline.station_ergaenzen(a.text, a.station_id, fp))}


@app.post("/api/daten/kenntnisse")
def kenntnisse(a: KenntnisseAnfrage) -> Dict[str, Any]:
    return {"hinzugefuegt": db.kenntnisse_hinzufuegen(a.kenntnisse)}


@app.get("/api/interviews")
def interviews() -> List[Dict[str, Any]]:
    return interview.liste()


@app.get("/api/interviews/fuer")
def interview_fuer(station: str, neu: bool = False) -> Dict[str, Any]:
    if station not in ("__entdecken", "__neu") and station not in db.stationen():
        raise HTTPException(404, "Station unbekannt")
    return interview.fuer(station, neu)


@app.post("/api/interviews")
def interview_starten(a: InterviewStart) -> Dict[str, str]:
    """Erst mit der ersten Antwort wird ein Interview angelegt."""
    sid = a.station_id
    if sid not in (None, "__entdecken", "__neu") and sid not in db.stationen():
        raise HTTPException(400, "Station unbekannt")
    return {"job": _job(lambda fp: interview.starten_mit_antwort(sid, a.antwort, a.ueberspringen, fp))}


@app.get("/api/interviews/entwuerfe")
def interview_entwuerfe() -> Dict[str, str]:
    return interview.entwuerfe()


@app.put("/api/interviews/entwurf")
def interview_entwurf(a: EntwurfAnfrage) -> Dict[str, bool]:
    interview.entwurf_setzen(a.key, a.text)
    return {"ok": True}


@app.delete("/api/interviews/{iid}")
def interview_loeschen(iid: str) -> Dict[str, bool]:
    _iv(iid)
    interview.loeschen(iid)
    return {"ok": True}


def _iv(iid: str) -> Dict[str, Any]:
    try:
        return interview.laden(iid)
    except FileNotFoundError:
        raise HTTPException(404, "Interview nicht gefunden")


@app.get("/api/interviews/{iid}")
def interview_laden(iid: str) -> Dict[str, Any]:
    return _iv(iid)


@app.post("/api/interviews/{iid}/antwort")
def interview_antwort(iid: str, a: InterviewAntwort) -> Dict[str, str]:
    _iv(iid)
    return {"job": _job(lambda fp: interview.antworten(iid, a.antwort, a.ueberspringen, fp))}


@app.post("/api/interviews/{iid}/korrektur")
def interview_korrektur(iid: str, a: InterviewKorrektur) -> Dict[str, Any]:
    _iv(iid)
    try:
        return interview.frage_aendern(iid, a.index, a.antwort)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/interviews/{iid}/auswerten")
def interview_auswerten(iid: str) -> Dict[str, str]:
    _iv(iid)
    return {"job": _job(lambda fp: interview.auswerten(iid, fp))}


@app.post("/api/interviews/{iid}/uebernommen")
def interview_uebernommen(iid: str) -> Dict[str, bool]:
    _iv(iid)
    interview.als_uebernommen(iid)
    return {"ok": True}


@app.get("/api/diktat")
def diktat_status() -> Dict[str, Any]:
    diktat.motor()
    return diktat.STATUS


@app.post("/api/diktat")
async def diktat_transkribieren(request: Request, rate: int = 16000, sprache: str = "de") -> Dict[str, Any]:
    if diktat.motor() != "whisper":
        raise HTTPException(400, "Whisper ist nicht verfügbar – es wird die Browser-Spracherkennung genutzt.")
    roh = await request.body()
    if len(roh) > 200_000_000:
        raise HTTPException(413, "Aufnahme zu lang.")
    try:
        return await run_in_threadpool(diktat.transkribieren, roh, rate, sprache)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(500, f"Transkription fehlgeschlagen: {e}")


class FaktAnfrage(BaseModel):
    station: str
    text: str
    index: int = -1


@app.get("/api/dokumente")
def dokumente_liste() -> List[Dict[str, Any]]:
    return dokumente.liste()


@app.post("/api/dokumente")
async def dokumente_hochladen(dateien: List[UploadFile] = File(...)) -> List[Dict[str, Any]]:
    out = []
    for d in dateien:
        try:
            did = dokumente.speichern(d.filename or "datei", await d.read())
        except ValueError as e:
            out.append({"dateiname": d.filename, "fehler": str(e)})
            continue
        out.append({"id": did, "dateiname": d.filename, "job": _job(lambda fp, did=did: dokumente.analysieren(did, fp))})
    return out


def _dok(did: str) -> Dict[str, Any]:
    try:
        return dokumente.details(did)
    except FileNotFoundError:
        raise HTTPException(404, "Dokument nicht gefunden")


@app.get("/api/dokumente/{did}")
def dokument(did: str) -> Dict[str, Any]:
    return _dok(did)


@app.put("/api/dokumente/{did}")
def dokument_aendern(did: str, werte: Dict[str, Any]) -> Dict[str, Any]:
    _dok(did)
    return dokumente.aktualisieren(did, werte)


@app.post("/api/dokumente/{did}/analysieren")
def dokument_analysieren(did: str) -> Dict[str, str]:
    _dok(did)
    return {"job": _job(lambda fp: dokumente.analysieren(did, fp))}


@app.post("/api/dokumente/{did}/fakt")
def dokument_fakt(did: str, a: FaktAnfrage) -> Dict[str, str]:
    _dok(did)
    try:
        info = db.station_patch(a.station, "fakt_hinzufuegen", None, None, a.text)
    except ValueError as e:
        raise HTTPException(400, str(e))
    if a.index >= 0:
        dokumente.fakt_erledigt(did, a.index)
    return {"info": info}


@app.delete("/api/dokumente/{did}")
def dokument_loeschen(did: str) -> Dict[str, bool]:
    _dok(did)
    dokumente.loeschen(did)
    return {"ok": True}


@app.get("/dokumente/{did}/original")
def dokument_original(did: str) -> FileResponse:
    _dok(did)
    p = dokumente.original(did)
    m = dokumente.meta(did)
    medien = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    if p.suffix in medien:
        return FileResponse(p, media_type=medien[p.suffix], headers={"Content-Disposition": f'inline; filename="{m["dateiname"]}"'})
    return FileResponse(p, filename=m["dateiname"])


@app.get("/api/nutzung")
def nutzung(tage: int = 7) -> Dict[str, Any]:
    eintraege = [
        {**e, "modell": "Auto (nicht protokolliert)"}
        if e.get("anbieter") == "codex" and e.get("modell") in ("CLI-Standardmodell", "Auto") else e
        for e in db.nutzung(tage)
    ]
    summen: Dict[str, Dict[str, Any]] = {}
    for e in eintraege:
        anbieter = e.get("anbieter", "claude")
        k = f"{anbieter}|{e.get('schritt')}|{e.get('modell')}"
        x = summen.setdefault(k, {"anbieter": anbieter, "schritt": e.get("schritt"), "modell": e.get("modell"),
                                  "aufrufe": 0, "neu": 0, "cache": 0, "aus": 0})
        x["aufrufe"] += 1
        for f in ("neu", "cache", "aus"):
            x[f] += int(e.get(f, 0))
    return {"summen": sorted(summen.values(), key=lambda x: -(x["neu"] + x["aus"])), "letzte": eintraege[-40:][::-1],
            "modelle": {r: db.modell(r) for r in db.MODELL_STANDARD}}


@app.get("/api/regeln")
def regeln_lesen(art: str = "cv") -> Dict[str, str]:
    return {"text": db.regeln(art)}


@app.put("/api/regeln")
def regeln_speichern(a: TextAnfrage, art: str = "cv") -> Dict[str, bool]:
    (db.REGELN_ANSCHREIBEN if art == "anschreiben" else db.REGELN).write_text(a.text, encoding="utf-8")
    return {"ok": True}


def starten(browser: bool = True) -> None:
    import uvicorn
    port = int(db.config().get("port", 8765))
    url = f"http://127.0.0.1:{port}"
    for meldung in db.migrieren():
        print("  Update:", meldung)
    print(f"\n  Lebenslauf-Pipeline läuft auf {url}  (Beenden: Strg+C)\n")
    if diktat.motor() == "whisper" and db.config().get("diktat", {}).get("vorladen", True):
        print("  Whisper-Spracherkennung wird im Hintergrund geladen (beim ersten Mal ~1,6 GB Download) …\n")
        diktat.vorladen()
    if browser:
        threading.Timer(1.2, lambda: webbrowser.open(url + "/app/")).start()
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
