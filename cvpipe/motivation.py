"""Motivationsinterview: Was treibt dich an? Daraus werden zwei bis fünf Sätze in eigenen Worten (person.yaml → motivation).

Es ergänzt die beiden anderen Interviews: Stationen klären die Vergangenheit, das Suchprofil die nächste Stelle. Deshalb
fragt es weder nach Lebenslaufdaten noch nach Zeitraum, Ort oder Rolle. Der Verlauf liegt in daten/interviews/_motivation.json.
"""
from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List

from . import db, einrichtung, interview, llm, prompts

Fortschritt = Callable[[str], None]
MAX_PUNKTE = 5

ERSTE_FRAGE = ("Erzähl von einem Moment, in dem dich eine Arbeit oder ein Projekt richtig gepackt hat. "
               "Was hast du da gemacht, und was war das Besondere daran?")
ERSTE_FRAGE_UPDATE = "Was treibt dich heute an, das in deinen bisherigen Sätzen noch fehlt oder nicht mehr stimmt?"

THEMEN = {
    "gepackt": "Ein konkreter Moment, in dem Arbeit Spaß gemacht hat oder jemand stolz war, und woran das lag",
    "thema": "Welche Themen lassen die Person nicht los, worüber liest, bastelt oder redet sie freiwillig?",
    "herkunft": "Woher kommt das Interesse: Erlebnis, Familie, Vorbild, ein Problem, das sie selbst hatte",
    "wirkung": "Was soll sich durch die eigene Arbeit in der Welt oder für andere ändern?",
    "arbeitsweise": "Was braucht sie, um gut zu arbeiten, und was bremst oder nervt sie?",
    "traum": "Wo will sie langfristig hin, was wäre in zehn Jahren ein gutes Ergebnis?",
}

SYSTEM = """Du bist ein aufmerksamer Gesprächspartner und hilfst einer Person herauszufinden, was sie beruflich antreibt.
Du sprichst Deutsch, duzt, bist locker und knapp. Keine Gedankenstriche, keine Floskeln, kein Lob.
Antworte ausschließlich im geforderten JSON-Format."""

PUNKTE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "punkte": {
            "type": "array",
            "description": f"2 bis {MAX_PUNKTE} Punkte, der stärkste zuerst",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "ID des bisherigen Punkts, sonst kurze neue kebab-case-ID"},
                    "text": {"type": "string", "description": "1 bis 2 Sätze in der Ich-Form"},
                },
                "required": ["id", "text"],
            },
        },
        "rueckfragen": {"type": "array", "items": {"type": "string"}, "description": "was noch blass ist (höchstens 2)"},
    },
    "required": ["punkte", "rueckfragen"],
}


def _j(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, indent=1)


def _prompt_frage(verlauf: List[Dict[str, Any]], offen: List[str]) -> str:
    return f"""Ziel: verstehen, was die Person antreibt, damit ihre Anschreiben persönlich klingen.

<lebenslauf_kurz>
{interview._kurzuebersicht()}
</lebenslauf_kurz>

<bisherige_motivation>
{_j(einrichtung.motivation())}
</bisherige_motivation>

<themen>
{_j(THEMEN)}
</themen>

<offene_punkte_aus_letzter_auswertung>
{_j(offen)}
</offene_punkte_aus_letzter_auswertung>

<bisheriges_gespraech>
{prompts._verlauf_text(verlauf)}
</bisheriges_gespraech>

Bestimme die NÄCHSTE Frage:
- Die Themen sind eine Checkliste, keine Reihenfolge. Frag nichts, was schon beantwortet ist.
- Hak bei konkreten Erlebnissen nach statt nach allgemeinen Eigenschaften zu fragen. Beziehe dich auf das Gesagte.
- Frag NICHT nach Zeitraum, Ort, Stellenart, Rollen, Branchen oder Wunschfirmen, das klärt ein anderes Gespräch. Auch
  nicht nach Aufgaben und Daten einzelner Stationen.
- Das Gespräch bleibt kurz, etwa 4 bis 6 Fragen. Eine Frage pro Runde, höchstens zwei kurze Sätze.
- "weiß nicht", "egal", "weiter" oder übersprungen: Thema abhaken, nicht erneut fragen.
- fertig=true, sobald es für zwei bis drei persönliche, konkrete Punkte reicht. Dann art="abschluss" und eine kurze
  Frage, ob noch etwas fehlt."""


def _prompt_auswerten(verlauf: List[Dict[str, Any]]) -> str:
    return f"""Mach aus dem Gespräch 2 bis {MAX_PUNKTE} Punkte zur persönlichen Motivation. Einzelne davon fließen später in Anschreiben ein.

<bisherige_motivation>
{_j(einrichtung.motivation())}
</bisherige_motivation>

<gespraech>
{prompts._verlauf_text(verlauf)}
</gespraech>

Regeln:
- Nur, was gesagt wurde. Nichts dazuerfinden, nichts aufblasen. Gibt das Gespräch wenig her, dann wenige Punkte.
- Ich-Form, 1 bis 2 Sätze je Punkt, möglichst in den Worten der Person. Konkret statt allgemein, mit dem Erlebnis oder Grund.
- Kein Pathos, keine Bewerbungsfloskeln, keine Gedankenstriche.
- Jeder Punkt ein eigener Gedanke. Kein Zeitraum, kein Ort, keine gesuchte Stelle.
- Bisherige Motivation bleibt mit ihrer id erhalten, außer das Gespräch ergänzt oder widerspricht ihr. Die Liste, die du
  lieferst, ersetzt die bisherige."""


