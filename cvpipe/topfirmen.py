"""Topfirmen: sehr begehrte Firmen, bei denen mehr Personen angeschrieben werden als sonst (ablauf, kontakte).
Gesucht werden dort Teamleads und Leute im Team; Head-of-Leute und Führung sind nur Reserve, sie antworten selten.
Ablage: suche/topfirmen.json, je Firma der Name. Verglichen wird ohne Rechtsform und ohne Zusätze in Klammern,
„NVIDIA (NVIDIA France)“ ist also „NVIDIA“. Eine Firma muss dafür noch keinen Ablauf haben."""
from __future__ import annotations

import json
import re
import threading
from functools import lru_cache
from typing import FrozenSet, List

from . import firmenprofile, suchprofil

SPERRE = threading.Lock()
RESERVE = {"fuehrung", "leitung"}  # bei Topfirmen erst, wenn sonst niemand mehr übrig ist
KLAMMER = re.compile(r"\s*\([^)]*\)")


def _pfad():
    return suchprofil.SUCHE / "topfirmen.json"


@lru_cache(maxsize=4096)  # die Übersicht vergleicht jede Firma mit jeder Topfirma
def schluessel(name: str) -> str:
    return firmenprofile.schluessel(KLAMMER.sub("", name or "") or name or "")


def liste() -> List[str]:
    try:
        daten = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/topfirmen.json ist beschädigt: {e}")
    if not isinstance(daten, dict) or not isinstance(daten.get("firmen", []), list):
        raise ValueError("suche/topfirmen.json hat das falsche Format, erwartet wird {\"firmen\": [\"Name\", ...]}")
    return [str(n) for n in daten.get("firmen") or [] if str(n).strip()]


def alle_schluessel() -> FrozenSet[str]:
    return frozenset(schluessel(n) for n in liste())


def ist_top(name: str) -> bool:
    return schluessel(name) in alle_schluessel()


def setzen(name: str, top: bool) -> List[str]:
    name = (name or "").strip()
    if not name:
        raise ValueError("Bitte eine Firma angeben.")
    with SPERRE:
        rest = [n for n in liste() if schluessel(n) != schluessel(name)]
        neu = [*rest, name] if top else rest
        p = _pfad()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps({"firmen": neu}, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)
    return neu
