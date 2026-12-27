"""Endpunkte fürs Einrichten (/api/einrichtung)."""
from __future__ import annotations

from typing import Any, Dict, List

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from . import einrichtung

router = APIRouter(prefix="/api/einrichtung")


class MotivationAnfrage(BaseModel):
    motivation: List[einrichtung.Motiv] = Field(max_length=10)


class UeberspringenAnfrage(BaseModel):
    punkt: str
    an: bool = True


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


@router.put("/ueberspringen")
def ueberspringen(a: UeberspringenAnfrage) -> Dict[str, Any]:
    try:
        einrichtung.ueberspringen(a.punkt, a.an)
    except ValueError as e:
        raise HTTPException(400, str(e))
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
