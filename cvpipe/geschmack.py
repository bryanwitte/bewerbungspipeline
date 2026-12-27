"""Geschmacksprofil: kurze Zusammenfassung aller Urteile (Merken, Top, Passt nicht), damit Bewertungen sie nutzen,
ohne jedes Mal alle Urteile mitzuschicken. Wird automatisch neu erstellt, sobald genug neue Urteile da sind
(config suche.geschmack_alle, Standard 10). Ablage: suche/geschmack.json.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import db, llm, prompts_suche, suchprofil, treffer

Fortschritt = Callable[[str], None]
MIN_URTEILE = 3       # darunter lohnt keine Zusammenfassung
MAX_URTEILE = 60      # so viele der neuesten Urteile gehen in den Prompt


def _pfad():
    return suchprofil.SUCHE / "geschmack.json"


def laden() -> Optional[Dict[str, Any]]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError:
        return None  # kaputte Datei: einfach neu erstellen lassen


def text() -> str:
    g = laden()
    return str(g.get("text") or "") if g else ""


def _urteile() -> List[Dict[str, Any]]:
    return sorted((t for t in treffer.laden()["treffer"].values() if t.get("urteil")),
                  key=lambda t: t.get("urteil_zeit") or "", reverse=True)


def faellig() -> bool:
    anzahl = len(_urteile())
    bisher = (laden() or {}).get("urteile", 0)
    return anzahl >= MIN_URTEILE and anzahl - int(bisher) >= int(treffer._cfg().get("geschmack_alle", 10))


def aktualisieren(fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    urteile = _urteile()
    if not urteile:
        raise ValueError("Noch keine Stellen gemerkt oder aussortiert. Erst ein paar Karten sichten.")
    fp("Claude fasst deine Vorlieben zusammen …")
    profil = suchprofil.profil() or {"weich": []}
    prompt = prompts_suche.geschmack(urteile[:MAX_URTEILE], profil.get("weich", []), text())
    r = llm.aufrufen(prompt, prompts_suche.GESCHMACK_SCHEMA, prompts_suche.GESCHMACK_SYSTEM, db.modell("suche"),
                     schritt="suche_geschmack", effort=db.effort("suche"))
    g = {"text": str(r.get("text") or "").strip(), "mag": [str(x) for x in r.get("mag") or []][:6],
         "mag_nicht": [str(x) for x in r.get("mag_nicht") or []][:6], "urteile": len(urteile),
         "stand": datetime.now().isoformat(timespec="seconds")}
    suchprofil.SUCHE.mkdir(parents=True, exist_ok=True)
    _pfad().write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
    return g
