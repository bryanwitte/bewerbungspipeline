"""Suchprofil: was gerade gesucht wird. Kurzes Suchinterview, Auswertung zu harten und weichen Kriterien
und Suchkategorien. Ablage unter suche/ (außerhalb von Git, wie bewerbungen/).

Es gibt genau ein laufendes Suchinterview (suche/interview.json). „Neu starten“ legt das alte unter suche/_alt/ ab.
Das Profil wird erst gespeichert, wenn der Vorschlag aus der Auswertung übernommen oder das YAML gespeichert wird.
"""
from __future__ import annotations

import json
import re
import shutil
import unicodedata
import uuid
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional

import yaml

from . import db, interview, llm, prompts_suche

Fortschritt = Callable[[str], None]

SUCHE = db.ROOT / "suche"
MONAT_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
AUSWERTUNG_MAX_SEKUNDEN = 900
VERGAENGLICH = ("laeuft",)  # nur für die Anzeige berechnet, nicht speichern


def _profil_pfad():
    return SUCHE / "profil.yaml"


def _interview_pfad():
    return SUCHE / "interview.json"


# ------------------------------------------------------------------ Profil prüfen und normalisieren

def _monat(v: Any, feld: str) -> str:
    if v in (None, ""):
        return ""
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m")
    s = str(v).strip()
    if not MONAT_RE.match(s):
        raise ValueError(f"„{feld}“ muss als JJJJ-MM angegeben sein (z. B. 2027-01), nicht „{s}“.")
    return s


def _ganzzahl(v: Any, feld: str) -> int:
    if v in (None, ""):
        return 0
    try:
        n = int(v)
    except (TypeError, ValueError):
        raise ValueError(f"„{feld}“ muss eine ganze Zahl sein, nicht „{v}“.")
    if n < 0:
        raise ValueError(f"„{feld}“ darf nicht negativ sein.")
    return n


def _auswahl(v: Any, erlaubt: List[str], feld: str, standard: str) -> str:
    s = str(v).strip().lower() if v not in (None, "") else standard
    if s not in erlaubt:
        raise ValueError(f"„{feld}“: „{s}“ ist nicht erlaubt. Möglich: {', '.join(erlaubt)}.")
    return s


def _liste(v: Any, feld: str) -> List[Any]:
    if v in (None, ""):
        return []
    if isinstance(v, str):
        return [v]
    if not isinstance(v, list):
        raise ValueError(f"„{feld}“ muss eine Liste sein.")
    return v


def _texte(v: Any, feld: str) -> List[str]:
    return [str(x).strip() for x in _liste(v, feld) if str(x or "").strip()]


def _slug(text: str) -> str:
    s = text.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()  # ē → e, é → e
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "kategorie"


def _hart(roh: Any) -> Dict[str, Any]:
    if roh in (None, ""):
        roh = {}
    if not isinstance(roh, dict):
        raise ValueError("„hart“ muss ein Objekt (Schlüssel: Wert) sein.")
    hart = {
        "start_fruehestens": _monat(roh.get("start_fruehestens"), "start_fruehestens"),
        "start_spaetestens": _monat(roh.get("start_spaetestens"), "start_spaetestens"),
        "dauer_monate": _ganzzahl(roh.get("dauer_monate"), "dauer_monate"),
        "umfang": _auswahl(roh.get("umfang"), prompts_suche.UMFANG, "umfang", "egal"),
        "arten": [_auswahl(a, prompts_suche.ARTEN, "arten", "") for a in _texte(roh.get("arten"), "arten")],
        "orte": _texte(roh.get("orte"), "orte"),
        "remote": _auswahl(roh.get("remote"), prompts_suche.REMOTE, "remote", "egal"),
        "sprachen": [s.lower() for s in _texte(roh.get("sprachen"), "sprachen")],
        "ausschluss": _texte(roh.get("ausschluss"), "ausschluss"),
    }
    if hart["start_fruehestens"] and hart["start_spaetestens"] and hart["start_fruehestens"] > hart["start_spaetestens"]:
        raise ValueError("start_fruehestens liegt nach start_spaetestens.")
    return hart


