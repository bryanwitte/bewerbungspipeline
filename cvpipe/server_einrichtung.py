"""Endpunkte fürs Einrichten (/api/einrichtung)."""
from __future__ import annotations

from typing import Any, Callable, Dict, List, TypeVar

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from . import einrichtung, motivation
from .jobs import starten as _job

router = APIRouter(prefix="/api/einrichtung")
T = TypeVar("T")


class MotivationAnfrage(BaseModel):
    motivation: List[einrichtung.Motiv] = Field(max_length=10)


@router.get("")
def stand() -> Dict[str, Any]:
    return einrichtung.stand()


@router.get("/person")
def person() -> Dict[str, Any]:
    return {**einrichtung.stammdaten(), "motivation": einrichtung.motivation()}


@router.put("/person")
def person_speichern(a: Dict[str, Any]) -> Dict[str, Any]:
    try:
        einrichtung.stammdaten_speichern(einrichtung.Stammdaten(**a))
    except ValidationError as e:  # eigene Meldungen verständlich weitergeben statt der Liste von FastAPI
        raise HTTPException(400, e.errors()[0]["msg"].removeprefix("Value error, "))
    return einrichtung.stand()


@router.put("/motivation")
def motivation_speichern(a: MotivationAnfrage) -> Dict[str, Any]:
    einrichtung.motivation_speichern(a.motivation)
    return einrichtung.stand()


@router.put("/rundgang")
def rundgang() -> Dict[str, Any]:
    einrichtung.rundgang_gemacht()
    return einrichtung.stand()


@router.get("/foto")
def foto() -> FileResponse:
    p = einrichtung.foto_pfad()
    if not p.is_file():
        raise HTTPException(404, "Noch kein Foto")
    return FileResponse(p, headers={"Cache-Control": "no-store"})


@router.post("/foto")
async def foto_speichern(datei: UploadFile = File(...)) -> Dict[str, Any]:
    inhalt = await datei.read(einrichtung.FOTO_MAX_BYTES + 1)
    try:
        await run_in_threadpool(einrichtung.foto_speichern, inhalt)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return await run_in_threadpool(einrichtung.stand)


# ------------------------------------------------------------------ Motivationsinterview

class Antwort(BaseModel):
    antwort: str = ""
    ueberspringen: bool = False


def _pruefen(fn: Callable[[], T]) -> T:
    try:
        return fn()
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("/motivation/interview")
def interview_laden() -> Dict[str, Any]:
    return _pruefen(motivation.laden)


@router.post("/motivation/interview/antwort")
def interview_antwort(a: Antwort) -> Dict[str, str]:
    if not a.ueberspringen and not a.antwort.strip():
        raise HTTPException(400, "Leere Antwort.")
    return {"job": _job(lambda fp: motivation.antworten(a.antwort, a.ueberspringen, fp))}


@router.post("/motivation/interview/auswerten")
def interview_auswerten() -> Dict[str, str]:
    if not any(v.get("antwort") for v in _pruefen(motivation.laden)["verlauf"]):
        raise HTTPException(400, "Noch keine Antworten zum Auswerten.")
    return {"job": _job(lambda fp: motivation.auswerten(fp))}


@router.post("/motivation/interview/uebernehmen")
def interview_uebernehmen() -> Dict[str, Any]:
    _pruefen(motivation.uebernehmen)
    return einrichtung.stand()


@router.post("/motivation/interview/neu")
def interview_neu() -> Dict[str, Any]:
    return _pruefen(motivation.neu_starten)
