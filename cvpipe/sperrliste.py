"""Firmen, die niemand anschreibt (z. B. aktueller Arbeitgeber). Gilt für den Ablauf je Firma und für Kaltmails.
Ablage: suche/sperrliste.json. Vergleich über firmenprofile.schluessel, also unabhängig von „GmbH“ und Schreibweise."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List

from . import firmenprofile, suchprofil


def _pfad():
    return suchprofil.SUCHE / "sperrliste.json"


def liste() -> List[Dict[str, Any]]:
    try:
        daten = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/sperrliste.json ist beschädigt: {e}")
    if not isinstance(daten, dict) or not isinstance(daten.get("firmen", []), list):
        raise ValueError("suche/sperrliste.json hat das falsche Format, erwartet wird {\"firmen\": [...]}")
    return list(daten.get("firmen") or [])


def _schreiben(firmen: List[Dict[str, Any]]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"firmen": firmen}, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _schl(f: Dict[str, Any]) -> str:
    """Schlüssel eines Eintrags; fehlt er (Datei von Hand bearbeitet), aus dem Namen berechnet."""
    return f.get("schluessel") or firmenprofile.schluessel(f.get("name") or "")


def grund(name: str) -> str:
    """Leer, wenn die Firma nicht gesperrt ist; sonst der Grund (oder „gesperrt“)."""
    schl = firmenprofile.schluessel(name or "")
    eintrag = next((f for f in liste() if _schl(f) == schl), None)
    return (eintrag.get("grund") or "gesperrt") if eintrag else ""


def sperren(name: str, grund_text: str = "") -> List[Dict[str, Any]]:
    name = (name or "").strip()
    if not name:
        raise ValueError("Bitte eine Firma angeben.")
    schl = firmenprofile.schluessel(name)
    rest = [f for f in liste() if _schl(f) != schl]
    neu = rest + [{"name": name, "schluessel": schl, "grund": grund_text.strip(),
                   "zeit": datetime.now().isoformat(timespec="seconds")}]
    _schreiben(neu)
    return neu


def entsperren(name: str) -> List[Dict[str, Any]]:
    schl = firmenprofile.schluessel(name or "")
    neu = [f for f in liste() if _schl(f) != schl]
    _schreiben(neu)
    return neu