def _weich(roh: Any) -> List[Dict[str, str]]:
    out = []
    for w in _liste(roh, "weich"):
        if isinstance(w, str):
            w = {"text": w}
        if not isinstance(w, dict):
            raise ValueError("Jeder Eintrag unter „weich“ braucht einen Text.")
        text = str(w.get("text") or "").strip()
        if text:
            out.append({"text": text, "gewicht": _auswahl(w.get("gewicht"), prompts_suche.GEWICHTE, "gewicht", "mittel")})
    return out


def _kategorien(roh: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    vergeben: set = set()
    for k in _liste(roh, "kategorien"):
        if not isinstance(k, dict):
            raise ValueError("Jede Kategorie muss ein Objekt mit mindestens „name“ sein.")
        name = str(k.get("name") or "").strip()
        if not name:
            raise ValueError("Jede Kategorie braucht einen Namen.")
        basis = str(k.get("id") or "").strip()
        basis = basis if db.ID_RE.match(basis) else _slug(basis or name)
        kid, n = basis, 2
        while kid in vergeben:
            kid, n = f"{basis}-{n}", n + 1
        vergeben.add(kid)
        kat = {"id": kid, "name": name, "beschreibung": str(k.get("beschreibung") or "").strip(),
               "suchbegriffe": _texte(k.get("suchbegriffe"), f"{name}: suchbegriffe"),
               "aktiv": k.get("aktiv") is not False}
        if str(k.get("warum") or "").strip():
            kat["warum"] = str(k["warum"]).strip()
        out.append(kat)
    return out


def _firmensuchen(roh: Any) -> List[Dict[str, Any]]:
    """Firmensuchen für Initiativbewerbungen: Name und Beschreibung, was für Firmen gesucht werden."""
    out: List[Dict[str, Any]] = []
    vergeben: set = set()
    for f in _liste(roh, "firmensuchen"):
        if not isinstance(f, dict) or not str(f.get("beschreibung") or "").strip():
            raise ValueError("Jede Firmensuche braucht eine Beschreibung, was für Firmen gesucht werden.")
        name = str(f.get("name") or "").strip() or str(f["beschreibung"]).strip()[:40]
        basis = str(f.get("id") or "").strip()
        basis = basis if db.ID_RE.match(basis) else "firmen-" + _slug(name)
        fid, n = basis, 2
        while fid in vergeben:
            fid, n = f"{basis}-{n}", n + 1
        vergeben.add(fid)
        out.append({"id": fid, "name": name, "beschreibung": str(f["beschreibung"]).strip(), "aktiv": f.get("aktiv") is not False})
    return out


def normalisieren(roh: Any) -> Dict[str, Any]:
    """Prüft ein Profil (aus YAML oder von der KI) und liefert eine bereinigte Kopie mit allen Feldern."""
    if not isinstance(roh, dict):
        raise ValueError("Das Suchprofil muss ein Objekt (Schlüssel: Wert) sein.")
    return {
        "zusammenfassung": str(roh.get("zusammenfassung") or "").strip(),
        "hart": _hart(roh.get("hart")),
        "weich": _weich(roh.get("weich")),
        "kategorien": _kategorien(roh.get("kategorien")),
        "firmensuchen": _firmensuchen(roh.get("firmensuchen")),
    }


# ------------------------------------------------------------------ Profil lesen und schreiben

KOPF = """# Suchprofil für die Stellensuche. In der Oberfläche unter „Stellensuche“ bearbeitbar.
# hart: filtert ohne KI · weich: gewichtet die Bewertung · kategorien: Suchrichtungen mit Suchbegriffen
# Werte: umfang vollzeit|teilzeit|egal · remote egal|bevorzugt|nur|nein · gewicht hoch|mittel|niedrig
# arten: praktikum, werkstudent, festanstellung, abschlussarbeit, trainee, freelance
# firmensuchen: was für Firmen für Initiativbewerbungen gesucht werden (name, beschreibung)
"""


def profil_yaml() -> str:
    p = _profil_pfad()
    return p.read_text(encoding="utf-8") if p.exists() else ""


def profil() -> Optional[Dict[str, Any]]:
    text = profil_yaml()
    if not text.strip():
        return None
    try:
        roh = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"suche/profil.yaml ist kein gültiges YAML: {e}")
    return {**normalisieren(roh), "stand": str(roh.get("stand") or "")}


