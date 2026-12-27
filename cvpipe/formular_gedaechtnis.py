"""Antwortgedächtnis für Bewerbungsformulare: was der Bewerber in einem Formular geprüft und abgeschickt hat, gilt beim
nächsten Formular mit derselben Frage als sicher (grün statt gelb). Für ähnlich formulierte Fragen bekommt Claude die
früheren Antworten mit. Gelernt wird beim Markieren als „abgeschickt“ aus dem letzten Stand der Felder im
Formular-Fenster. Fragen zu Visum und Arbeitserlaubnis gelten nur im selben Gebiet (USA, EU, UK, Schweiz).
Gespeichert lokal in daten/formular_antworten.json."""
from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional

from . import db

DATEI = db.ROOT / "daten" / "formular_antworten.json"
MAX_FRUEHERE = 120  # so viele frühere Antworten (neueste zuerst) gehen als Anhalt an Claude
NICHT_LERNEN = {"datei", "langtext"}  # Dateien und Freitexte hängen an der einzelnen Stelle
# Dieselbe Frage kommt mal als Dropdown, mal als Knöpfe, mal als Textfeld eines anderen Typs
GRUPPE = {**dict.fromkeys(("email", "tel", "url", "number", "input"), "text"),
          **dict.fromkeys(("knopf", "eins", "liste", "suche", "mehrere"), "wahl")}
# Fragen, deren Antwort von der Stelle abhängt: nie automatisch übernehmen
STELLENABHAENGIG = re.compile(
    r"salary|gehalt|compensation|vergütung|verguetung|pay expectation|start(ing)? date|startdatum|eintritt|earliest|frühest|"
    r"join us|available from|verfügbar ab|notice period|kündigungsfrist|why|warum|cover letter|like to work from|"
    r"preferred (office|location)|bevorzugter (standort|ort)", re.I)
# Beschriftungen, die ohne ihre Frage nichts sagen (einzelne Option, Platzhalter) oder technische Kennungen sind
NICHTSSAGEND = re.compile(r"^(other|sonstiges|custom|suchen|search|select|auswählen|bitte (aus)?wählen)\W*$|^cards?\[|^(?=\S*[\d_\[])\S+$", re.I)
EINWILLIGUNG = re.compile(r"\b(agree|consent|acknowledge|confirm|accept)|privacy|einverstanden|datenschutz|bestätig|stimme", re.I)
DATUM = re.compile(r"^(\d{4}-\d{2}-\d{2}|\d{1,2}[/.]\d{1,2}[/.]\d{4})$")
GEBURT = re.compile(r"birth|geburt", re.I)
VORWAHL = re.compile(r"^\+\d{1,3}( [A-Z]{2})?$")
ARBEITSRECHT = re.compile(
    r"sponsor|\bvisas?\b|\bvisum|work (authori[sz]ation|permit|status)|(authori[sz]ed|eligible|permitted|allowed) to work|"
    r"right to work|work lawfully|immigration|arbeitserlaubnis|aufenthalt", re.I)
GEBIETE = {
    "USA": re.compile(r"(?i:\b(united states|new york|san francisco|bay area|california|palo alto|menlo park|mountain view|sunnyvale|"
                      r"santa clara|san jose|redwood city|los angeles|seattle|boston|austin|chicago|massachusetts)\b)|"
                      r"\b(USA|US|NY|CA|MA|TX|WA|IL)\b|\bU\.S\."),
    "EU": re.compile(r"(?i:\b(german\w*|deutsch\w*|berlin|münchen|munich|hamburg|köln|cologne|aachen|stuttgart|frankfurt|düsseldorf|"
                     r"france|frankreich|paris|belgi\w+|brüssel|brussels|netherlands|niederlande|amsterdam|eindhoven|veldhoven|"
                     r"spain|spanien|madrid|barcelona|italy|italien|mailand|milan|ireland|irland|dublin|austria|österreich|wien|"
                     r"vienna|sweden|schweden|stockholm|denmark|dänemark|kopenhagen|copenhagen|portugal|lissabon|lisbon|poland|"
                     r"polen|european union|europäische union)\b)|\bEU\b"),
    "UK": re.compile(r"(?i:\b(united kingdom|great britain|großbritannien|england|london)\b)|\bUK\b"),
    "Schweiz": re.compile(r"(?i:\b(switzerland|schweiz|zürich|zurich|genf|geneva|lausanne|basel)\b)"),
}


