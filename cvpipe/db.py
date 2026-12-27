"""Zugriff auf Konfiguration, Stammdaten, Stationen, Regeln und Feedback-Verlauf."""
from __future__ import annotations

import io
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from uuid import uuid4

import yaml
from ruamel.yaml import YAML

ROOT = Path(__file__).resolve().parent.parent
DATEN = ROOT / "daten"
STATIONEN = DATEN / "stationen"
BEWERBUNGEN = ROOT / "bewerbungen"
VORLAGE = ROOT / "vorlage" / "vorlage.docx"
REGELN = DATEN / "regeln.md"
PERSON = DATEN / "person.yaml"
VERLAUF = DATEN / "feedback_verlauf.jsonl"

_rt = YAML()
_rt.preserve_quotes = True
_rt.width = 4096
_rt.indent(mapping=2, sequence=4, offset=2)

ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


MUSTER = ROOT / "muster"
# Persönliche Dateien liegen nicht in Git. Fehlen sie (frischer Klon), kommen sie einmalig aus muster/.
EIGENE = {"config.yaml": "config.yaml", "daten": "daten", "vorlage": "vorlage"}


def einrichten() -> List[str]:
    """Legt fehlende persönliche Dateien aus muster/ an. Überschreibt nie etwas, das schon da ist."""
    neu = []
    for quelle, ziel in EIGENE.items():
        q, z = MUSTER / quelle, ROOT / ziel
        if not q.exists():
            continue
        dateien = [q] if q.is_file() else sorted(p for p in q.rglob("*") if p.is_file())
        for d in dateien:
            zielpfad = z if q.is_file() else z / d.relative_to(q)
            if zielpfad.exists():
                continue
            zielpfad.parent.mkdir(parents=True, exist_ok=True)
            zielpfad.write_bytes(d.read_bytes())
            neu.append(str(zielpfad.relative_to(ROOT)))
    return neu


def config() -> Dict[str, Any]:
    p = ROOT / "config.yaml"
    if not p.exists():
        einrichten()
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


# Einstellungen, die das Einstellungsfenster der Oberfläche ändern darf (Pfad in config.yaml, Art, Beschriftung)
EINSTELLUNGEN = [
    {"pfad": "foto.de", "art": "bool", "titel": "Foto in deutschen Bewerbungen", "standard": True},
    {"pfad": "foto.en", "art": "bool", "titel": "Foto in englischen Bewerbungen", "standard": False},
    {"pfad": "zahlen.europa", "art": ["sparsam", "normal"], "titel": "Zahlen bei europäischen Firmen", "standard": "sparsam"},
    {"pfad": "zahlen.usa", "art": ["sparsam", "normal"], "titel": "Zahlen bei US-Firmen", "standard": "normal"},
    {"pfad": "max_seiten", "art": [1, 2], "titel": "Seiten im Lebenslauf", "standard": 1},
    {"pfad": "anschreiben_anlagenzeile", "art": "bool", "titel": "Zeile „Anlagen“ im Anschreiben", "standard": True},
    {"pfad": "regeln_lernen", "art": "bool", "titel": "Regeln aus Anmerkungen automatisch merken", "standard": True},
    {"pfad": "humanizer.anschreiben", "art": "bool", "titel": "Anschreiben zusätzlich entschärfen (Humanizer)", "standard": True},
    {"pfad": "humanizer.kontakte", "art": "bool", "titel": "Kontaktnachrichten entschärfen (Humanizer)", "standard": True},
    {"pfad": "formular.automatisch", "art": "bool", "titel": "Bewerbungsformulare von selbst vorausfüllen", "standard": True},
    {"pfad": "warteschlange.anschreiben", "art": ["auto", "immer", "nie"], "titel": "Anschreiben in der Warteschlange",
     "standard": "auto", "texte": {"auto": "wenn verlangt", "immer": "immer", "nie": "nie"}},
    {"pfad": "ablauf.parallel_firmen", "art": [1, 2, 3, 4, 5, 8, 15], "titel": "Firmen gleichzeitig vorbereiten", "standard": 2},
    {"pfad": "ablauf.ki_grenze", "art": [50, 60, 70, 80, 90, 95, 100], "titel": "Vorbereiten anhalten ab Claude-Auslastung",
     "standard": 80, "texte": {"50": "50 %", "60": "60 %", "70": "70 %", "80": "80 %", "90": "90 %", "100": "nie"}},
    {"pfad": "ablauf.max_kontakte_top", "art": [2, 3, 4, 5, 6], "titel": "Personen je Topfirma anschreiben", "standard": 4},
    {"pfad": "warteschlange.parallel_links", "art": [1, 2, 3, 4, 5, 8, 15], "titel": "Links gleichzeitig abarbeiten", "standard": 1},
]


def einstellungen() -> List[Dict[str, Any]]:
    cfg = config()
    out = []
    for e in EINSTELLUNGEN:
        wert: Any = cfg
        for teil in e["pfad"].split("."):
            wert = wert.get(teil) if isinstance(wert, dict) else None
        out.append({**e, "wert": e["standard"] if wert is None else wert})
    return out


def einstellung(pfad: str) -> Any:
    """Aktueller Wert einer Einstellung aus EINSTELLUNGEN, sonst ihr Standard."""
    return next(e["wert"] for e in einstellungen() if e["pfad"] == pfad)