def profil_speichern(roh: Any) -> Dict[str, Any]:
    p = {"stand": datetime.now().strftime("%Y-%m-%d"), **normalisieren(roh)}
    SUCHE.mkdir(parents=True, exist_ok=True)
    text = KOPF + yaml.safe_dump(p, allow_unicode=True, sort_keys=False, width=110)
    _profil_pfad().write_text(text, encoding="utf-8")
    return p


def profil_yaml_speichern(text: str) -> Dict[str, Any]:
    try:
        roh = yaml.safe_load(text) or {}
    except yaml.YAMLError as e:
        raise ValueError(f"YAML-Fehler: {e}")
    return profil_speichern(roh)


def firmensuche_setzen(name: str, beschreibung: str, fsid: str = "") -> Dict[str, Any]:
    """Legt eine Firmensuche an oder ändert sie (über die ID). Gibt die gespeicherte Firmensuche zurück."""
    p = profil()
    if not p:
        raise ValueError("Bitte zuerst ein Suchprofil anlegen.")
    if not beschreibung.strip():
        raise ValueError("Bitte beschreiben, was für Firmen gesucht werden sollen.")
    neu = {"id": fsid, "name": name.strip(), "beschreibung": beschreibung.strip(), "aktiv": True}
    alt = p["firmensuchen"]
    liste = [neu if f["id"] == fsid else f for f in alt] if fsid and any(f["id"] == fsid for f in alt) else [*alt, neu]
    gespeichert = profil_speichern({**p, "firmensuchen": liste})["firmensuchen"]
    return next((f for f in gespeichert if fsid and f["id"] == fsid), gespeichert[-1])


def suchrichtung(sid: str) -> Optional[Dict[str, Any]]:
    """Suchrichtung (Stellen) oder Firmensuche (Initiativ) zu einer ID, mit Feld „art“."""
    p = profil() or {}
    for k in p.get("kategorien", []):
        if k["id"] == sid:
            return {**k, "art": "stellen"}
    for f in p.get("firmensuchen", []):
        if f["id"] == sid:
            return {**f, "art": "firmen"}
    return None


def profil_text(p: Optional[Dict[str, Any]] = None) -> str:
    """Kompakte Fassung für Prompts (ohne Stand)."""
    p = p if p is not None else _profil_oder_none()
    if not p:
        return ""
    return yaml.safe_dump({k: v for k, v in p.items() if k != "stand"}, allow_unicode=True, sort_keys=False, width=110)


# Sätze mit Zeitbezug (Start, Dauer, Umfang, Master …) – nur die gehören als Verfügbarkeit ins Anschreiben
ZEITBEZUG = re.compile(r"\bstart(?:e|et|en|termin|datum)?\b|\bbeginn|\bende\b|\bdauer|\bmonat|verfügbar|\bstunden|"
                       r"teilzeit|vollzeit|\bmaster|semester|vorlesung|\b20\d\d\b|\b(?:januar|februar|märz|april|mai|juni|"
                       r"juli|august|september|oktober|november|dezember)\b", re.I)
SATZENDE = re.compile(r"(?<=[a-zäöüß)])(?<!B\.Sc)(?<!M\.Sc)\.\s+(?=[A-ZÄÖÜ])")


