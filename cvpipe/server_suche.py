"""Endpunkte der Stellensuche (/api/suche/...). Eigene Datei, damit server.py überschaubar bleibt."""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, TypeVar

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from . import (einrichtung, bewertung, emaildienst, firmen, firmenprofile, geschmack, initiativ, kaltmail, kontakte, suchprofil,
               treffer)
from .jobs import starten as _job

router = APIRouter(prefix="/api/suche")
T = TypeVar("T")


class ProfilYaml(BaseModel):
    text: str


class Antwort(BaseModel):
    antwort: str = ""
    ueberspringen: bool = False


class Korrektur(BaseModel):
    index: int
    antwort: str


def _pruefen(fn: Callable[[], T]) -> T:
    """Fachliche Fehler (ValueError) als 400 mit lesbarer Meldung an die Oberfläche geben."""
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/profil")
def profil() -> Dict[str, Any]:
    text = suchprofil.profil_yaml()
    try:
        return {"profil": suchprofil.profil(), "yaml": text, "fehler": None}
    except ValueError as e:  # kaputtes YAML trotzdem anzeigen, damit es repariert werden kann
        return {"profil": None, "yaml": text, "fehler": str(e)}


@router.put("/profil")
def profil_speichern(a: ProfilYaml) -> Dict[str, Any]:
    p = _pruefen(lambda: suchprofil.profil_yaml_speichern(a.text))
    return {"profil": p, "yaml": suchprofil.profil_yaml(), "fehler": None}


@router.get("/interview")
def interview_laden() -> Dict[str, Any]:
    return _pruefen(suchprofil.interview_laden)


@router.post("/interview/antwort")
def interview_antwort(a: Antwort) -> Dict[str, str]:
    if not a.ueberspringen and not a.antwort.strip():
        raise HTTPException(400, "Leere Antwort.")
    return {"job": _job(lambda fp: suchprofil.antworten(a.antwort, a.ueberspringen, fp))}


@router.post("/interview/korrektur")
def interview_korrektur(a: Korrektur) -> Dict[str, Any]:
    return _pruefen(lambda: suchprofil.frage_aendern(a.index, a.antwort))


@router.post("/interview/auswerten")
def interview_auswerten() -> Dict[str, str]:
    s = _pruefen(suchprofil.interview_laden)
    if not any(v.get("antwort") for v in s["verlauf"]):
        raise HTTPException(400, "Noch keine Antworten zum Auswerten.")
    return {"job": _job(lambda fp: suchprofil.auswerten(fp))}


@router.post("/interview/uebernehmen")
def interview_uebernehmen() -> Dict[str, Any]:
    p = _pruefen(suchprofil.vorschlag_uebernehmen)
    return {"profil": p, "yaml": suchprofil.profil_yaml(), "fehler": None}


@router.post("/interview/neu")
def interview_neu() -> Dict[str, Any]:
    return _pruefen(suchprofil.neu_starten)


# ------------------------------------------------------------------ Treffer und Firmen (Phase 2, ohne KI)

class Lauf(BaseModel):
    kategorie: str
    wunsch: str = ""  # Anpassung nur für diese Bewertung


class StatusAnfrage(BaseModel):
    id: str
    status: str


class FirmaAnfrage(BaseModel):
    name: str
    url: str


@router.post("/lauf")
def lauf_starten(a: Lauf) -> Dict[str, str]:
    p = _pruefen(suchprofil.profil)
    if not p or not any(k["id"] == a.kategorie for k in p["kategorien"]):
        raise HTTPException(400, "Kategorie nicht im Suchprofil.")
    return {"job": _job(lambda fp: treffer.suchlauf(a.kategorie, fp))}


class FindenAnfrage(BaseModel):
    kategorie: str
    bewerten: bool = True
    firmen: bool = False  # zusätzlich Firmen für Initiativbewerbungen suchen (Websuche)
    wunsch: str = ""      # Anpassung nur für diese Suche, z. B. „nur Seed-Startups“
    orte: List[str] = []  # nur für diese Suche statt der Orte im Profil, z. B. ["Aachen"]