def einstellungen_speichern(werte: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ändert nur erlaubte Schlüssel in config.yaml; Kommentare und Reihenfolge bleiben erhalten."""
    erlaubt = {e["pfad"]: e for e in EINSTELLUNGEN}
    p = ROOT / "config.yaml"
    data = _rt.load(p.read_text(encoding="utf-8"))
    for pfad, wert in werte.items():
        e = erlaubt.get(pfad)
        if e is None:
            raise ValueError(f"Unbekannte Einstellung „{pfad}“.")
        if e["art"] == "bool":
            wert = bool(wert)
        elif wert not in e["art"]:
            raise ValueError(f"Ungültiger Wert für „{e['titel']}“.")
        knoten = data
        *weg, letzter = pfad.split(".")
        for teil in weg:
            if knoten.get(teil) is None:
                knoten[teil] = {}
            knoten = knoten[teil]
        knoten[letzter] = wert
    buf = io.StringIO()
    _rt.dump(data, buf)
    p.write_text(buf.getvalue(), encoding="utf-8")
    return einstellungen()


def ersetzen(pfad: Path, text: str) -> None:
    """Schreibt über eine Temp-Datei, damit gleichzeitige Anfragen nie eine halbe Datei lesen."""
    pfad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pfad.with_name(f".{pfad.name}.{uuid4().hex[:8]}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(pfad)


def person() -> Dict[str, Any]:
    if not PERSON.exists():
        einrichten()
    return yaml.safe_load(PERSON.read_text(encoding="utf-8")) or {}


def _norm_date(v: Any) -> Optional[str]:
    """YAML liest 2026-04 als String, 2026-04-01 als date – beides auf JJJJ-MM normalisieren."""
    if v is None or v == "":
        return None
    if hasattr(v, "strftime"):
        return v.strftime("%Y-%m")
    return str(v)


def abgeschlossen(station: Dict[str, Any]) -> bool:
    """Ausbildung oder Station ist vorbei: ausdrücklich `abgeschlossen: true` oder Ende vor dem laufenden Monat."""
    if station.get("abgeschlossen") is not None:
        return bool(station["abgeschlossen"])
    ende = _norm_date(station.get("ende"))
    return bool(ende) and ende < datetime.now().strftime("%Y-%m")


def stationen(nur_aktiv: bool = False) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    for f in sorted(STATIONEN.glob("*.yaml")):
        try:
            d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        except yaml.YAMLError as e:  # kaputte Datei nicht die ganze Pipeline crashen lassen
            print(f"[warnung] {f.name} ist kein gültiges YAML: {e}")
            continue
        sid = d.get("id") or f.stem
        d["id"] = sid
        d["start"] = _norm_date(d.get("start"))
        d["ende"] = _norm_date(d.get("ende"))
        d.setdefault("aktiv", True)
        d["fakten"] = d.get("fakten") or []
        if nur_aktiv and not d["aktiv"]:
            continue
        out[sid] = d
    return out


def station_rohtext(sid: str) -> str:
    return (STATIONEN / f"{sid}.yaml").read_text(encoding="utf-8")


def station_speichern(yaml_text: str, alte_id: Optional[str] = None) -> str:
    """Prüft YAML und speichert es. Gibt die Station-ID zurück."""
    d = yaml.safe_load(yaml_text)
    if not isinstance(d, dict):
        raise ValueError("Die Station muss ein YAML-Objekt sein.")
    sid = d.get("id")
    if not sid or not ID_RE.match(str(sid)):
        raise ValueError("Feld 'id' fehlt oder enthält ungültige Zeichen (nur a-z, 0-9, Bindestrich).")
    for feld in ("kategorie", "titel"):
        if feld not in d:
            raise ValueError(f"Pflichtfeld '{feld}' fehlt.")
    ids = [f.get("id") for f in (d.get("fakten") or []) if isinstance(f, dict)]
    if len(ids) != len(set(ids)) or any(not i for i in ids):
        raise ValueError("Jeder Fakt braucht eine eindeutige 'id'.")
    (STATIONEN / f"{sid}.yaml").write_text(yaml_text.rstrip() + "\n", encoding="utf-8")
    if alte_id and alte_id != sid and (STATIONEN / f"{alte_id}.yaml").exists():
        (STATIONEN / f"{alte_id}.yaml").unlink()
    return str(sid)


def station_patch(sid: str, aktion: str, fakt_id: Optional[str], feld: Optional[str], text: str) -> str:
    """Wendet eine kleine Datenkorrektur an und erhält dabei Kommentare/Formatierung der YAML-Datei."""
    pfad = STATIONEN / f"{sid}.yaml"
    if not pfad.exists():
        raise ValueError(f"Station '{sid}' gibt es nicht.")
    data = _rt.load(pfad.read_text(encoding="utf-8"))
    fakten = data.get("fakten")
    if fakten is None:
        data["fakten"] = fakten = []
    if aktion == "fakt_hinzufuegen":
        vorhanden = [f.get("id") for f in fakten]
        neu = fakt_id if fakt_id and fakt_id != "neu" and fakt_id not in vorhanden and ID_RE.match(str(fakt_id)) \
            else _neue_fakt_id(text, vorhanden)
        fakten.append({"id": neu, "text": text})
        info = f"Fakt '{neu}' zu {sid} hinzugefügt"
    elif aktion == "fakt_aendern":
        for f in fakten:
            if f.get("id") == fakt_id:
                f["text"] = text
                break
        else:
            raise ValueError(f"Fakt '{fakt_id}' in '{sid}' nicht gefunden.")
        info = f"Fakt '{sid}.{fakt_id}' geändert"
    elif aktion == "feld_aendern":
        if not feld:
            raise ValueError("Feldname fehlt.")
        teile = feld.split(".")
        ziel = data
        for t in teile[:-1]:
            if t not in ziel or ziel[t] is None:
                ziel[t] = {}
            ziel = ziel[t]
        ziel[teile[-1]] = text
        info = f"Feld '{feld}' in {sid} geändert"
    else:
        raise ValueError(f"Unbekannte Aktion '{aktion}'.")
    buf = io.StringIO()
    _rt.dump(data, buf)
    pfad.write_text(buf.getvalue(), encoding="utf-8")
    return info


def _neue_fakt_id(text: str, vorhandene: List[str]) -> str:
    basis = re.sub(r"[^a-z0-9]+", "-", text.lower())[:24].strip("-") or "fakt"
    kandidat, i = basis, 2
    while kandidat in vorhandene:
        kandidat = f"{basis}-{i}"
        i += 1
    return kandidat


REGELN_ANSCHREIBEN = DATEN / "regeln_anschreiben.md"


def regeln(art: str = "cv") -> str:
    p = REGELN_ANSCHREIBEN if art == "anschreiben" else REGELN
    return p.read_text(encoding="utf-8") if p.exists() else ""


def regel_anhaengen(text: str, art: str = "cv") -> None:
    datum = datetime.now().strftime("%Y-%m-%d")
    p = REGELN_ANSCHREIBEN if art == "anschreiben" else REGELN
    with p.open("a", encoding="utf-8") as f:
        f.write(f"- {text.strip()}  <!-- {datum} -->\n")


def gelernte_regeln() -> str:
    """Alle gelernten Regeln aus beiden Dateien als Liste, ohne Datumsvermerke (für die Prüfung auf Doppelte im Prompt)."""
    zeilen = []
    for art in ("cv", "anschreiben"):
        _, _, gelernt = regeln(art).partition("## Gelernte Regeln")
        zeilen += [re.sub(r"\s*<!--.*?-->", "", z).strip() for z in gelernt.splitlines()[1:] if z.strip().startswith("-")]
    return "\n".join(dict.fromkeys(zeilen))


def verlauf_anhaengen(eintrag: Dict[str, Any]) -> None:
    eintrag = {"datum": datetime.now().isoformat(timespec="seconds"), **eintrag}
    with VERLAUF.open("a", encoding="utf-8") as f:
        f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")


def verlauf(n: int = 40) -> List[Dict[str, Any]]:
    if not VERLAUF.exists():
        return []
    zeilen = [z for z in VERLAUF.read_text(encoding="utf-8").splitlines() if z.strip()]
    out = []
    for z in zeilen[-n:]:
        try:
            out.append(json.loads(z))
        except json.JSONDecodeError:
            pass
    return out


def fakt_ids(st: Dict[str, Dict[str, Any]]) -> set:
    ids = set()
    for sid, s in st.items():
        ids.add(f"{sid}.beschreibung")
        ids.add(f"{sid}.rahmen")
        ids.add(f"{sid}.titel")
        for f in s.get("fakten") or []:
            if isinstance(f, dict) and f.get("id"):
                ids.add(f"{sid}.{f['id']}")
    return ids


def fuer_prompt(st: Dict[str, Dict[str, Any]]) -> str:
    """Stationen kompakt als YAML für den Prompt."""
    teile = []
    for sid, s in st.items():
        s = {k: v for k, v in s.items() if k != "aktiv"}
        teile.append(yaml.safe_dump(s, allow_unicode=True, sort_keys=False, width=200))
    return "\n---\n".join(teile)


# ---------------------------------------------------------------- Interviews & Kenntnisse

INTERVIEWS = DATEN / "interviews"


def interview_fragen() -> Dict[str, Any]:
    p = DATEN / "interview_fragen.yaml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


def alle_stationen_roh() -> str:
    teile = []
    for f in sorted(STATIONEN.glob("*.yaml")):
        teile.append(f"# Datei: {f.name}\n" + f.read_text(encoding="utf-8"))
    return "\n---\n".join(teile)


def kenntnisse_hinzufuegen(neue: List[Dict[str, Any]]) -> List[str]:
    """Hängt Kenntnisse an person.yaml an (Kommentare bleiben erhalten). Doppelte Namen werden übersprungen."""
    data = _rt.load(PERSON.read_text(encoding="utf-8"))
    liste = data.get("kenntnisse")
    if liste is None:
        data["kenntnisse"] = liste = []
    vorhanden = {str(k.get("name", "")).lower() for k in liste}
    for k in liste:
        vorhanden.update(str(a).lower() for a in (k.get("alias") or []))
    hinzu = []
    for k in neue:
        name = str(k.get("name", "")).strip()
        if not name or name.lower() in vorhanden:
            continue
        eintrag = {"name": name}
        for feld in ("kategorie", "niveau", "kontext", "details"):
            if k.get(feld):
                eintrag[feld] = k[feld]
        liste.append(eintrag)
        vorhanden.add(name.lower())
        hinzu.append(name)
    buf = io.StringIO()
    _rt.dump(data, buf)
    PERSON.write_text(buf.getvalue(), encoding="utf-8")
    return hinzu


# ---------------------------------------------------------------- Stationen als Objekt (für Formulare)

OPTIONALE_FELDER = {"untertitel", "organisation", "ort", "note", "start", "ende", "rahmen", "beschreibung", "cv_beispiele",
                    "ergebnis", "hinweis", "werkzeuge", "kompetenzen"}


def station_obj(sid: str) -> Dict[str, Any]:
    d = yaml.safe_load(station_rohtext(sid)) or {}
    for k in ("start", "ende"):
        if k in d:
            d[k] = _norm_date(d[k])
    return _json_tauglich(d)


def _json_tauglich(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _json_tauglich(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_json_tauglich(v) for v in x]
    if hasattr(x, "isoformat"):
        return x.isoformat()
    return x


def _bereinigen(obj: Any, schluessel: str = "") -> Any:
    """Leere optionale Felder entfernen, Listen/Strings säubern."""
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            v = _bereinigen(v, k)
            if k in OPTIONALE_FELDER and (v is None or v == "" or v == [] or v == {}):
                continue
            out[k] = v
        return out
    if isinstance(obj, list):
        return [_bereinigen(v) for v in obj if not (isinstance(v, str) and not v.strip())]
    if isinstance(obj, str):
        return obj.strip() if "\n" not in obj else obj.rstrip() + "\n"
    return obj


def _skalar(v: Any) -> Any:
    from ruamel.yaml.scalarstring import LiteralScalarString
    if isinstance(v, str) and "\n" in v.strip():
        return LiteralScalarString(v if v.endswith("\n") else v + "\n")
    return v


REIHENFOLGE = ["id", "aktiv", "kategorie", "titel", "untertitel", "organisation", "ort", "note", "start", "ende", "rahmen",
               "beschreibung", "fakten", "cv_beispiele", "text", "werkzeuge", "kompetenzen", "ergebnis", "hinweis",
               "de", "en"]


def _einfuegen(ziel: Any, k: str, v: Any) -> None:
    """Neuen Schlüssel an der üblichen Position einfügen (statt ans Ende)."""
    if k not in REIHENFOLGE or not hasattr(ziel, "insert"):
        ziel[k] = v
        return
    rang = REIHENFOLGE.index(k)
    pos = 0
    for i, vorhanden in enumerate(ziel.keys()):
        if vorhanden in REIHENFOLGE and REIHENFOLGE.index(vorhanden) < rang:
            pos = i + 1
    ziel.insert(pos, k, v)


def _merge(ziel: Any, quelle: Dict[str, Any]) -> None:
    for k in list(ziel.keys()):
        if k not in quelle:
            del ziel[k]
    for k, v in quelle.items():
        alt = ziel.get(k)
        if k not in ziel:
            if k == "fakten" and isinstance(v, list):
                _einfuegen(ziel, k, _merge_fakten([], v))
            else:
                _einfuegen(ziel, k, _skalar(v) if not isinstance(v, dict) else v)
            continue
        if k == "fakten" and isinstance(v, list):
            ziel[k] = _merge_fakten(alt or [], v)
        elif isinstance(v, dict) and isinstance(alt, dict):
            _merge(alt, v)
        elif isinstance(v, list) and isinstance(alt, list) and list(alt) == v:
            continue
        elif alt != v:
            ziel[k] = _skalar(v) if not isinstance(v, dict) else v


def _merge_fakten(alt: Any, neu: List[Dict[str, Any]]) -> Any:
    from ruamel.yaml.comments import CommentedMap, CommentedSeq
    vorhanden = {f.get("id"): f for f in alt if isinstance(f, dict)}
    seq = alt if isinstance(alt, CommentedSeq) else CommentedSeq()
    ergebnis = []
    for f in neu:
        if f.get("id") in vorhanden:
            m = vorhanden[f["id"]]
            _merge(m, f)
            ergebnis.append(m)
        else:
            m = CommentedMap()
            for k, v in f.items():
                m[k] = _skalar(v)
            ergebnis.append(m)
    del seq[:]
    seq.extend(ergebnis)
    return seq


def _neue_station_id(obj: Dict[str, Any]) -> str:
    """Kurz-ID aus Titel und Organisation, mit Zähler, falls es sie schon gibt."""
    text = f"{(obj.get('titel') or {}).get('de') or ''} {obj.get('organisation') or ''}".lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        text = text.replace(a, b)
    basis = re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:40].strip("-") or "station"
    return next(k for k in (basis, *(f"{basis}-{n}" for n in range(2, 1000))) if not (STATIONEN / f"{k}.yaml").exists())


def station_speichern_obj(obj: Dict[str, Any], alte_id: Optional[str] = None) -> str:
    """Speichert eine Station aus einem Formular/LLM-Objekt; Kommentare der bestehenden Datei bleiben erhalten."""
    obj = _bereinigen(obj)
    for f in obj.get("fakten") or []:
        if not f.get("id"):
            f["id"] = _neue_fakt_id(f.get("text", ""), [x.get("id") for x in obj.get("fakten") or []])
    sid = str(obj.get("id") or "") or _neue_station_id(obj)
    obj = {**obj, "id": sid}
    if not ID_RE.match(sid):
        raise ValueError("ID fehlt oder enthält ungültige Zeichen (nur a-z, 0-9, Bindestrich).")
    quelle_id = alte_id if alte_id and (STATIONEN / f"{alte_id}.yaml").exists() else sid
    pfad = STATIONEN / f"{quelle_id}.yaml"
    if pfad.exists():
        data = _rt.load(pfad.read_text(encoding="utf-8"))
        _merge(data, obj)
    else:
        from ruamel.yaml.comments import CommentedMap
        data = CommentedMap()
        _merge(data, obj)
    buf = io.StringIO()
    _rt.dump(data, buf)
    return station_speichern(buf.getvalue(), alte_id)


# ---------------------------------------------------------------- Vollständigkeit einer Station

def _hat_text(v: Any) -> bool:
    t = str(v or "").strip()
    return bool(t) and not t.upper().startswith("TODO")


def vollstaendigkeit(s: Dict[str, Any]) -> Dict[str, Any]:
    """Grobe, nachvollziehbare Einschätzung, ob eine Station genug Material für starke Lebensläufe hat.
    Liefert score (0–100), stufe (luecken|mittel|gut) und die fehlenden Punkte."""
    kat = s.get("kategorie")
    fakten = [f for f in (s.get("fakten") or []) if isinstance(f, dict) and str(f.get("text", "")).strip()]
    titel = s.get("titel") or {}
    texte = " ".join([str(s.get("rahmen") or ""), str(s.get("beschreibung") or "")] +
                     [f"{f.get('text', '')} {f.get('ergebnis') or ''}" for f in fakten])
    todo = "TODO" in texte.upper() or any("TODO" in str(f.get("hinweis") or "").upper() for f in fakten)
    zahlen = bool(re.search(r"\d", re.sub(r"\b(19|20)\d\d\b", "", texte)))
    checks: List[tuple] = [
        ("Zeitraum", 1.0 if s.get("start") else 0.0, 15),
        ("Titel auf Deutsch und Englisch", 1.0 if titel.get("de") and titel.get("en") else 0.0, 5),
    ]
    if kat in ("arbeit", "projekt"):
        soll = 4
        checks += [
            ("Rahmen (Umfang, Team, Vertragsart)", 1.0 if _hat_text(s.get("rahmen")) else 0.0, 10),
            ("Beschreibung / Kontext", 1.0 if _hat_text(s.get("beschreibung")) else 0.0, 10),
            (f"mind. {soll} konkrete Fakten", min(1.0, len(fakten) / soll), 25),
            ("Werkzeuge / Methoden", 1.0 if any(f.get("werkzeuge") for f in fakten) else 0.0, 15),
            ("Ergebnisse oder Zahlen", 1.0 if any(f.get("ergebnis") for f in fakten) or zahlen else 0.0, 20),
        ]
    elif kat == "ausbildung":
        soll = 2
        checks += [
            (f"mind. {soll} Fakten (Schwerpunkte, Projekte, Arbeiten)", min(1.0, len(fakten) / soll), 40),
            ("Note oder Ergebnis", 1.0 if zahlen or s.get("note") or re.search(r"note|grade", str(s.get("untertitel") or ""), re.I) else 0.0, 20),
            ("Beschreibung / Rahmen", 1.0 if _hat_text(s.get("beschreibung")) or _hat_text(s.get("rahmen")) else 0.0, 10),
        ]
    else:  # engagement, auszeichnung
        checks += [
            ("mind. 1 Fakt: was genau du gemacht hast", min(1.0, float(len(fakten))), 45),
            ("Beschreibung / Rahmen", 1.0 if _hat_text(s.get("beschreibung")) or _hat_text(s.get("rahmen")) else 0.0, 20),
            ("Umfang oder Ergebnis (Zahlen)", 1.0 if zahlen or any(f.get("ergebnis") for f in fakten) else 0.0, 10),
        ]
    checks.append(("Offene TODO-Hinweise klären", 0.0 if todo else 1.0, 10))
    gesamt = sum(g for _, _, g in checks)
    score = round(100 * sum(w * g for _, w, g in checks) / gesamt)
    fehlt = [name for name, w, _ in checks if w < 1.0]
    stufe = "gut" if score >= 80 else "mittel" if score >= 50 else "luecken"
    return {"score": score, "stufe": stufe, "fehlt": fehlt}



# ---------------------------------------------------------------- Modelle je Aufgabe & Verbrauch

MODELL_STANDARD = {
    "analyse": "claude-sonnet-5-6",      # Stellenanzeige auswerten
    "lebenslauf": "claude-opus-5-6",     # Lebenslauf zusammenstellen (Qualität zählt hier am meisten)
    "anschreiben": "claude-opus-5-6",    # Anschreiben + E-Mail schreiben
    "feedback": "claude-sonnet-5-6",     # Feedback umsetzen (Lebenslauf und Anschreiben)
    "auswertung": "claude-sonnet-5-6",   # Interviews/Freitext in die Datenbank übertragen
    "interview": "claude-sonnet-5-6",    # Interviewfragen
    "kleinkram": "claude-sonnet-5-6",    # Reparieren, Kürzen, Auffüllen, „Mit Claude ändern“
    "dokumente": "claude-sonnet-5-6",    # hochgeladene Dokumente lesen
    "humanizer": "claude-sonnet-5-6",    # Anschreiben/E-Mail nach dem Humanizer-Skill überarbeiten
    "suche": "claude-sonnet-5-6",        # Suchinterview, Suchprofil, Bewertung von Treffern, Geschmack
    "entdecken": "claude-sonnet-5-6",    # Websuche nach Firmen (Initiativ und ähnliche Firmen)
    "kontakte": "claude-sonnet-5-6",     # Ansprechpartner recherchieren, Kontaktnachrichten schreiben
    "abgleich": "claude-haiku-5-5",      # Warteschlange: passenden vorhandenen Lebenslauf für eine neue Stelle wählen
}
EFFORT_STANDARD = {"abgleich": "low", "interview": "low", "kleinkram": "low", "suche": "low", "entdecken": "low", "kontakte": "low"}


def modell(rolle: str) -> str:
    m = config().get("modelle") or {}
    if rolle in m:
        return str(m[rolle])
    if rolle in ("lebenslauf", "anschreiben") and m.get("erstellen"):  # ältere config.yaml
        return str(m["erstellen"])
    return MODELL_STANDARD.get(rolle, "claude-sonnet-5-6")


def effort(rolle: str) -> Optional[str]:
    e = config().get("effort") or {}
    return e.get(rolle, EFFORT_STANDARD.get(rolle))


NUTZUNG = DATEN / "nutzung.jsonl"


def nutzung_loggen(eintrag: Dict[str, Any]) -> None:
    eintrag = {"zeit": datetime.now().isoformat(timespec="seconds"), **eintrag}
    with NUTZUNG.open("a", encoding="utf-8") as f:
        f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")


def nutzung(tage: int = 7) -> List[Dict[str, Any]]:
    if not NUTZUNG.exists():
        return []
    grenze = datetime.now().timestamp() - tage * 86400
    out = []
    for z in NUTZUNG.read_text(encoding="utf-8").splitlines():
        try:
            e = json.loads(z)
            if datetime.fromisoformat(e["zeit"]).timestamp() >= grenze:
                out.append(e)
        except (ValueError, KeyError):
            continue
    return out


# ---------------------------------------------------------------- Gruppen (z. B. mehrere Kellnerjobs zusammenfassen)

GRUPPEN = DATEN / "gruppen.yaml"


def gruppen() -> Dict[str, Dict[str, Any]]:
    """id → {id, titel{de,en}, untertitel{de,en}?, stationen[], zeitraeume_einzeln?}"""
    if not GRUPPEN.exists():
        return {}
    try:
        liste = yaml.safe_load(GRUPPEN.read_text(encoding="utf-8")) or []
    except yaml.YAMLError:
        return {}
    return {str(g["id"]): g for g in liste if isinstance(g, dict) and g.get("id")}


def gruppen_speichern(liste: List[Dict[str, Any]]) -> None:
    sauber = []
    for g in liste:
        gid = str(g.get("id", "")).strip()
        if not ID_RE.match(gid):
            raise ValueError(f"Ungültige Gruppen-ID „{gid}“ (nur a–z, 0–9, Bindestrich).")
        mitglieder = [s for s in g.get("stationen", []) if s]
        if len(mitglieder) < 2:
            raise ValueError(f"Gruppe „{gid}“ braucht mindestens zwei Stationen.")
        eintrag = {"id": gid, "titel": {"de": g.get("titel", {}).get("de", ""), "en": g.get("titel", {}).get("en", "")},
                   "stationen": mitglieder}
        if any((g.get("untertitel") or {}).values()):
            eintrag["untertitel"] = g["untertitel"]
        if g.get("zeitraeume_einzeln"):  # einzelne Zeiträume statt Gesamtzeitraum, wenn große Lücken dazwischen liegen
            eintrag["zeitraeume_einzeln"] = True
        sauber.append(eintrag)
    kopf = "# Gruppen: ähnliche Stationen, die im Lebenslauf zu EINEM Eintrag zusammengefasst werden dürfen\n" \
           "# (z. B. mehrere Kellnerjobs → „Kellner in verschiedenen Restaurants“). Die KI entscheidet je Stelle.\n"
    GRUPPEN.write_text(kopf + yaml.safe_dump(sauber, allow_unicode=True, sort_keys=False), encoding="utf-8")


def umfang() -> Dict[str, int]:
    u = config().get("umfang") or {}
    return {"woerter_pro_punkt": int(u.get("woerter_pro_punkt", 22)),
            "woerter_pro_station": int(u.get("woerter_pro_station", 60)),
            "punkte_pro_station": int(u.get("punkte_pro_station", 4)),
            # wichtigste Stationen (Eintrag prio 1) dürfen mehr Platz bekommen (Harvard: Relevantes ausführlicher)
            "woerter_pro_station_prio1": int(u.get("woerter_pro_station_prio1", 90)),
            "punkte_pro_station_prio1": int(u.get("punkte_pro_station_prio1", 5))}


# ---------------------------------------------------------------- Automatische Daten-Updates beim Start

SUCHE_PHASE4 = [  # (Schlüssel, Zeile) für den Block „suche“
    ("geschmack_alle", "  geschmack_alle: 10            # nach so vielen neuen Urteilen (Merken, Top, Passt nicht) fasst Claude deine Vorlieben neu zusammen"),
    ("websuche_max_runden", "  websuche_max_runden: 12       # Obergrenze für Werkzeug-Runden bei der Websuche"),
    ("nachfassen_tage", "  nachfassen_tage: 7            # Kontakte: nach so vielen Tagen ohne Antwort ans Nachfassen erinnern"),
    ("notiz_max_zeichen", "  notiz_max_zeichen: 300        # Länge der Nachricht zur Vernetzungsanfrage (kostenloses LinkedIn oft nur 200)"),
    ("kaltmail_max_woerter", "  kaltmail_max_woerter: 90      # Kaltmail an eine Person: höchstens so viele Wörter, ohne Anhang"),
    ("initiativ_anzahl", "  initiativ_anzahl: 10          # so viele Firmen sucht eine Firmensuche für Initiativbewerbungen höchstens"),
    ("websuche_seiten_abrufen", "  websuche_seiten_abrufen: false   # true = Claude darf ganze Seiten laden (gründlicher, deutlich mehr Tokens)"),
]


ABLAUF_BLOCK = """
# Ablauf je Firma (Reiter „Heute“): Reihenfolge von Kaltmail und Bewerbung, Fristen in Tagen
ablauf:
  kontakt_zuerst_tage: 4      # Scale-up, Konzern, Big Tech, Beratung: so lange auf die Kaltmail warten, dann trotzdem bewerben
  initiativ_tage: 14          # Initiativ: so lange nach der ersten Kaltmail warten, dann Initiativbewerbung
  max_kontakte: 2             # so viele Personen je Firma höchstens anschreiben, nacheinander
  aus_warteschlange: true     # Links aus der Warteschlange bekommen automatisch einen Ablauf
"""


def _suche_phase4(cfg: Path) -> List[str]:
    """Stellensuche Phase 4: Modell und Denkaufwand fürs Entdecken, Grenzen für Geschmack und Websuche."""
    meldungen = []
    text = cfg.read_text(encoding="utf-8")
    if "\nmodelle:" in text and "\n  entdecken:" not in text:
        text = text.replace("\nmodelle:\n", "\nmodelle:\n  entdecken: claude-sonnet-5-6     # Stellensuche: Firmen per Websuche entdecken\n", 1)
        meldungen.append("config.yaml: Modell fürs Entdecken von Firmen ergänzt")
    if "\neffort:" in text and not re.search(r"\neffort:\n(  [^\n]*\n)*  entdecken:", text):
        text = text.replace("\neffort:\n", "\neffort:\n  entdecken: low\n", 1)
    if "\nmodelle:" in text and "\n  kontakte:" not in text:
        text = text.replace("\nmodelle:\n", "\nmodelle:\n  kontakte: claude-sonnet-5-6      # Stellensuche: Ansprechpartner und Kontaktnachrichten\n", 1)
        meldungen.append("config.yaml: Modell für Kontakte ergänzt")
    if "\neffort:" in text and not re.search(r"\neffort:\n(  [^\n]*\n)*  kontakte:", text):
        text = text.replace("\neffort:\n", "\neffort:\n  kontakte: low   # nur für die Recherche, Nachrichten mit normalem Denkaufwand\n", 1)
    fehlend = [zeile for schluessel, zeile in SUCHE_PHASE4 if f"\n  {schluessel}:" not in text]
    if "\nsuche:\n" in text and fehlend:
        text = text.replace("\nsuche:\n", "\nsuche:\n" + "\n".join(fehlend) + "\n", 1)
        meldungen.append("config.yaml: Einstellungen der Stellensuche ergänzt (" + ", ".join(z.split(":")[0].strip() for z in fehlend) + ")")
    cfg.write_text(text, encoding="utf-8")
    return meldungen


FORMULAR_BLOCK = """
# Bewerbungsformulare im Hintergrund vorausfüllen, sobald eine Bewerbung zum Abschicken bereit ist (abgeschickt wird nie)
formular:
  automatisch: true
"""

WARTESCHLANGE_BLOCK = """
# Warteschlange: Anschreiben auto (nur wenn die Anzeige eins verlangt) | immer | nie
warteschlange:
  anschreiben: auto
"""

CODEX_BLOCK = """# Codex CLI übernimmt bei einem Claude-Abo-Limit über die lokale ChatGPT-Anmeldung.
codex:
  befehl: codex
  modell: null  # fest für alle Aufgaben; null = je Aufgabe nach codex.modelle
"""


CODEX_MODELLE_ZEILEN = """  modelle:      # je nach Claude-Modell der Aufgabe (siehe modelle: oben)
    opus: gpt-6.3-astra     # Lebenslauf, Anschreiben
    sonnet: gpt-6.1-terra   # Firmen vorbereiten, Kontakte, Analyse, Humanizer
    haiku: gpt-6-luna       # Abgleich in der Warteschlange
  effort: medium  # Denkaufwand bei Codex, wenn die Aufgabe keinen eigenen hat (effort: oben)
"""


def _codex_modelle_ergaenzen(cfg: Path) -> List[str]:
    """Ältere config.yaml: Codex-Modelle je Aufgabe direkt unter „codex:“ nachtragen, vorhandene Werte bleiben."""
    text = cfg.read_text(encoding="utf-8")
    kopf = re.search(r"^codex\s*:[^\n]*\n", text, re.M)
    if not kopf:
        return []
    block = re.match(r"(?:[ \t]+[^\n]*\n|[ \t]*\n)*", text[kopf.end():]).group(0)
    if re.search(r"^[ \t]+modelle\s*:", block, re.M):
        return []
    zeilen = CODEX_MODELLE_ZEILEN if not re.search(r"^[ \t]+effort\s*:", block, re.M) else \
        "".join(z + "\n" for z in CODEX_MODELLE_ZEILEN.splitlines() if not z.startswith("  effort"))
    cfg.write_text(text[:kopf.end()] + zeilen + text[kopf.end():], encoding="utf-8")
    return ["config.yaml: Codex-Modelle je Aufgabe ergänzt (Astra, Terra, Luna)"]


def migrieren() -> List[str]:
    """Bringt config.yaml und daten/ auf den aktuellen Stand, ohne Vorhandenes zu ändern. Läuft bei jedem Start (idempotent)."""
    meldungen = [f"{p} aus muster/ angelegt" for p in einrichten()]
    cfg = ROOT / "config.yaml"
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\numfang:" not in text:
            cfg.write_text(text.rstrip() + """

# Länge je Station (Harvard-Leitfaden: knapp, konkret, eine Seite)
umfang:
  woerter_pro_punkt: 22     # max. Wörter je Stichpunkt
  woerter_pro_station: 60   # max. Wörter je Station insgesamt
  punkte_pro_station: 4     # max. Stichpunkte je Station
zeilen_pro_seite: 46        # Schätzung, falls kein PDF erzeugt werden kann
""", encoding="utf-8")
            meldungen.append("config.yaml: Block „umfang“ ergänzt")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nhumanizer:" not in text:
            cfg.write_text(text.rstrip() + """

# Humanizer-Skill: Anschreiben und E-Mail in einem zweiten Durchgang von typischen KI-Mustern befreien
humanizer:
  anschreiben: true
""", encoding="utf-8")
            meldungen.append("config.yaml: Humanizer für Anschreiben eingeschaltet")
        if "\n  humanizer:" not in text and "\nmodelle:" in text:
            text = cfg.read_text(encoding="utf-8")
            text = text.replace("\nmodelle:\n", "\nmodelle:\n  humanizer: claude-sonnet-5-6     # Anschreiben/E-Mail nach dem Humanizer-Skill überarbeiten\n", 1)
            cfg.write_text(text, encoding="utf-8")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\numfang:" in text and "woerter_pro_station_prio1" not in text:
            text = re.sub(r"(\n  punkte_pro_station:[^\n]*)", r"""\1
  woerter_pro_station_prio1: 90   # wichtigste Stationen (Eintrag prio 1) dürfen ausführlicher sein
  punkte_pro_station_prio1: 5""", text, count=1)
            cfg.write_text(text, encoding="utf-8")
            meldungen.append("config.yaml: Wortbudget für die wichtigsten Stationen ergänzt")
        if "\nzahlen:" not in text:
            cfg.write_text(text.rstrip() + """

# Zahlen im Lebenslauf/Anschreiben je Region des Arbeitgebers.
# sparsam = nur exakte, sichere Zahlen (Note, Dauer, Teamgröße) und nur, wenn sie wirklich etwas aussagen; keine Schätzungen
# normal  = Ergebnisse beziffern, wo die Daten es hergeben (üblich in den USA)
zahlen:
  europa: sparsam
  usa: normal
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellung „zahlen“ ergänzt")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nfoto:" not in text:
            cfg.write_text(text.rstrip() + """

# Bewerbungsfoto je Sprache. International (englisch) ist ein Lebenslauf ohne Foto Standard
# (Harvard-Leitfaden, US-Antidiskriminierungsregeln); in Deutschland ist es üblich.
foto:
  de: true
  en: false
# Kenntnisse als „Label: Werte“ in einer Zeile (gut für Bewerbungsportale/ATS).
# true = alte Darstellung mit Tabulator-Spalte (sieht ordentlicher aus, ATS trennen aber Label und Werte)
kenntnisse_tabulator: false
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellungen „foto“ und „kenntnisse_tabulator“ ergänzt")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\ngestaltung:" not in text:
            cfg.write_text(text.rstrip() + """

# Gestaltung neu erzeugter Dateien (die Vorlagen in vorlage/ bleiben unverändert). Zeile löschen = wie in der Vorlage.
gestaltung:
  ueberschrift_farbe: "37AE2A"   # Abschnittsüberschriften im Lebenslauf (Vorlage: 00BC00)
  foto_abstand_oben_mm: 11.1     # Foto im Kopf von Lebenslauf und Anschreiben, Abstand zur Blattoberkante (Vorlage: 8.5)
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellung „gestaltung“ ergänzt (Überschriftenfarbe, Fotoposition)")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nzeitzone:" not in text:
            cfg.write_text(text.rstrip() + """

# Zeitzone für das Datum im Anschreiben (Sitz des Unternehmens, nicht die Uhr des Rechners, z. B. bei Arbeit aus dem Ausland)
zeitzone: Europe/Berlin
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellung „zeitzone“ ergänzt (Datum im Anschreiben)")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nregeln_lernen:" not in text:
            cfg.write_text(text.rstrip() + """

# Allgemeine Entscheidungen aus Anmerkungen ohne Rückfrage als Regel merken (false = aus)
regeln_lernen: true
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellung „regeln_lernen“ ergänzt")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nanschreiben_anlagenzeile:" not in text:
            cfg.write_text(text.rstrip() + """

# Zeile „Anlagen“ unter dem Anschreiben (false = nie, außer eine Anmerkung verlangt sie)
anschreiben_anlagenzeile: true
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellung „anschreiben_anlagenzeile“ ergänzt")
    except OSError:
        pass
    if not GRUPPEN.exists():
        GRUPPEN.parent.mkdir(parents=True, exist_ok=True)
        GRUPPEN.write_text("# Gruppen ähnlicher Stationen – in der Oberfläche unter Daten → Zusammenfassungen pflegen.\n[]\n",
                           encoding="utf-8")
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nmodelle:" in text and "\n  suche:" not in text:
            text = text.replace("\nmodelle:\n", "\nmodelle:\n  suche: claude-sonnet-5-6         # Stellensuche: Suchinterview, Suchprofil, Bewertung\n", 1)
            cfg.write_text(text, encoding="utf-8")
            meldungen.append("config.yaml: Modell für die Stellensuche ergänzt")
        if "\neffort:" in text and not re.search(r"\neffort:\n(  [^\n]*\n)*  suche:", text):
            text = text.replace("\neffort:\n", "\neffort:\n  suche: low\n", 1)
            cfg.write_text(text, encoding="utf-8")
            meldungen.append("config.yaml: Denkaufwand für die Stellensuche ergänzt")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nsuche:" not in text:
            cfg.write_text(text.rstrip() + """

# Stellensuche: Quellen und Grenzen (Profil, Treffer und Firmen liegen in suche/, nicht in Git)
suche:
  quellen: [arbeitsagentur, arbeitnow, firmen]   # welche Quellen ein Suchlauf abfragt; „linkedin“ geht auch, LinkedIn verbietet automatisches Abrufen aber (siehe README)
  max_alter_tage: 45            # ältere Anzeigen werden ignoriert
  ba_max: 50                    # Treffer je Suchbegriff bei der Arbeitsagentur
  arbeitnow_seiten: 3           # Arbeitnow hat keine Suche: so viele Seiten mit je 300 neuesten Anzeigen
  linkedin_ort: Germany         # Ort für die LinkedIn-Gastsuche (ohne Login)
  linkedin_max_seiten: 2        # je Suchbegriff, etwa 10 Treffer pro Seite
  linkedin_pause_sekunden: 2    # Pause zwischen zwei LinkedIn-Anfragen
""", encoding="utf-8")
            meldungen.append("config.yaml: Einstellungen für die Stellensuche ergänzt")
        text = cfg.read_text(encoding="utf-8")
        if "\nsuche:\n" in text and "paket_groesse:" not in text:
            text = text.replace("\nsuche:\n", """
suche:
  paket_groesse: 25             # Treffer je Bewertungsaufruf (Claude)
  max_treffer_pro_lauf: 100     # mehr werden pro Klick nicht bewertet, der Rest beim nächsten Klick
""", 1)
            cfg.write_text(text, encoding="utf-8")
            meldungen.append("config.yaml: Grenzen für die Bewertung der Treffer ergänzt")
        meldungen += _suche_phase4(cfg)
        text = cfg.read_text(encoding="utf-8")
        if "\nhumanizer:\n" in text and not re.search(r"\nhumanizer:\n(  [^\n]*\n)*  kontakte:", text):
            text = text.replace("\nhumanizer:\n", "\nhumanizer:\n  kontakte: true          # Kontaktnachrichten (LinkedIn, E-Mail) ebenfalls überarbeiten\n", 1)
            cfg.write_text(text, encoding="utf-8")
            meldungen.append("config.yaml: Humanizer für Kontaktnachrichten eingeschaltet")
    except OSError:
        pass
    try:
        text = cfg.read_text(encoding="utf-8")
        if "\nablauf:" not in text:
            cfg.write_text(text.rstrip() + "\n" + ABLAUF_BLOCK, encoding="utf-8")
            meldungen.append("config.yaml: Einstellungen für den Ablauf je Firma ergänzt")
        text = cfg.read_text(encoding="utf-8")
        if "\nformular:" not in text:
            cfg.write_text(text.rstrip() + "\n" + FORMULAR_BLOCK, encoding="utf-8")
            meldungen.append("config.yaml: Formulare von selbst vorausfüllen eingeschaltet")
            text = cfg.read_text(encoding="utf-8")
        if "\nwarteschlange:" not in text:
            cfg.write_text(text.rstrip() + "\n" + WARTESCHLANGE_BLOCK, encoding="utf-8")
            meldungen.append("config.yaml: Anschreiben-Regel für die Warteschlange ergänzt")
        text = cfg.read_text(encoding="utf-8")
        if not re.search(r"^codex\s*:", text, re.M):
            cfg.write_text(text.rstrip() + "\n\n" + CODEX_BLOCK, encoding="utf-8")
            meldungen.append("config.yaml: Codex als Ersatz bei Claude-Abo-Limits ergänzt")
        meldungen += _codex_modelle_ergaenzen(cfg)
    except OSError:
        pass
    for d in (DATEN / "dokumente", DATEN / "interviews", BEWERBUNGEN):
        d.mkdir(parents=True, exist_ok=True)
    return meldungen
