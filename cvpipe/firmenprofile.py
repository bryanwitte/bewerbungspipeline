"""Firmenprofile: kurze Steckbriefe je Firma (was sie macht, Ort, Phase, Finanzierung), damit Sichtungskarten und
Kontakte genug Kontext haben. Quellen mit Rang: Websuche (Firmensuche) schlägt Bewertung und Modellwissen.
Ablage: suche/firmenprofile.json, Schlüssel ist der normalisierte Firmenname (ohne Rechtsform).
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import db, llm, prompts_firmen, suchprofil, treffer

Fortschritt = Callable[[str], None]
SPERRE = threading.Lock()
RANG = {"modellwissen": 1, "bewertung": 1, "website": 2, "websuche": 2}
TEXTFELDER = ("kurz", "ort", "gegruendet", "phase", "finanzierung", "mitarbeiter", "website")
LISTENFELDER = ("standorte", "themen")


def schluessel(name: str) -> str:
    """Gleicher Name trotz „GmbH“, Groß-/Kleinschreibung oder Sonderzeichen."""
    return re.sub(r"\s+", "-", treffer.RECHTSFORM.sub(" ", treffer.normal(name)).strip())


def _pfad():
    return suchprofil.SUCHE / "firmenprofile.json"


def laden() -> Dict[str, Dict[str, Any]]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/firmenprofile.json ist beschädigt: {e}")


def finden(name: str) -> Optional[Dict[str, Any]]:
    return laden().get(schluessel(name))


def _bereinigt(name: str, daten: Dict[str, Any], quelle: str) -> Dict[str, Any]:
    p = {"name": name.strip(), "quelle": quelle, "zeit": datetime.now().isoformat(timespec="seconds")}
    p.update({k: str(daten.get(k) or "").strip() for k in TEXTFELDER})
    p.update({k: [str(x).strip() for x in (daten.get(k) or []) if str(x).strip()][:6] for k in LISTENFELDER})
    return p


def setzen(name: str, daten: Dict[str, Any], quelle: str) -> Optional[Dict[str, Any]]:
    """Speichert ein Profil, wenn es Inhalt hat und keine bessere Quelle schon da ist."""
    if not name.strip() or not str(daten.get("kurz") or "").strip():
        return None
    neu = _bereinigt(name, daten, quelle)
    with SPERRE:
        alle = laden()
        alt = alle.get(schluessel(name))
        if alt and RANG.get(alt.get("quelle"), 0) > RANG.get(quelle, 0):
            return alt
        alle = {**alle, schluessel(name): neu}
        p = _pfad()
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".tmp")
        tmp.write_text(json.dumps(alle, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(p)
    return neu


def fehlende() -> List[Dict[str, str]]:
    """Firmen aus sichtbaren Treffern ohne Profil, je Firma einmal mit einem Auszug aus der Anzeige."""
    vorhanden = laden()
    out: Dict[str, Dict[str, str]] = {}
    for t in treffer.liste():
        k = schluessel(t.get("firma", ""))
        if t.get("status") != "ausgeblendet" and t.get("firma") and k not in vorhanden and k not in out:
            out[k] = {"name": t["firma"], "text": (t.get("kurztext") or "")[:300]}
    return list(out.values())


def ergaenzen(fp: Fortschritt = lambda _: None) -> Dict[str, int]:
    """Kurzprofile ohne Websuche (Anzeigentext und Modellwissen), in Paketen."""
    liste = fehlende()
    groesse = max(1, int(treffer._cfg().get("paket_groesse", 25)))
    ergaenzt = 0
    for start in range(0, len(liste), groesse):
        paket = liste[start:start + groesse]
        fp(f"Claude beschreibt Firmen {start + 1} bis {start + len(paket)} von {len(liste)} …")
        r = llm.aufrufen(prompts_firmen.ergaenzen(paket), prompts_firmen.ERGAENZEN_SCHEMA, prompts_firmen.ERGAENZEN_SYSTEM,
                         db.modell("suche"), schritt="suche_firmeninfo", effort=db.effort("suche"))
        for f in r.get("firmen") or []:
            try:
                nr = int(f.get("nr"))
            except (TypeError, ValueError):
                continue
            if 1 <= nr <= len(paket) and setzen(paket[nr - 1]["name"], f, "modellwissen"):
                ergaenzt += 1
    return {"ergaenzt": ergaenzt, "offen": len(fehlende())}