@router.post("/finden")
def finden(a: FindenAnfrage) -> Dict[str, str]:
    """Schritt 2: suchen (ohne KI) und neue Treffer gleich bewerten lassen."""
    _pruefen(lambda: bewertung._kategorie(a.kategorie))
    if len(a.wunsch) > 500:
        raise HTTPException(400, "Der Wunsch ist zu lang (höchstens 500 Zeichen).")
    return {"job": _job(lambda fp: bewertung.finden(a.kategorie, fp, a.bewerten, a.firmen, a.wunsch, a.orte))}


@router.get("/treffer")
def treffer_liste(kategorie: Optional[str] = None, status: Optional[str] = None) -> Dict[str, Any]:
    def lesen() -> Dict[str, Any]:
        liste = treffer.liste(kategorie, status)
        return {"treffer": liste, "laeufe": treffer.laeufe()[:10], "gruende": treffer.GRUENDE,
                "standorte": {t.get("ort") or "": treffer.standorte(t.get("ort") or "") for t in liste}}
    return _pruefen(lesen)


@router.put("/treffer/status")
def treffer_status(a: StatusAnfrage) -> Dict[str, Any]:
    try:
        return _pruefen(lambda: treffer.status_setzen(a.id, a.status))
    except KeyError:
        raise HTTPException(404, "Treffer nicht gefunden.")


@router.get("/firmen")
def firmen_liste() -> List[Dict[str, Any]]:
    return _pruefen(firmen.liste)


@router.post("/firmen")
def firma_hinzufuegen(a: FirmaAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: firmen.hinzufuegen(a.name, a.url))


@router.delete("/firmen/{fid}")
def firma_entfernen(fid: str) -> Dict[str, bool]:
    try:
        _pruefen(lambda: firmen.entfernen(fid))
    except KeyError:
        raise HTTPException(404, "Firma nicht gefunden.")
    return {"ok": True}


# ------------------------------------------------------------------ Bewertung, Urteile, Bewerbung (Phase 3)

class UrteilAnfrage(BaseModel):
    id: str
    urteil: str = ""
    grund: str = ""


class TrefferAnfrage(BaseModel):
    id: str
    firma: Optional[str] = None     # optional: Kontakt als Lead mitgeben
    kontakt: Optional[str] = None


@router.post("/bewerten")
def bewerten(a: Lauf) -> Dict[str, str]:
    _pruefen(lambda: bewertung._kategorie(a.kategorie))
    return {"job": _job(lambda fp: bewertung.bewerten(a.kategorie, fp, a.wunsch[:500]))}


@router.put("/treffer/urteil")
def treffer_urteil(a: UrteilAnfrage) -> Dict[str, Any]:
    try:
        return _pruefen(lambda: treffer.urteil_setzen(a.id, a.urteil, a.grund))
    except KeyError:
        raise HTTPException(404, "Treffer nicht gefunden.")


@router.post("/treffer/bewerbung", dependencies=[Depends(einrichtung.bereit)])
def treffer_bewerbung(a: TrefferAnfrage) -> Dict[str, str]:
    try:
        treffer.finden(a.id)
    except KeyError:
        raise HTTPException(404, "Treffer nicht gefunden.")
    paar = (a.firma, a.kontakt) if a.firma and a.kontakt else None
    if paar:
        _kontakt_da(*paar)
    return {"job": _job(lambda fp: bewertung.bewerbung_erstellen(a.id, fp, kontakt=paar))}


# ------------------------------------------------------------------ Geschmack und Entdecken (Phase 4)

@router.get("/geschmack")
def geschmack_laden() -> Dict[str, Any]:
    return {"geschmack": geschmack.laden(), "faellig": geschmack.faellig(), "urteile": len(geschmack._urteile())}


@router.post("/geschmack")
def geschmack_aktualisieren() -> Dict[str, str]:
    if not geschmack._urteile():
        raise HTTPException(400, "Noch keine Stellen gemerkt oder aussortiert.")
    return {"job": _job(lambda fp: geschmack.aktualisieren(fp))}


