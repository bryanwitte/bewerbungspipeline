"""Endpunkte für den Ablauf je Firma (/api/ablauf/...) und die Sperrliste. Reiter „Heute“ in der Oberfläche."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional, TypeVar

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import ablauf, ablauf_lauf, formular_auto, linkedin_limit, sperrliste, topfirmen, vorbereitung_pause, warteschlange
from .jobs import starten as _job

router = APIRouter(prefix="/api/ablauf")
T = TypeVar("T")


class StartAnfrage(BaseModel):
    firma: str
    treffer_id: Optional[str] = None
    bewerbung_id: Optional[str] = None
    weg: Optional[str] = None


class FirmaAnfrage(BaseModel):
    firma: str
    weg: str = ""
    grund: str = ""


class TopAnfrage(BaseModel):
    name: str
    top: bool


class LinkedInAnfrage(BaseModel):
    pause: bool


class SperrAnfrage(BaseModel):
    name: str
    grund: str = ""


def _pruefen(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except KeyError:
        raise HTTPException(404, "Diese Firma hat keinen Ablauf.")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("")
def uebersicht() -> Dict[str, Any]:
    d = _pruefen(ablauf.uebersicht)
    bereit = [s["bewerbung"] for f in d.get("firmen", []) for s in f.get("schritte", [])
              if s.get("art") == "bewerbung_abschicken" and s.get("bewerbung")]
    formular_auto.vormerken(bereit)
    # Das Nachholen lässt Firmen mit Fehler liegen. Nur starten, wenn es wirklich etwas tun kann, sonst endet jeder
    # Lauf sofort, Heute lädt neu und startet den nächsten (Endlosschleife).
    offen = [f for f in d.get("firmen", []) if not f.get("fehler") and any(s["auto"] for s in f.get("schritte", []))]
    if offen and not warteschlange.LAEUFT.is_set():  # die Warteschlange bereitet selbst vor
        ohne_ki = any(s["auto"] and s["art"] in ablauf_lauf.OHNE_KI for f in offen for s in f.get("schritte", [])[:1])
        ablauf_lauf.automatisch_starten(_job, ohne_ki_offen=ohne_ki)
    return {**d, "vorbereitung": ablauf_lauf.status()}


@router.post("/start")
def start(a: StartAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: ablauf.starten(a.firma, a.treffer_id, a.bewerbung_id, a.weg))


@router.put("/weg")
def weg(a: FirmaAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: ablauf.weg_setzen(a.firma, a.weg))


@router.put("/top")
def top(a: TopAnfrage) -> Dict[str, Any]:
    """Topfirma an oder aus, über den Namen: geht auch, bevor die Firma einen Ablauf hat."""
    return {"topfirmen": _pruefen(lambda: topfirmen.setzen(a.name, a.top))}


@router.post("/beenden")
def beenden(a: FirmaAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: ablauf.beenden(a.firma, a.grund))


@router.post("/fortsetzen")
def fortsetzen(a: FirmaAnfrage) -> Dict[str, Any]:
    return _pruefen(lambda: ablauf.fortsetzen(a.firma))


@router.post("/vorbereiten")
def vorbereiten(a: Optional[FirmaAnfrage] = None) -> Dict[str, str]:
    nur = a.firma if a and a.firma else None
    if nur and nur not in ablauf.laden()["firmen"]:
        raise HTTPException(404, "Diese Firma hat keinen Ablauf.")
    if ablauf_lauf.LAEUFT.is_set():
        raise HTTPException(409, "Es wird schon vorbereitet.")
    return {"job": _job(lambda fp: ablauf_lauf.vorbereiten(fp, nur), "vorbereiten")}


@router.put("/linkedin")
def linkedin(a: LinkedInAnfrage) -> Dict[str, Any]:
    """Schalter „LinkedIn-Limit erreicht“: pausiert neue Einladungen eine Woche, die Bewerbungen laufen weiter."""
    return linkedin_limit.schalten(a.pause)


@router.put("/pause")
def pause(a: LinkedInAnfrage) -> Dict[str, Any]:
    """Schalter „Vorbereitung pausieren“: nichts startet mehr von selbst, laufende Läufe halten nach dem Schritt an."""
    vorbereitung_pause.schalten(a.pause)
    return ablauf_lauf.status()


@router.post("/sperren")
def sperren(a: SperrAnfrage) -> Dict[str, Any]:
    return {"gesperrt": _pruefen(lambda: sperrliste.sperren(a.name, a.grund))}


@router.post("/entsperren")
def entsperren(a: SperrAnfrage) -> Dict[str, Any]:
    return {"gesperrt": _pruefen(lambda: sperrliste.entsperren(a.name))}
