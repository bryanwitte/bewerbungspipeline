"""Formulare von selbst vorausfüllen, sobald eine Bewerbung zum Abschicken bereit ist (Einstellung
`formular.automatisch`). Ein Hintergrund-Thread arbeitet die vorgemerkten Bewerbungen nacheinander ab; jede wird
höchstens einmal von selbst versucht, ein Fehler landet im Formular-Stand und „Nochmal“ liegt beim Bewerber."""
from __future__ import annotations

import queue
import threading
from typing import Iterable, Set

from . import db, formular, pipeline, vorbereitung_pause

_SCHLANGE: "queue.Queue[str]" = queue.Queue()
_VORGEMERKT: Set[str] = set()
_SPERRE = threading.Lock()
_ARBEITER: dict = {"thread": None}


def an() -> bool:
    return bool(db.einstellung("formular.automatisch"))


def _geeignet(bid: str) -> bool:
    try:
        m = pipeline.meta(bid)
    except (FileNotFoundError, OSError, ValueError):
        return False
    status = (m.get("formular_stand") or {}).get("status")
    liegengeblieben = status in ("wartet", "laeuft")  # Server wurde mitten im Ausfüllen beendet: nochmal
    if (status and not liegengeblieben) or m.get("mail") or not m.get("datei"):
        return False
    url = formular.ziel_url(m)
    return bool(url) and "linkedin.com" not in url and (pipeline.ordner(bid) / f"{m['datei']}.pdf").exists()


def vormerken(bids: Iterable[str]) -> int:
    """Merkt Bewerbungen fürs Vorausfüllen vor (nur ohne bisherigen Versuch). Gibt die Zahl neuer Einträge zurück."""
    if not an() or vorbereitung_pause.pausiert():
        return 0
    neu = 0
    with _SPERRE:
        for bid in bids:
            if bid in _VORGEMERKT or not _geeignet(bid):
                continue
            _VORGEMERKT.add(bid)
            formular._stand_speichern(bid, {"status": "wartet"})
            _SCHLANGE.put(bid)
            neu += 1
        if neu and (_ARBEITER["thread"] is None or not _ARBEITER["thread"].is_alive()):
            _ARBEITER["thread"] = threading.Thread(target=_arbeiten, name="formular-auto", daemon=True)
            _ARBEITER["thread"].start()
    return neu


def _arbeiten() -> None:
    while True:
        try:
            bid = _SCHLANGE.get(timeout=60)
        except queue.Empty:
            return
        if vorbereitung_pause.pausiert():  # bleibt auf „wartet“ und wird nach der Pause neu vorgemerkt
            with _SPERRE:
                _VORGEMERKT.discard(bid)
            continue
        try:
            formular._stand_speichern(bid, {"status": "laeuft"})
            formular.ausfuellen(bid)
        except Exception as e:  # noqa: BLE001 – ein Formular darf die anderen nicht aufhalten
            try:
                formular._stand_speichern(bid, {"status": "fehler", "hinweis": str(e)[:300]})
            except (FileNotFoundError, OSError):
                pass
        finally:
            with _SPERRE:
                _VORGEMERKT.discard(bid)
