"""Endpunkte fürs Vorausfüllen von Bewerbungsformularen (/api/bewerbungen/{bid}/formular...). Abgeschickt wird nie."""
from __future__ import annotations

from typing import Any, Callable, Dict, Optional, TypeVar

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from . import formular, formular_fenster, pipeline
from .jobs import starten as _job

router = APIRouter(prefix="/api/bewerbungen/{bid}/formular")
T = TypeVar("T")


def _pruefen(bid: str, fn: Callable[[], T]) -> T:
    try:
        pipeline.ordner(bid)
        return fn()
    except FileNotFoundError:
        raise HTTPException(404, "Diese Bewerbung gibt es nicht.")
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.get("")
def stand(bid: str) -> Dict[str, Any]:
    return _pruefen(bid, lambda: formular.stand(bid))


class AusfuellenAnfrage(BaseModel):
    speicher: bool = False  # gemerkte Antworten nehmen, Claude nur bei geändertem Formular


@router.post("")
def ausfuellen(bid: str, a: Optional[AusfuellenAnfrage] = None) -> Dict[str, str]:
    speicher = bool(a and a.speicher)
    return _pruefen(bid, lambda: {"job": _job(lambda fp: formular.ausfuellen(bid, fp, speicher=speicher))})


@router.post("/fenster")
def fenster(bid: str) -> Dict[str, str]:
    """Formular in einem eigenen Chromium-Fenster öffnen und ausfüllen (oder das dort offene neu ausfüllen)."""
    return _pruefen(bid, lambda: {"job": _job(lambda fp: formular_fenster.oeffnen(bid, fp))})