def verfuegbarkeit_text(p: Optional[Dict[str, Any]] = None) -> str:
    """Verfügbarkeit aus dem Suchprofil für Anschreiben (Zeitraum, Dauer, Umfang und Sätze mit Zeitbezug), sonst leer."""
    p = p if p is not None else _profil_oder_none()
    if not p:
        return ""
    h = p.get("hart") or {}
    teile = []
    if h.get("start_fruehestens") or h.get("start_spaetestens"):
        teile.append("Start " + ", ".join(f"{was} {h[k]}" for k, was in (("start_fruehestens", "frühestens"),
                                                                          ("start_spaetestens", "spätestens")) if h.get(k)))
    if h.get("dauer_monate"):
        teile.append(f"Dauer {h['dauer_monate']} Monate")
    if h.get("umfang") and h["umfang"] != "egal":
        teile.append(f"Umfang {h['umfang']}")
    if h.get("arten"):
        teile.append("Art " + ", ".join(h["arten"]))
    saetze = [s.strip() for s in SATZENDE.split(p.get("zusammenfassung") or "") if ZEITBEZUG.search(s)]
    saetze += [w["text"] for w in p.get("weich") or [] if ZEITBEZUG.search(w.get("text", ""))]
    if not teile and not saetze:
        return ""
    kopf = f"Laut Suchprofil (Stand {p['stand']}): " if p.get("stand") else "Laut Suchprofil: "
    return kopf + "; ".join(teile or ["keine festen Angaben"]) + "".join(f"\n- {s}" for s in saetze)


def _profil_oder_none() -> Optional[Dict[str, Any]]:
    try:
        return profil()
    except ValueError:
        return None  # kaputtes YAML soll das Interview nicht blockieren


# ------------------------------------------------------------------ Suchinterview

def _jetzt() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _vorlage() -> Dict[str, Any]:
    erste = prompts_suche.ERSTE_FRAGE_UPDATE if _profil_pfad().exists() else prompts_suche.ERSTE_FRAGE
    return {
        "id": None, "erstellt": _jetzt(),
        "verlauf": [{"frage": erste, "art": "basis", "thema": "situation", "begruendung": "Einstieg", "antwort": None}],
        "fortschritt": 0, "fertig": False, "vorschlag": None, "rueckfragen": [], "uebernommen": False, "laeuft": False,
    }


def _laeuft(s: Dict[str, Any]) -> bool:
    t = s.get("auswertung_laeuft")
    if not t:
        return False
    try:
        return (datetime.now() - datetime.fromisoformat(t)).total_seconds() < AUSWERTUNG_MAX_SEKUNDEN
    except ValueError:
        return False


def interview_laden() -> Dict[str, Any]:
    p = _interview_pfad()
    if not p.exists():
        return _vorlage()
    try:
        s = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/interview.json ist beschädigt: {e}")
    return {**s, "laeuft": _laeuft(s)}


def _speichern(s: Dict[str, Any]) -> Dict[str, Any]:
    neu = {k: v for k, v in s.items() if k not in VERGAENGLICH}
    neu = {**neu, "geaendert": _jetzt()}
    SUCHE.mkdir(parents=True, exist_ok=True)
    _interview_pfad().write_text(json.dumps(neu, ensure_ascii=False, indent=2), encoding="utf-8")
    return {**neu, "laeuft": _laeuft(neu)}


def _heute() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def antworten(antwort: str, ueberspringen: bool = False, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = interview_laden()
    if s["laeuft"]:
        raise ValueError("Die Auswertung läuft gerade. Bitte kurz warten.")
    letzte = s["verlauf"][-1]
    if ueberspringen:
        beantwortet = {**letzte, "antwort": None, "uebersprungen": True}
    else:
        if not antwort.strip():
            raise ValueError("Leere Antwort. Zum Überspringen bitte „Überspringen“ nutzen.")
        beantwortet = {**{k: v for k, v in letzte.items() if k != "uebersprungen"}, "antwort": antwort.strip()}
    s = _speichern({**s, "id": s.get("id") or f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}",
                    "verlauf": s["verlauf"][:-1] + [beantwortet], "uebernommen": False})  # Antwort zuerst sichern

    fp("Claude überlegt die nächste Frage …")
    prompt = prompts_suche.interview_frage(s["verlauf"], profil_text(), interview._kurzuebersicht(),
                                           s.get("rueckfragen") or [], _heute())
    r = llm.aufrufen(prompt, prompts_suche.FRAGE_SCHEMA, prompts_suche.INTERVIEW_SYSTEM, db.modell("suche"),
                     schritt="suche_interview", effort=db.effort("suche"))
    frage = {"frage": r["frage"], "art": r.get("art", "basis"), "thema": r.get("thema", ""),
             "begruendung": r.get("begruendung", ""), "antwort": None}
    fertig = bool(r.get("fertig"))
    fortschritt = 100 if fertig else max(int(s.get("fortschritt") or 0), max(0, min(99, int(r.get("fortschritt", 0)))))
    return _speichern({**s, "verlauf": s["verlauf"] + [frage], "fertig": fertig, "fortschritt": fortschritt})