# ------------------------------------------------------------------ Kontakte und Nachrichten (Phase 5)

class RechercheAnfrage(BaseModel):
    firma: str
    treffer_id: Optional[str] = None


class KontaktAnfrage(BaseModel):
    email: str = ""
    firma: str
    kontakt: str
    status: str = ""
    notiz: str = ""
    aktion: str = ""
    anders: bool = False


class SchluesselAnfrage(BaseModel):
    schluessel: str


def _kontakt_da(fid: str, kid: str) -> None:
    try:
        kontakte._kontakt(fid, kid)
    except KeyError:
        raise HTTPException(404, "Kontakt nicht gefunden.")


@router.get("/kontakte")
def kontakte_liste() -> Dict[str, Any]:
    jetzt = datetime.now()
    alle = _pruefen(kontakte.laden)
    liste = [{**f, "kontakte": [{**k, "nachfassen": kontakte.nachfassen_faellig(k, jetzt)} for k in f["kontakte"]]}
             for f in sorted(alle.values(), key=lambda f: f.get("recherche") or "", reverse=True)]
    return {"firmen": liste, "status": list(kontakte.STATUS), "hunter": bool(emaildienst.schluessel()),
            "notiz_max": kontakte.notiz_max(), "kaltmail_max": kaltmail.max_woerter()}


@router.post("/kontakte/recherche")
def kontakte_recherche(a: RechercheAnfrage) -> Dict[str, str]:
    if not a.firma.strip():
        raise HTTPException(400, "Bitte eine Firma angeben.")
    if a.treffer_id:
        try:
            treffer.finden(a.treffer_id)
        except KeyError:
            raise HTTPException(404, "Treffer nicht gefunden.")
    return {"job": _job(lambda fp: kontakte.recherchieren(a.firma, fp, a.treffer_id))}


@router.put("/kontakte/status")
def kontakt_status(a: KontaktAnfrage) -> Dict[str, Any]:
    _kontakt_da(a.firma, a.kontakt)
    return _pruefen(lambda: kontakte.status_setzen(a.firma, a.kontakt, a.status, a.notiz))


@router.put("/kontakte/notiz")
def kontakt_notiz(a: KontaktAnfrage) -> Dict[str, Any]:
    _kontakt_da(a.firma, a.kontakt)
    return _pruefen(lambda: kontakte.notiz_setzen(a.firma, a.kontakt, a.notiz))


@router.post("/kontakte/notizen-neu")
def notizen_neu() -> Dict[str, str]:
    """Alle noch nicht verschickten Vernetzungsnotizen nach den aktuellen Regeln neu schreiben (ohne Recherche)."""
    from . import notizen_neu as neu  # noqa: PLC0415
    if neu.LAEUFT.is_set():
        raise HTTPException(409, "Die Notizen werden schon neu geschrieben.")
    return {"job": _job(neu.neu_schreiben, "notizen")}


@router.post("/kontakte/nachrichten")
def kontakt_nachrichten(a: KontaktAnfrage) -> Dict[str, str]:
    _kontakt_da(a.firma, a.kontakt)
    return {"job": _job(lambda fp: kontakte.nachrichten(a.firma, a.kontakt, fp, anders=a.anders))}


@router.put("/kontakte/adresse")
def kontakt_adresse(a: KontaktAnfrage) -> Dict[str, Any]:
    _kontakt_da(a.firma, a.kontakt)
    return _pruefen(lambda: kontakte.adresse_setzen(a.firma, a.kontakt, a.email))


@router.post("/kontakte/email")
def kontakt_email(a: KontaktAnfrage) -> Dict[str, Any]:
    _kontakt_da(a.firma, a.kontakt)
    aktion = {"suchen": kontakte.email_suchen, "pruefen": kontakte.email_pruefen}.get(a.aktion)
    if not aktion:
        raise HTTPException(400, "Unbekannte Aktion.")
    return _pruefen(lambda: aktion(a.firma, a.kontakt))


class KaltmailAnfrage(BaseModel):
    firma: str
    kontakt: str
    art: str = "coffee"
    erzwingen: bool = False


