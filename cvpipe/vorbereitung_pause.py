"""Pause-Schalter für die Vorbereitung im Hintergrund.

Solange die Pause an ist, startet nichts von selbst: kein Nachholen beim Laden von Heute, kein automatisches
Vorausfüllen von Formularen. Läufe, die beim Einschalten schon laufen (Nachholen, Warteschlange), halten nach dem
aktuellen Schritt an. Was der Bewerber danach selbst per Knopf startet, läuft trotzdem. Der Schalter liegt in
suche/vorbereitung.json und übersteht einen Neustart des Servers."""
from __future__ import annotations

import json
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Set

from . import suchprofil

GRUND = "Vorbereitung pausiert"
_SPERRE = threading.Lock()
_BEOBACHTET: Set[threading.Event] = set()


def _pfad() -> Path:
    return suchprofil.SUCHE / "vorbereitung.json"


def _lesen() -> Dict[str, Any]:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError, OSError):
        return {}
    return d if isinstance(d, dict) else {}


def stand() -> Dict[str, Any]:
    seit = str(_lesen().get("pausiert_seit") or "")
    return {"pause": bool(seit), "seit": seit or None}


def pausiert() -> bool:
    return bool(stand()["pause"])


def schalten(an: bool, jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    """an pausiert bis auf Weiteres und hält laufende Läufe nach dem aktuellen Schritt an, aus gibt sofort frei."""
    seit = (jetzt or datetime.now()).isoformat(timespec="minutes") if an else ""
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"pausiert_seit": seit}), encoding="utf-8")
    if an:
        with _SPERRE:
            for stopp in _BEOBACHTET:
                stopp.set()
    return stand()


@contextmanager
def beobachtet(stopp: threading.Event) -> Iterator[threading.Event]:
    """Meldet einen Lauf an: wird die Pause eingeschaltet, solange er läuft, wird sein stopp gesetzt."""
    with _SPERRE:
        _BEOBACHTET.add(stopp)
    try:
        yield stopp
    finally:
        with _SPERRE:
            _BEOBACHTET.discard(stopp)


def hat_angehalten(stopp: threading.Event) -> bool:
    """Wurde dieser Lauf durch die Pause gestoppt (und nicht durch ein Limit)?"""
    return stopp.is_set() and pausiert()