def frage_aendern(index: int, antwort: str) -> Dict[str, Any]:
    """Frühere Antwort korrigieren (ohne neue Frage)."""
    s = interview_laden()
    if not s.get("id") or not 0 <= index < len(s["verlauf"]) - 1:
        raise ValueError("Ungültige Frage.")
    if not antwort.strip():
        raise ValueError("Leere Antwort.")
    alt = {k: v for k, v in s["verlauf"][index].items() if k != "uebersprungen"}
    verlauf = [*s["verlauf"][:index], {**alt, "antwort": antwort.strip()}, *s["verlauf"][index + 1:]]
    return _speichern({**s, "verlauf": verlauf, "uebernommen": False})


def auswerten(fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    s = interview_laden()
    beantwortet = [v for v in s["verlauf"] if v.get("antwort")]
    if not s.get("id") or not beantwortet:
        raise ValueError("Noch keine Antworten zum Auswerten.")
    if s["laeuft"]:
        raise ValueError("Die Auswertung läuft schon.")
    fp("Gespräch wird zu einem Suchprofil zusammengefasst …")
    _speichern({**s, "auswertung_laeuft": _jetzt()})
    try:
        prompt = prompts_suche.profil_auswerten(beantwortet, profil_text(), interview._kurzuebersicht(), _heute())
        r = llm.aufrufen(prompt, prompts_suche.PROFIL_SCHEMA, prompts_suche.PROFIL_SYSTEM, db.modell("suche"),
                         schritt="suche_profil")
    finally:
        aktuell = interview_laden()  # zwischenzeitliche Antworten nicht überschreiben
        s = _speichern({k: v for k, v in aktuell.items() if k != "auswertung_laeuft"})
    try:
        vorschlag = normalisieren(r)
    except ValueError as e:
        raise llm.LLMFehler(f"Claude hat ein unvollständiges Profil geliefert ({e}). Bitte noch einmal auswerten.")
    rueckfragen = [str(x) for x in (r.get("rueckfragen") or [])][:3]
    _speichern({**s, "vorschlag": vorschlag, "rueckfragen": rueckfragen, "uebernommen": False})
    fp("Fertig.")
    return {"vorschlag": vorschlag, "rueckfragen": rueckfragen}


def vorschlag_uebernehmen() -> Dict[str, Any]:
    s = interview_laden()
    if not s.get("vorschlag"):
        raise ValueError("Es gibt noch keinen Vorschlag. Bitte zuerst auswerten.")
    p = profil_speichern(s["vorschlag"])
    _speichern({**s, "uebernommen": True})
    return p


def neu_starten() -> Dict[str, Any]:
    """Legt das bisherige Interview unter suche/_alt/ ab und liefert eine frische, ungespeicherte Vorlage."""
    p = _interview_pfad()
    if p.exists():
        if interview_laden()["laeuft"]:
            raise ValueError("Die Auswertung läuft gerade. Bitte kurz warten.")
        alt = SUCHE / "_alt"
        alt.mkdir(parents=True, exist_ok=True)
        shutil.move(str(p), str(alt / f"interview-{datetime.now():%Y%m%d-%H%M%S}.json"))
    return _vorlage()