def gebiet(ort: Any) -> str:
    """Rechtsraum für die Arbeitserlaubnis aus dem Ort der Stelle. Leer, wenn unbekannt oder mehrere in Frage kommen."""
    treffer = [name for name, muster in GEBIETE.items() if muster.search(str(ort or ""))]
    return treffer[0] if len(treffer) == 1 else ""


def _gebunden(label: str) -> bool:
    """Arbeitserlaubnis ohne genanntes Land („in this country“): die Antwort hängt am Ort der Stelle."""
    return bool(ARBEITSRECHT.search(label)) and not any(m.search(label) for m in GEBIETE.values())


def _normal(text: str) -> str:
    t = re.sub(r"[*✱:?.!()\[\]\"“”„']", " ", text.lower())
    t = re.sub(r"\s+", " ", t).strip()
    return re.sub(r" (required|optional|erforderlich)$", "", t)


def schluessel(label: str, art: str, firma: str = "", ort_gebiet: str = "") -> Optional[str]:
    """Kennung der Frage. None, wenn sie am Gebiet hängt und das unbekannt ist."""
    t = (label or "").lower()
    if firma.strip():
        t = re.sub(rf"(?<!\w){re.escape(firma.strip().lower())}(?!\w)", "{firma}", t)
    k = f"{GRUPPE.get(art, art)}|{_normal(t)}"
    if not _gebunden(label or ""):
        return k
    return f"{k}@{ort_gebiet}" if ort_gebiet else None


def lernbar(f: Dict[str, Any]) -> bool:
    label, art, wert = str(f.get("label") or "").strip(), f.get("art"), str(f.get("wert") or "").strip()
    if not wert or art in NICHT_LERNEN or STELLENABHAENGIG.search(label) or NICHTSSAGEND.search(label):
        return False
    if art == "haken":  # ein Haken steht oft für eine einzelne Option, nur Einwilligungen gelten überall
        return wert == "true" and bool(EINWILLIGUNG.search(label))
    if art == "suche" and "|" in wert:
        return False
    return not VORWAHL.match(wert) and (not DATUM.match(wert) or bool(GEBURT.search(label)))


def _aktuell(k: str, e: Dict[str, Any]) -> Optional[str]:
    """Heutige Kennung eines gespeicherten Eintrags, None, wenn er nach den heutigen Regeln nicht mehr gilt."""
    if not lernbar({**e, "label": e.get("frage")}) or (_gebunden(e.get("frage", "")) and not e.get("gebiet")):
        return None
    art, _, rest = k.partition("|")
    frage, at, ort = rest.partition("@") if e.get("gebiet") else (rest, "", "")
    return f"{GRUPPE.get(art, art)}|{_normal(frage)}{at}{ort}"


