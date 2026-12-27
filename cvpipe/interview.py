"""Interviews: Claude fragt dich zu Stationen aus – erst Basisfragen, dann gezielte Vertiefungen.

Jede Sitzung wird nach jeder Antwort unter daten/interviews/ gespeichert und kann später fortgesetzt werden.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import db, llm, prompts, render

Fortschritt = Callable[[str], None]


def _pfad(iid: str):
    if not iid.replace("-", "").replace("_", "").isalnum():
        raise FileNotFoundError(iid)
    return db.INTERVIEWS / f"{iid}.json"


def laden(iid: str) -> Dict[str, Any]:
    p = _pfad(iid)
    if not p.exists():
        raise FileNotFoundError(iid)
    s = json.loads(p.read_text(encoding="utf-8"))
    if s.get("fertig"):
        s["fortschritt"] = 100
    s["laeuft"] = _laeuft(s)
    # ältere Auswertungen (YAML-Text) in das Objektformat überführen
    for x in (s.get("auswertung") or {}).get("stationen", []):
        if "station" not in x and x.get("yaml"):
            import yaml
            try:
                x["station"] = db._json_tauglich(yaml.safe_load(x["yaml"]) or {})
            except yaml.YAMLError:
                x["station"] = {"id": x.get("station_id", ""), "titel": {"de": "(nicht lesbar)", "en": ""}, "fakten": []}
            sid = x["station"].get("id")
            x["vorher"] = db.station_obj(sid) if sid in db.stationen() else None
    return s


def speichern(s: Dict[str, Any]) -> None:
    db.INTERVIEWS.mkdir(parents=True, exist_ok=True)
    s["geaendert"] = datetime.now().isoformat(timespec="seconds")
    _pfad(s["id"]).write_text(json.dumps(s, ensure_ascii=False, indent=2), encoding="utf-8")


def _laeuft(s: Dict[str, Any]) -> bool:
    """Auswertung läuft gerade (veraltete Markierungen nach Neustart werden ignoriert)."""
    t = s.get("auswertung_laeuft")
    if not t:
        return False
    try:
        return (datetime.now() - datetime.fromisoformat(t)).total_seconds() < 900
    except ValueError:
        return False


def _anzahl(s: Dict[str, Any]) -> int:
    return len([v for v in s.get("verlauf", []) if v.get("antwort") or v.get("uebersprungen")])


def _alle() -> List[Dict[str, Any]]:
    out = []
    for f in sorted(db.INTERVIEWS.glob("*.json"), reverse=True) if db.INTERVIEWS.exists() else []:
        if f.name.startswith("_"):
            continue
        try:
            out.append(json.loads(f.read_text(encoding="utf-8")))
        except json.JSONDecodeError:
            continue
    return out


def liste() -> List[Dict[str, Any]]:
    """Nur Interviews mit mindestens einer Antwort (leere, versehentlich angelegte werden ausgeblendet)."""
    out = []
    for s in _alle():
        if not _anzahl(s):
            continue
        out.append({"id": s["id"], "titel": s.get("titel"), "modus": s.get("modus"), "station": s.get("station"),
                    "fragen": _anzahl(s), "uebernommen": s.get("uebernommen", False), "geaendert": s.get("geaendert"),
                    "fertig": s.get("fertig", False), "fortschritt": 100 if s.get("fertig") else s.get("fortschritt", 0),
                    "laeuft": _laeuft(s), "vorschlag": bool(s.get("auswertung")) and not s.get("uebernommen")})
    out.sort(key=lambda x: x.get("geaendert") or "", reverse=True)
    return out


def schluessel(station_id: Optional[str]) -> str:
    return station_id or "__entdecken"


def fuer(station_id: str, neu: bool = False) -> Dict[str, Any]:
    """Letztes Interview zu einer Station (bzw. „Was fehlt noch?“) – oder eine ungespeicherte Vorlage."""
    if not neu and station_id != "__neu":
        for s in _alle():
            if not _anzahl(s):
                continue
            if station_id == "__entdecken" and s.get("modus") == "entdecken":
                return laden(s["id"])
            if s.get("modus") == "station" and s.get("station") == station_id:
                return laden(s["id"])
    return _neu(None if station_id == "__entdecken" else station_id)


ENTWUERFE = db.INTERVIEWS / "_entwuerfe.json"


def entwuerfe() -> Dict[str, str]:
    try:
        return json.loads(ENTWUERFE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def entwurf_setzen(key: str, text: str) -> None:
    e = entwuerfe()
    if text.strip():
        e[key] = text
    else:
        e.pop(key, None)
    db.INTERVIEWS.mkdir(parents=True, exist_ok=True)
    ENTWUERFE.write_text(json.dumps(e, ensure_ascii=False, indent=1), encoding="utf-8")


def loeschen(iid: str) -> None:
    import shutil
    p = _pfad(iid)
    korb = db.INTERVIEWS / "_papierkorb"
    korb.mkdir(exist_ok=True)
    shutil.move(str(p), str(korb / p.name))


def _kategorie(station_id: Optional[str]) -> Optional[str]:
    st = db.stationen()
    return st[station_id].get("kategorie") if station_id in st else None


def _neu(station_id: Optional[str]) -> Dict[str, Any]:
    """Ungespeicherte Interview-Vorlage (id=None). station_id: Station · '__neu' · None (= „Was fehlt noch?“)"""
    st = db.stationen()
    if station_id and station_id != "__neu" and station_id not in st:
        raise ValueError(f"Station '{station_id}' gibt es nicht.")
    if station_id == "__neu":
        modus, titel = "neu", "Neue Station"
        erste = "Um welche Station geht es? Erzähl kurz: Was war es (Job, Projekt, Ehrenamt …), wo, und in welchem Zeitraum?"
        thema = "eckdaten"
    elif station_id:
        modus, titel = "station", render._txt(st[station_id].get("titel"), "de")
        erste = f"Erzähl zum Einstieg einfach frei: Worum ging es bei „{titel}“ und was war deine Rolle? " \
                "Gern ausführlich – ich frage danach gezielt nach."
        thema = "einstieg"
    else:
        modus, titel = "entdecken", "Was fehlt noch?" if st else "Dein Weg bis heute"
        erste = "Lass uns schauen, was in deinem Lebenslauf noch fehlt. Gab es Jobs, Praktika oder Nebenjobs, " \
                "die bisher nirgends stehen – auch kurze oder fachfremde?" if st else \
                "Erzähl mir deinen Weg bis heute, einfach drauflos: Schule, Ausbildung oder Studium, Jobs, Projekte, Ehrenamt. " \
                "Was hast du wann gemacht? Zu allem Wichtigen frage ich danach nach."
        thema = "jobs"
    return {
        "id": None, "modus": modus, "station": station_id if modus == "station" else None, "titel": titel,
        "erstellt": datetime.now().isoformat(timespec="seconds"),
        "verlauf": [{"frage": erste, "art": "basis", "thema": thema, "begruendung": "Einstieg", "antwort": None}],
        "fortschritt": 0, "fertig": False, "offene_punkte": [], "uebernommen": False,
    }


def starten_mit_antwort(station_id: Optional[str], antwort: str, ueberspringen: bool = False,
                        fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    """Legt das Interview erst jetzt an – mit der ersten Antwort – und holt die nächste Frage."""
    if not ueberspringen and not antwort.strip():
        raise ValueError("Leere Antwort.")
    s = _neu(None if station_id == "__entdecken" else station_id)
    s["id"] = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    s["erstellt"] = datetime.now().isoformat(timespec="seconds")
    speichern(s)
    return antworten(s["id"], antwort, ueberspringen, fp)


def _katalog(s: Dict[str, Any]) -> Dict[str, Any]:
    alle = db.interview_fragen()
    if s["modus"] == "station":
        return {k: v for k, v in alle.items() if k == _kategorie(s["station"])} or alle
    if s["modus"] == "entdecken":
        return {"entdecken": alle.get("entdecken", [])}
    return {k: v for k, v in alle.items() if k != "entdecken"}


def _kurzuebersicht() -> str:
    zeilen = []
    for sid, x in db.stationen().items():
        fertig = ", abgeschlossen" if db.abgeschlossen(x) else ""
        zeilen.append(f"- {sid} ({x.get('kategorie')}, {x.get('start') or '?'}–{x.get('ende') or ''}{fertig}): "
                      f"{render._txt(x.get('titel'), 'de')} – {len(x.get('fakten') or [])} Fakten")
    return "\n".join(zeilen)


def _kenntnisnamen() -> List[str]:
    return [str(k.get("name")) for k in db.person().get("kenntnisse", [])]


def antworten(iid: str, antwort: str, ueberspringen: bool = False, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = laden(iid)
    letzte = s["verlauf"][-1]
    if ueberspringen:
        letzte["uebersprungen"] = True
        letzte["antwort"] = None
    else:
        if not antwort.strip():
            raise ValueError("Leere Antwort – zum Überspringen bitte „Überspringen“ nutzen.")
        letzte["antwort"] = antwort.strip()
    s["uebernommen"] = False
    speichern(s)  # Antwort sofort sichern, falls der nächste Schritt fehlschlägt

    fp("Claude überlegt die nächste Frage …")
    station_yaml = db.station_rohtext(s["station"]) if s["modus"] == "station" else ""
    offen = list(s.get("offene_punkte", []))
    if s["modus"] == "station" and s.get("station") in db.stationen():
        luecken = db.vollstaendigkeit(db.stationen()[s["station"]])["fehlt"]
        offen += [f"In den Daten fehlt noch: {x}" for x in luecken]
    prompt = prompts.interview_frage(s["modus"], station_yaml, _kurzuebersicht(), _katalog(s), s["verlauf"],
                                     offen, _kenntnisnamen())
    r = llm.aufrufen(prompt, prompts.FRAGE_SCHEMA, prompts.INTERVIEW_SYSTEM, db.modell("interview"),
                     schritt="interview_frage", effort=db.effort("interview"))
    s["verlauf"].append({"frage": r["frage"], "art": r.get("art", "basis"), "thema": r.get("thema", ""),
                         "begruendung": r.get("begruendung", ""), "antwort": None})
    s["fertig"] = bool(r.get("fertig"))
    # Fortschritt steigt nur (keine Rücksprünge) und steht bei „keine Fragen mehr“ auf 100 %
    s["fortschritt"] = 100 if s["fertig"] else max(int(s.get("fortschritt") or 0), max(0, min(99, int(r.get("fortschritt", 0)))))
    speichern(s)
    return s


def frage_aendern(iid: str, verlauf_index: int, antwort: str) -> Dict[str, Any]:
    """Frühere Antwort korrigieren (ohne neue Frage)."""
    s = laden(iid)
    if not 0 <= verlauf_index < len(s["verlauf"]) - 1:
        raise ValueError("Ungültige Frage.")
    s["verlauf"][verlauf_index]["antwort"] = antwort.strip()
    s["verlauf"][verlauf_index].pop("uebersprungen", None)
    speichern(s)
    return s


def auswerten(iid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = laden(iid)
    beantwortet = [v for v in s["verlauf"] if v.get("antwort")]
    if not beantwortet:
        raise ValueError("Noch keine Antworten zum Auswerten.")
    fp("Interview wird ausgewertet und in die Datenbank übertragen …")
    s["auswertung_laeuft"] = datetime.now().isoformat(timespec="seconds")
    speichern(s)
    try:
        schema_doku = (db.DATEN / "STATIONEN_SCHEMA.md").read_text(encoding="utf-8")
        # Station-Interview: nur diese Station vollständig, die übrigen als Kurzübersicht (spart viele Tokens)
        if s["modus"] == "station" and s.get("station") in db.stationen():
            bestand = db.station_rohtext(s["station"]) + "\n\nWeitere Stationen (nur Übersicht, um Doppelungen zu vermeiden):\n" + _kurzuebersicht()
        else:
            bestand = db.alle_stationen_roh()
        prompt = prompts.interview_auswerten(s["modus"], s.get("station") or "", beantwortet, bestand,
                                             schema_doku, _kenntnisnamen())
        r = llm.aufrufen(prompt, prompts.AUSWERTUNG_SCHEMA, prompts.SYSTEM, db.modell("auswertung"),
                         schritt="interview_auswertung", effort=db.effort("auswertung"))
    finally:
        s = laden(iid)  # zwischenzeitliche Antworten nicht überschreiben
        s.pop("auswertung_laeuft", None)
        speichern(s)
    st = db.stationen()
    for x in r.get("stationen", []):
        sid = x["station"].get("id")
        x["vorher"] = db.station_obj(sid) if sid in st else None
        x["neu"] = x["vorher"] is None
    s["offene_punkte"] = r.get("rueckfragen", [])
    s["auswertung"] = r
    speichern(s)
    fp("Fertig.")
    return r


def als_uebernommen(iid: str) -> None:
    s = laden(iid)
    s["uebernommen"] = True
    speichern(s)