def _pfad() -> Path:
    return db.INTERVIEWS / "_motivation.json"


def _jetzt() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _vorlage() -> Dict[str, Any]:
    erste = ERSTE_FRAGE_UPDATE if einrichtung.motivation() else ERSTE_FRAGE
    return {"id": None, "verlauf": [{"frage": erste, "art": "basis", "thema": "gepackt", "antwort": None}],
            "fortschritt": 0, "fertig": False, "vorschlag": None, "rueckfragen": [], "uebernommen": False, "laeuft": False}


def laden() -> Dict[str, Any]:
    try:
        s = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return _vorlage()
    except json.JSONDecodeError as e:
        raise ValueError(f"Das Motivationsinterview ist beschädigt: {e}") from e
    return {**s, "laeuft": interview._laeuft(s)}


def _speichern(s: Dict[str, Any]) -> Dict[str, Any]:
    neu = {**{k: v for k, v in s.items() if k != "laeuft"}, "geaendert": _jetzt()}
    db.INTERVIEWS.mkdir(parents=True, exist_ok=True)
    _pfad().write_text(json.dumps(neu, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**neu, "laeuft": interview._laeuft(neu)}


def antworten(antwort: str, ueberspringen: bool = False, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = laden()
    if s["laeuft"]:
        raise ValueError("Die Auswertung läuft gerade. Bitte kurz warten.")
    if not ueberspringen and not antwort.strip():
        raise ValueError("Leere Antwort. Zum Überspringen bitte „Überspringen“ nutzen.")
    letzte = s["verlauf"][-1]
    beantwortet = {**letzte, "antwort": None, "uebersprungen": True} if ueberspringen else \
        {**{k: v for k, v in letzte.items() if k != "uebersprungen"}, "antwort": antwort.strip()}
    s = _speichern({**s, "id": s.get("id") or uuid.uuid4().hex[:8], "verlauf": s["verlauf"][:-1] + [beantwortet],
                    "uebernommen": False})  # Antwort zuerst sichern
    fp("Claude überlegt die nächste Frage …")
    r = llm.aufrufen(_prompt_frage(s["verlauf"], s.get("rueckfragen") or []), prompts.FRAGE_SCHEMA, SYSTEM, db.modell("interview"),
                     schritt="motivation_interview", effort=db.effort("interview"))
    fertig = bool(r.get("fertig"))
    fortschritt = 100 if fertig else max(int(s.get("fortschritt") or 0), max(0, min(99, int(r.get("fortschritt", 0)))))
    frage = {"frage": r["frage"], "art": r.get("art", "basis"), "thema": r.get("thema", ""), "antwort": None}
    return _speichern({**s, "verlauf": s["verlauf"] + [frage], "fertig": fertig, "fortschritt": fortschritt})


def auswerten(fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = laden()
    beantwortet = [v for v in s["verlauf"] if v.get("antwort")]
    if not beantwortet:
        raise ValueError("Noch keine Antworten zum Auswerten.")
    if s["laeuft"]:
        raise ValueError("Die Auswertung läuft schon.")
    fp("Claude fasst zusammen, was dich antreibt …")
    _speichern({**s, "auswertung_laeuft": _jetzt()})
    try:
        r = llm.aufrufen(_prompt_auswerten(beantwortet), PUNKTE_SCHEMA, SYSTEM, db.modell("auswertung"), schritt="motivation_auswertung")
    finally:
        s = _speichern({k: v for k, v in laden().items() if k != "auswertung_laeuft"})
    punkte = [{"id": str(p.get("id") or "").strip()[:60], "text": " ".join(str(p.get("text") or "").split())[:600]}
              for p in r.get("punkte") or []]
    punkte = [p for p in punkte if p["text"]][:MAX_PUNKTE]
    if not punkte:
        raise llm.LLMFehler("Aus den Antworten ließ sich noch nichts ableiten. Erzähl noch etwas mehr.")
    _speichern({**s, "vorschlag": punkte, "rueckfragen": [str(x) for x in r.get("rueckfragen") or []][:2], "uebernommen": False})
    return {"vorschlag": punkte}


def uebernehmen() -> None:
    s = laden()
    if not s.get("vorschlag"):
        raise ValueError("Es gibt noch keinen Vorschlag. Bitte zuerst auswerten.")
    vorher = einrichtung.motivation()
    einrichtung.motivation_speichern([einrichtung.Motiv(**p) for p in s["vorschlag"]])
    _speichern({**s, "uebernommen": True, "vorher": vorher})


def neu_starten() -> Dict[str, Any]:
    if _pfad().exists():
        if laden()["laeuft"]:
            raise ValueError("Die Auswertung läuft gerade. Bitte kurz warten.")
        korb = db.INTERVIEWS / "_papierkorb"
        korb.mkdir(exist_ok=True)
        shutil.move(str(_pfad()), str(korb / f"motivation-{datetime.now():%Y%m%d-%H%M%S}.json"))
    return _vorlage()
