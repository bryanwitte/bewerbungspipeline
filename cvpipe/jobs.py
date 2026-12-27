"""Hintergrund-Jobs mit Fortschritt für die Oberfläche (Claude-Aufrufe dauern oft eine Minute oder länger).

Die Oberfläche fragt den Stand über /api/jobs/{id} ab. Jobs liegen nur im Speicher und sind nach einem
Neustart weg; alles Wichtige speichern die Module selbst.
"""
from __future__ import annotations

import threading
import traceback
import uuid
from typing import Any, Callable, Dict

JOBS: Dict[str, Dict[str, Any]] = {}


def aktiv() -> list[Dict[str, Any]]:
    """Nur die letzte Meldung laufender Jobs, unabhängig vom auslösenden Tab."""
    return [{"id": jid, "art": job["art"], "text": (job["schritte"] or ["Startet …"])[-1].strip()}
            for jid, job in JOBS.copy().items() if job["status"] == "laeuft"]


def starten(fn: Callable[[Callable[[str], None]], Any], art: str = "auftrag") -> str:
    jid = uuid.uuid4().hex[:10]
    JOBS[jid] = {"art": art, "status": "laeuft", "schritte": [], "ergebnis": None, "fehler": None}

    def fp(s: str) -> None:
        JOBS[jid]["schritte"].append(s)

    def lauf() -> None:
        try:
            JOBS[jid]["ergebnis"] = fn(fp)
            JOBS[jid]["status"] = "fertig"
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            JOBS[jid]["status"] = "fehler"
            JOBS[jid]["fehler"] = str(e)

    threading.Thread(target=lauf, daemon=True).start()
    return jid