def laden() -> Dict[str, Dict[str, Any]]:
    """Gelernte Antworten. Ältere Einträge bekommen die heutige Kennung, bei doppelten gilt der neueste."""
    try:
        roh = json.loads(DATEI.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    nach_zeit = sorted(roh.items(), key=lambda x: x[1].get("zeit", ""))
    return {neu: e for k, e in nach_zeit if (neu := _aktuell(k, e))}


def lernen(felder: Iterable[Dict[str, Any]], firma: str, ort_gebiet: str = "") -> int:
    """Endstand eines abgeschickten Formulars übernehmen. Gibt die Zahl gelernter Antworten zurück."""
    alt = laden()
    jetzt = datetime.now().isoformat(timespec="seconds")
    neu: Dict[str, Dict[str, Any]] = {}
    for f in felder:
        k = schluessel(f.get("label", ""), f.get("art", ""), firma, ort_gebiet) if lernbar(f) else None
        if not k:
            continue
        wert, vorher = str(f["wert"]).strip(), alt.get(k, {})
        neu[k] = {"frage": f["label"], "art": f["art"], "wert": wert, "zeit": jetzt,
                  "anzahl": int(vorher.get("anzahl", 0)) + 1 if vorher.get("wert") == wert else 1,
                  **({"gebiet": ort_gebiet} if _gebunden(f["label"]) else {})}
    if neu:
        speichern({**alt, **neu})
    return len(neu)


def speichern(eintraege: Dict[str, Dict[str, Any]]) -> None:
    DATEI.parent.mkdir(parents=True, exist_ok=True)
    tmp = DATEI.with_suffix(".tmp")
    tmp.write_text(json.dumps(eintraege, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(DATEI)


def _passend(wert: str, f: Dict[str, Any]) -> Optional[str]:
    """Gelernte Antwort in der Form dieses Felds. None, wenn es keine solche Option gibt."""
    if f.get("art") == "url" and not re.match(r"https?://", wert):
        return f"https://{wert}"
    optionen = f.get("optionen") or []
    if not optionen:
        return wert
    from .formular import passende_option  # noqa: PLC0415 – gegenseitiger Import
    genau = {o.strip().casefold(): o for o in optionen}
    teile = wert.split("|") if f.get("art") == "mehrere" else [wert]
    # Kurze Antworten wie „No“ stecken in vielen Optionen („I do not know“): nur genau gleich
    treffer = [genau.get(t.strip().casefold()) or (passende_option(t, optionen) if len(t.strip()) > 3 else None) for t in teile]
    return "|".join(t for t in treffer if t) if all(treffer) else None


def passende(felder: Iterable[Dict[str, Any]], firma: str, gedaechtnis: Dict[str, Dict[str, Any]],
             ort_gebiet: str = "") -> Dict[str, str]:
    """Bekannte Antworten zu den Feldern eines Formulars: id -> Antwort."""
    out = {}
    for f in felder:
        label = f.get("label") or ""
        k = schluessel(label, f.get("art", ""), firma, ort_gebiet)
        g = gedaechtnis.get(k) if k and not STELLENABHAENGIG.search(label) else None
        wert = _passend(g["wert"], f) if g else None
        if wert:
            out[f["id"]] = wert
    return out


def fruehere(gedaechtnis: Dict[str, Dict[str, Any]], ort_gebiet: str = "") -> List[Dict[str, str]]:
    """Frühere Antworten als Anhalt für ähnlich formulierte Fragen, ohne die aus einem anderen Rechtsraum."""
    gueltig = [e for e in gedaechtnis.values() if e.get("gebiet", ort_gebiet) == ort_gebiet]
    neueste = sorted(gueltig, key=lambda e: e.get("zeit", ""), reverse=True)[:MAX_FRUEHERE]
    return [{"frage": e["frage"], "antwort": e["wert"], **({"gilt_fuer": e["gebiet"]} if e.get("gebiet") else {})} for e in neueste]


def anwenden(werte: List[Dict[str, Any]], felder: List[Dict[str, Any]], firma: str,
             gedaechtnis: Dict[str, Dict[str, Any]], ort_gebiet: str = "") -> List[Dict[str, Any]]:
    """Geprüfte Antworten deterministisch einsetzen und grün markieren (neue Liste, Eingabe bleibt unverändert)."""
    bekannt = passende(felder, firma, gedaechtnis, ort_gebiet)
    nach_id = {w["id"]: w for w in werte}
    # Bei Such-Dropdowns kennt vorab niemand die Optionen: fehlt die gelernte, springt die bisherige Antwort ein
    out = [{**w, "wert": bekannt[w["id"]], "sicher": True, "gelernt": True,
            **({"ersatz": w["wert"]} if w.get("art") == "suche" and w.get("wert") not in ("", None, bekannt[w["id"]]) else {})}
           if w.get("id") in bekannt else w for w in werte]
    out += [{**f, "wert": wert, "datei": "", "sicher": True, "gelernt": True}
            for f in felder if (wert := bekannt.get(f["id"])) is not None and f["id"] not in nach_id]
    return out
