"""Noch nicht verschickte LinkedIn-Notizen nach den aktuellen Regeln neu schreiben, ohne neue Recherche: genommen wird,
was zur Person schon gesammelt ist. Bricht ein Limit den Lauf ab (Claude und Codex erschöpft), wartet er bis zum
Reset und macht dort weiter. Fertige Notizen tragen den Regelstand und werden nicht doppelt geschrieben."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Tuple

from . import kontakte, llm, prompts_kontakte

Fortschritt = Callable[[str], None]
WARTEN_S = 15 * 60          # nach einem Limit so lange warten, dann neu versuchen
MAX_WARTEN_S = 24 * 3600    # danach aufgeben
LAEUFT = threading.Event()


def offen() -> List[Tuple[str, str, str]]:
    """(Firma-ID, Kontakt-ID, Name) aller vorgeschlagenen Kontakte mit Notiz nach älteren Regeln."""
    out = []
    for fid, f in kontakte.laden().items():
        for k in f.get("kontakte") or []:
            n = k.get("nachrichten") or {}
            if k.get("status") == "vorgeschlagen" and n.get("notiz") and n.get("regeln") != prompts_kontakte.NOTIZ_REGELN:
                out.append((fid, k["id"], f"{k.get('name', '')} ({f.get('name', fid)})"))
    return out


def _warten(fp: Fortschritt, grund: str, seit: float) -> bool:
    if time.time() - seit > MAX_WARTEN_S:
        return False
    fp(f"Limit erreicht ({grund}). Neuer Versuch in {WARTEN_S // 60} Minuten.")
    time.sleep(WARTEN_S)
    return True


def neu_schreiben(fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    if LAEUFT.is_set():
        raise ValueError("Die Notizen werden schon neu geschrieben.")
    LAEUFT.set()
    zaehler = {"neu": 0, "fehler": 0, "uebrig": 0}
    try:
        liste = offen()
        fp(f"{len(liste)} Notizen werden neu geschrieben.")
        limit_seit = 0.0
        i = 0
        while i < len(liste):
            fid, kid, name = liste[i]
            try:
                kontakte.nachrichten(fid, kid, lambda t: fp(f"{i + 1}/{len(liste)} {t}"))
                zaehler["neu"] += 1
                limit_seit = 0.0
            except llm.LimitErreicht as e:
                limit_seit = limit_seit or time.time()
                if _warten(fp, e.grund, limit_seit):
                    continue  # derselbe Kontakt noch einmal
                break
            except (ValueError, KeyError, llm.LLMFehler) as e:  # gesperrt, weg oder einzelne Antwort kaputt
                zaehler["fehler"] += 1
                fp(f"{name}: {str(e)[:160]}")
            i += 1
        zaehler["uebrig"] = len(offen())
    finally:
        LAEUFT.clear()
    fp(f"Fertig: {zaehler['neu']} neu geschrieben, {zaehler['fehler']} Fehler, {zaehler['uebrig']} offen.")
    return zaehler