@router.post("/kontakte/person")
def kontakt_person(a: KontaktAnfrage) -> Dict[str, str]:
    _kontakt_da(a.firma, a.kontakt)
    return {"job": _job(lambda fp: kaltmail.recherchieren(a.firma, a.kontakt, fp))}


@router.post("/kontakte/kaltmail")
def kontakt_kaltmail(a: KaltmailAnfrage) -> Dict[str, str]:
    _kontakt_da(a.firma, a.kontakt)
    if a.art not in kaltmail.ARTEN:
        raise HTTPException(400, f"Unbekannte Art „{a.art}“.")
    return {"job": _job(lambda fp: kaltmail.entwerfen(a.firma, a.kontakt, a.art, fp, a.erzwingen))}


@router.post("/kontakte/kaltmail/nachfassen")
def kontakt_kaltmail_nachfassen(a: KontaktAnfrage) -> Dict[str, str]:
    _kontakt_da(a.firma, a.kontakt)
    return {"job": _job(lambda fp: kaltmail.nachfassen_entwerfen(a.firma, a.kontakt, fp))}


class OeffnenAnfrage(BaseModel):
    firma: str
    kontakt: str
    welche: str = "erst"


@router.post("/kontakte/kaltmail/oeffnen")
def kontakt_kaltmail_oeffnen(a: OeffnenAnfrage) -> Dict[str, Any]:
    _kontakt_da(a.firma, a.kontakt)
    return _pruefen(lambda: kaltmail.oeffnen(a.firma, a.kontakt, a.welche))


@router.get("/hunter")
def hunter_konto() -> Dict[str, Any]:
    if not emaildienst.schluessel():
        return {"schluessel": False}
    try:
        return {"schluessel": True, **emaildienst.konto()}
    except ValueError as e:
        return {"schluessel": True, "fehler": str(e)}


@router.put("/hunter")
def hunter_schluessel(a: SchluesselAnfrage) -> Dict[str, bool]:
    _pruefen(lambda: emaildienst.schluessel_setzen(a.schluessel))
    return {"schluessel": bool(emaildienst.schluessel())}


# ------------------------------------------------------------------ Firmenprofile, Initiativ, Bewerbung (Nachtrag 22.10.)

class FirmensucheAnfrage(BaseModel):
    name: str = ""
    beschreibung: str
    id: str = ""


@router.get("/firmenprofile")
def firmenprofile_liste() -> Dict[str, Any]:
    return {"profile": _pruefen(firmenprofile.laden), "fehlend": len(firmenprofile.fehlende())}


@router.post("/firmenprofile/ergaenzen")
def firmenprofile_ergaenzen() -> Dict[str, str]:
    return {"job": _job(lambda fp: firmenprofile.ergaenzen(fp))}


@router.put("/firmensuche")
def firmensuche_speichern(a: FirmensucheAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: suchprofil.firmensuche_setzen(a.name, a.beschreibung, a.id))


class InitiativAnfrage(BaseModel):
    kategorie: str
    treffer_id: Optional[str] = None  # „Ähnliche Firmen finden“: Firmen wie diese


@router.post("/initiativ")
def initiativ_suchen(a: InitiativAnfrage) -> Dict[str, str]:
    _pruefen(lambda: initiativ._firmensuche(a.kategorie))
    if a.treffer_id:
        try:
            treffer.finden(a.treffer_id)
        except KeyError:
            raise HTTPException(404, "Treffer nicht gefunden.")
    return {"job": _job(lambda fp: initiativ.suchen(a.kategorie, fp, a.treffer_id))}


@router.get("/bewerbung/{bid}")
def zur_bewerbung(bid: str) -> Dict[str, Any]:
    """Alles aus der Stellensuche zu einer Bewerbung (für den Reiter in der Bewerbungsansicht)."""
    try:
        return kontakte.fuer_bewerbung(bid)
    except (FileNotFoundError, KeyError, ValueError):
        raise HTTPException(404, "Bewerbung nicht gefunden.")
