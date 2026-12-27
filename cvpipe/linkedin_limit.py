"""LinkedIn-Wochenlimit für Einladungen: ein Schalter, den der Bewerber selbst setzt.

LinkedIn nennt keine feste Zahl und rechnet über ein rollierendes Fenster von 7 Tagen. Die App zählt bewusst nicht
mit, weil auch außerhalb des Tools vernetzt wird. Solange der Schalter „Limit erreicht“ an ist (eine Woche ab dem
Einschalten oder bis er wieder aus ist), stellt der Ablauf keine neuen LinkedIn-Einladungen als Aufgabe, recherchiert
keine neuen Personen und wartet bei „erst LinkedIn-Anfrage“ und „initiativ“ nicht auf einen Kontakt, sondern bewirbt
sofort. Nachrichten an schon vernetzte Personen gehen weiter."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, Optional

from . import suchprofil

FENSTER = timedelta(days=7)


def _pfad():
    return suchprofil.SUCHE / "linkedin.json"


def _lesen() -> Dict[str, Any]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}


def stand(jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    jetzt = jetzt or datetime.now()
    try:
        bis = datetime.fromisoformat(str(_lesen().get("pause_bis") or ""))
    except ValueError:
        bis = None
    pause = bool(bis and bis > jetzt)
    return {"pause": pause, "frei_ab": bis.isoformat(timespec="minutes") if pause else None}


def pausiert(jetzt: Optional[datetime] = None) -> bool:
    return bool(stand(jetzt)["pause"])


def schalten(an: bool, jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    """an pausiert eine Woche ab jetzt (LinkedIn sperrt in der Regel so lange), aus gibt sofort wieder frei."""
    jetzt = jetzt or datetime.now()
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"pause_bis": (jetzt + FENSTER).isoformat(timespec="minutes") if an else ""}), encoding="utf-8")
    return stand(jetzt)
