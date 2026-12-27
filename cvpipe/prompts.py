"""Prompts und JSON-Schemas aller LLM-Schritte. Hier kannst du das Verhalten feinjustieren."""
from __future__ import annotations

import json
import re
from typing import Any, Dict, List, Optional

SYSTEM = """Du bist ein erfahrener Recruiter und Karriereberater für Ingenieur- und Tech-Rollen in Deutschland.
Du erstellst Lebensläufe, die exakt auf eine Stelle zugeschnitten sind – präzise, ehrlich, ohne Floskeln.

Unverhandelbare Regeln:
1. Nichts erfinden. Jede Aussage muss durch die angegebenen Fakten gedeckt sein. Keine Zahlen, Tools,
   Verantwortlichkeiten oder Ergebnisse hinzufügen, die nicht in den Daten stehen. Umformulieren und
   gewichten ist erlaubt, übertreiben nicht.
2. Jeder Stichpunkt nennt in "quellen" die Fakt-IDs, auf denen er beruht (Format: station-id.fakt-id).
3. Vertrauliches oder als "TODO prüfen" markiertes nur sehr zurückhaltend und generisch formulieren.
4. Antworte ausschließlich im geforderten JSON-Format."""

ANFORDERUNG = {
    "type": "object",
    "properties": {
        "anforderung": {"type": "string"},
        "status": {"type": "string", "enum": ["erfuellt", "teilweise", "fehlt"]},
        "beleg": {"type": "string"},
    },
    "required": ["anforderung", "status", "beleg"],
}

STELLE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "firma": {"type": "string"},
        "rolle": {"type": "string"},
        "sprache": {"type": "string", "enum": ["de", "en"], "description": "Sprache der Anzeige"},
        "ort": {"type": "string"},
        "art": {"type": "string", "description": "z. B. Werkstudent, Praktikum, Festanstellung, Abschlussarbeit"},
        "bereich": {"type": "string", "description": "Branche/Fachbereich"},
        "aufgaben": {"type": "array", "items": {"type": "string"}},
        "muss": {"type": "array", "items": {"type": "string"}},
        "kann": {"type": "array", "items": {"type": "string"}},
        "keywords": {"type": "array", "items": {"type": "string"}, "description": "Fachbegriffe/Tools, wie sie in der Anzeige stehen"},
        "werte": {"type": "array", "items": {"type": "string"}, "description": "Kultur, Soft Skills"},
        "zusammenfassung": {"type": "string", "description": "2–3 Sätze: Wonach sucht die Firma wirklich?"},
        "unternehmenstyp": {"type": "string", "enum": ["startup", "scaleup", "mittelstand", "konzern", "big_tech",
                                                       "forschung", "beratung", "andere"]},
        "anrede_form": {"type": "string", "enum": ["du", "sie", "unklar"], "description": "Wie spricht die Anzeige Bewerber an?"},
        "ansprechpartner": {"type": "string", "description": "Name (und Rolle) der Kontaktperson aus der Anzeige, sonst leer"},
        "kennziffer": {"type": "string", "description": "Referenz-/Kennziffer der Stelle, sonst leer"},
        "anschreiben_gefordert": {"type": "string", "enum": ["pflicht", "optional", "nicht_vorgesehen", "unklar"]},
        "rahmen": {"type": "string", "description": "Gefragter Zeitraum, Startdatum, Wochenstunden, Dauer – wie in der Anzeige, sonst leer"},
        "stil_signale": {"type": "string", "description": "1 Satz: woran Typ und Ton erkennbar sind"},
        "region": {"type": "string", "enum": ["europa", "usa", "andere"],
                   "description": "Kulturkreis des Arbeitgebers bzw. der Stelle (US-Firma mit Stelle in Europa → nach Bewerbungskultur der Firma)"},
        "leser": {"type": "string", "enum": ["fachgleich", "technisch", "fachfremd"],
                  "description": "Wer liest die Bewerbung? fachgleich = gleiches Fachgebiet wie der Bewerber (Maschinenbau/"
                                 "Fertigung/Raumfahrt-Engineering), technisch = technisch versiert, aber anderes Feld (z. B. VC mit "
                                 "Deep-Tech-Fokus, Software, Beratung mit Tech-Bezug), fachfremd = HR, Business, Vertrieb, Verwaltung"},
    },
    "required": ["firma", "rolle", "sprache", "aufgaben", "muss", "kann", "keywords", "zusammenfassung",
                 "unternehmenstyp", "anrede_form"],
}

PUNKT = {
    "type": "object",
    "properties": {"text": {"type": "string"}, "quellen": {"type": "array", "items": {"type": "string"}},
                   "prio": {"type": "integer", "enum": [1, 2, 3], "description": "1 unverzichtbar · 2 wichtig · 3 nur wenn Platz"}},
    "required": ["text", "quellen", "prio"],
}

CV_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "sprache": {"type": "string", "enum": ["de", "en"]},
        "headline": {"type": "string", "description": "Berufsbezeichnung unter dem Namen"},
        "abschnitte": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "typ": {"type": "string", "enum": ["berufserfahrung", "ausbildung", "projekte", "kenntnisse", "engagement"]},
                    "eintraege": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {"station": {"type": "string"},
                                           "prio": {"type": "integer", "enum": [1, 2, 3], "description": "1 muss rein · 2 sollte · 3 optional"},
                                           "punkte": {"type": "array", "items": PUNKT},
                                           "titel_ersetzen": {"type": "string", "description": "NUR wenn ein Kommentar den Titel dieses Eintrags ändern will, sonst weglassen"},
                                           "untertitel_ersetzen": {"type": "string", "description": "NUR wenn ein Kommentar den Untertitel (Organisation, Ort) ändern will, sonst weglassen"}},
                            "required": ["station", "prio", "punkte"],
                        },
                    },
                },
                "required": ["typ", "eintraege"],
            },
        },
        "kenntnisse": {
            "type": "array",
            "items": {"type": "object", "properties": {"label": {"type": "string"}, "wert": {"type": "string"}}, "required": ["label", "wert"]},
        },
        "begruendung": {"type": "string", "description": "Kurz: Welche Schwerpunkte wurden warum gesetzt?"},
        "abdeckung": {"type": "array", "items": ANFORDERUNG},
        "passung": {
            "type": "object",
            "properties": {
                "score": {"type": "integer", "description": "0–100"},
                "fazit": {"type": "string", "description": "1–2 Sätze"},
                "empfehlung": {"type": "string", "enum": ["bewerben", "bewerben_mit_luecken", "eher_nicht"]},
                "staerken": {"type": "array", "items": {"type": "string"}},
                "luecken": {"type": "array", "items": {"type": "object", "properties": {
                    "was": {"type": "string"}, "gewicht": {"type": "string", "enum": ["hoch", "mittel", "niedrig"]},
                    "wie_schliessen": {"type": "string"}}, "required": ["was", "gewicht", "wie_schliessen"]}},
                "richtungen": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["score", "fazit", "empfehlung", "staerken", "luecken", "richtungen"],
        },
    },
    "required": ["sprache", "headline", "abschnitte", "kenntnisse", "begruendung", "abdeckung", "passung"],
}

CV_SCHEMA_KURZ: Dict[str, Any] = {
    "type": "object",
    "properties": {k: v for k, v in CV_SCHEMA["properties"].items() if k in ("sprache", "headline", "abschnitte", "kenntnisse")},
    "required": ["sprache", "headline", "abschnitte", "kenntnisse"],
}

EINORDNUNG = {
    "type": "object",
    "properties": {
        "kommentar_nr": {"type": "integer"},
        "umfang": {"type": "string", "enum": ["einmalig", "regel", "daten"]},
        "begruendung": {"type": "string"},
        "regel_text": {"type": "string", "description": "nur bei umfang=regel: allgemeingültige, knappe Regel"},
        "daten_aenderung": {
            "type": "object",
            "description": "nur bei umfang=daten",
            "properties": {
                "station": {"type": "string"},
                "aktion": {"type": "string", "enum": ["fakt_hinzufuegen", "fakt_aendern", "feld_aendern"]},
                "fakt_id": {"type": "string"},
                "feld": {"type": "string", "description": "z. B. titel.de, untertitel.en, start, ende"},
                "text": {"type": "string"},
            },
            "required": ["station", "aktion", "text"],
        },
    },
    "required": ["kommentar_nr", "umfang", "begruendung"],
}

NEUE_REGELN = {
    "type": "array",
    "description": "Allgemeine Entscheidungen des Bewerbers, die auch für künftige Bewerbungen gelten; sonst leer",
    "items": {"type": "object", "properties": {"text": {"type": "string"},
                                                "gilt_fuer": {"type": "string", "enum": ["lebenslauf", "anschreiben", "beide"]}},
              "required": ["text", "gilt_fuer"]},
}

FEEDBACK_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "cv": CV_SCHEMA,
        "aenderungen": {"type": "string", "description": "Kurz: Was wurde geändert? Ehrlich sagen, wenn etwas nicht ging."},
        "neue_regeln": NEUE_REGELN,
    },
    "required": ["cv", "aenderungen"],
}

_STR = {"type": "string"}
_LISTE = {"type": "array", "items": {"type": "string"}}
_DE_EN = {"type": "object", "properties": {"de": _STR, "en": _STR}, "required": ["de", "en"]}
FAKT_OBJ = {
    "type": "object",
    "properties": {"id": _STR, "text": _STR, "werkzeuge": _LISTE, "kompetenzen": _LISTE, "ergebnis": _STR, "hinweis": _STR},
    "required": ["id", "text"],
}
STATION_OBJ: Dict[str, Any] = {
    "type": "object",
    "description": "vollständige Station; leere optionale Felder weglassen oder als leeren String",
    "properties": {
        "id": _STR, "aktiv": {"type": "boolean"},
        "kategorie": {"type": "string", "enum": ["arbeit", "ausbildung", "projekt", "engagement", "auszeichnung"]},
        "titel": _DE_EN, "untertitel": _DE_EN, "organisation": {"type": "string", "description": "genauer Name der Firma, Hochschule oder Organisation, ohne Ort"},
        "ort": {"type": "string", "description": "Stadt, im Ausland mit Land"},
        "note": {"type": "string", "description": "nur Ausbildung: Abschlussnote, z. B. 1,7. Nicht in den Untertitel schreiben"},
        "start": {"type": "string", "description": "JJJJ-MM, JJJJ wenn der Monat unbekannt ist, oder leer"},
        "ende": {"type": "string", "description": "JJJJ-MM, JJJJ wenn der Monat unbekannt ist, 'heute' oder leer"},
        "rahmen": _STR, "beschreibung": _STR,
        "fakten": {"type": "array", "items": FAKT_OBJ},
        "cv_beispiele": {"type": "object", "properties": {"de": _LISTE, "en": _LISTE}},
    },
    "required": ["id", "aktiv", "kategorie", "titel", "fakten"],
}

STATION_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "station": STATION_OBJ,
        "zusammenfassung": {"type": "string"},
        "rueckfragen": {"type": "array", "items": {"type": "string"}, "description": "offene Punkte, die noch fehlen"},
    },
    "required": ["station", "zusammenfassung", "rueckfragen"],
}


def _j(x: Any) -> str:
    """Kompaktes JSON für Prompts (ohne Einrückung – spart Tokens)."""
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def stelle_analysieren(text: str) -> str:
    return f"""Analysiere diese Stellenanzeige. Erkenne die Sprache der Anzeige (de/en).
Trenne echte Muss-Anforderungen von Kann-Anforderungen. Übernimm Fachbegriffe und Tool-Namen wörtlich.
Ordne das Unternehmen ein (Signale: Größe/Mitarbeiterzahl, Gründungsjahr, Funding/Equity, „flache Hierarchien“,
Vornamen im Team → Startup/Scale-up; Tarifvertrag, Kennziffer, Konzernstrukturen, Bewerbungsportal → Konzern;
Lehrstuhl, Institut, Fraunhofer/Max-Planck/Helmholtz, Hiwi → Forschung; US-Tech wie Apple, Google, Meta → big_tech).
Erkenne, ob die Anzeige duzt oder siezt, und ob ein Anschreiben verlangt, optional oder gar nicht vorgesehen ist.
Schätze ein, aus welchem Kulturkreis die Firma kommt und wie fachnah die Leser der Bewerbung sind.

<stellenanzeige>
{text}
</stellenanzeige>"""


# ---------------------------------------------------------------- Lesart: Zahlen und Fachbegriffe je Stelle

# Allgemein bekannte Abkürzungen, die nie erklärt werden müssen
BEKANNTE_KUERZEL = {"CAD", "CNC", "AI", "KI", "IT", "CEO", "CTO", "CFO", "COO", "HR", "B2B", "B2C", "KPI", "KPIS", "ESA",
                    "NASA", "EU", "USA", "UK", "US", "PDF", "R&D", "ERP", "SAP", "PHD", "MBA", "BSC", "MSC", "GPA", "API",
                    "SQL", "UI", "UX", "3D", "2D", "CO2", "MS", "IOT", "ML", "LLM", "LLMS", "GPU", "CPU", "PC", "VC",
                    "OK", "TV", "DIN", "ISO", "RWTH", "VDI", "AWS", "SAAS", "IPO", "M&A", "ID", "NX", "OR", "MATLAB"}
# Begriffe, die außerhalb des Fachs bzw. außerhalb Deutschlands oft niemand kennt
FACHJARGON = {"voxel": "technisch", "gbr": "ausland", "gmbh": "ausland", "e.v.": "ausland", "hiwi": "ausland",
              "werkstudent": "ausland", "abitur": "ausland", "mbse": "technisch", "wbs": "technisch", "stl": "technisch",
              "step": "technisch", "eclss": "technisch", "chp": "technisch", "g-code": "technisch", "tig": "technisch",
              "mag": "technisch", "cam": "technisch", "fem": "technisch", "fea": "technisch", "plm": "technisch",
              "pv": "technisch", "or-tools": "technisch", "trimesh": "technisch", "pyvista": "technisch",
              "pythonocc": "technisch", "pyqt": "technisch"}


def lesart(stelle: Dict[str, Any], m: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Wie Zahlen und Fachbegriffe für diese Stelle behandelt werden (aus der Stellenanalyse, Standard: Europa/technisch)."""
    from . import db
    stil = stil_bestimmen(stelle, m or {})
    region = stelle.get("region") or ("usa" if stil["typ"] == "big_tech" else "europa")
    cfg = db.config().get("zahlen") or {}
    zahlen = str(cfg.get("usa" if region == "usa" else "europa", "normal" if region == "usa" else "sparsam"))
    leser = stelle.get("leser") if stelle.get("leser") in ("fachgleich", "technisch", "fachfremd") else "technisch"
    sprache = (m or {}).get("sprache") or stelle.get("sprache", "de")
    anzeige = json.dumps(stelle, ensure_ascii=False).lower()
    return {"region": region, "zahlen": zahlen, "leser": leser, "sprache": sprache, "anzeige": anzeige}


_UNGEFAEHR = re.compile(r"\b(?:about|around|approx(?:imately|\.)?|roughly|nearly|almost|up to|more than|partly|"
                        r"ca\.|circa|rund|etwa|ungefähr|knapp|fast|bis zu|mehr als|teilweise)\s+(?:\d[\d.,]*\s*%?|one\b|two\b|ten\b|ein)"
                        r"|\b(?:partly|teilweise)\s+(?:[a-zäöü]+\s+){1,2}\d[\d.,]*\s*%?", re.I)


def ungefaehre_zahl(text: str) -> str:
    """Gibt die Stelle zurück, an der eine geschätzte/ungefähre Zahl steht (sonst "")."""
    t = (_UNGEFAEHR.search(text or "")
         or re.search(r"~\s*\d|\b(?!(?:19|20)\d\d\b)\d{1,3}(?:[.,]\d+)?\s*(?:bis|to|–|-)\s*\d{1,3}(?:[.,]\d+)?\b(?!\s*(?:minutes?|minuten|seconds?|sekunden|hours?|stunden))",
                      text or "", re.I))
    return t.group(0).strip() if t else ""


def unklare_begriffe(text: str, l: Dict[str, Any]) -> List[str]:
    """Abkürzungen/Fachjargon, die Leser dieser Stelle vermutlich nicht kennen und die nicht erklärt sind."""
    if not l:
        return []
    leser, anzeige = l.get("leser", "technisch"), l.get("anzeige", "")
    funde = []
    for kuerzel in re.findall(r"\b[A-Z][A-Za-z0-9&]*[A-Z0-9]\b", text or ""):
        k = kuerzel.upper()
        if (k in BEKANNTE_KUERZEL or len(k) > 6 or not re.fullmatch(r"[A-Z0-9&]{2,6}", kuerzel)
                or k.lower() in anzeige or f"({kuerzel})" in text):
            continue
        if leser != "fachgleich":
            funde.append(kuerzel)
    for wort, art in FACHJARGON.items():
        # Kürzel, die auch normale Wörter sind (step, mag, cam), nur in Großbuchstaben als Fachbegriff werten
        gross = wort in {"step", "mag", "cam", "stl", "tig", "pv", "chp", "wbs", "fem", "fea", "plm", "mbse", "eclss"}
        treffer = re.search(r"(?<![A-Za-z])" + re.escape(wort.upper() if gross else wort) + r"(?![A-Za-z])", text or "",
                            0 if gross else re.I)
        if not treffer or wort in anzeige or re.search(r"\(\s*" + re.escape(wort) + r"\s*\)", text or "", re.I):
            continue
        if (art == "technisch" and leser != "fachgleich") or (art == "ausland" and l.get("sprache") == "en"):
            if wort.upper() not in {f.upper() for f in funde}:
                funde.append(treffer.group(0))
    return funde


def lesart_block(l: Dict[str, Any]) -> str:
    if not l:
        return ""
    zahlen = {
        "sparsam": "Zahlen sparsam (europäischer Stil): Ergebnisse und Wirkung in Worten beschreiben. Zahlen nur, wenn sie "
                   "exakt und sicher sind und wirklich etwas aussagen (z. B. Note, Dauer, Teamgröße, gewonnenes Angebot). "
                   "KEINE geschätzten oder ungefähren Zahlen (ca., rund, etwa, bis zu, teilweise, about, around, roughly, "
                   "up to, partly, Spannen wie „10 bis 12“) und keine Prozentangaben aus Schätzungen. Im Zweifel ohne Zahl.",
        "normal": "Zahlen erwünscht (US-Stil): Ergebnisse beziffern, wo die Daten exakte Zahlen hergeben (Menge, Zeit, "
                  "Größe, Nutzer, Prozent). Geschätzte Werte nur als solche kennzeichnen, nie aufrunden oder erfinden.",
    }.get(l.get("zahlen"), "")
    leser = {
        "fachgleich": "Leser sind Fachleute aus dem gleichen Gebiet: Fachbegriffe sind ok; firmen- oder hochschulinterne "
                      "Kürzel trotzdem ausschreiben.",
        "technisch": "Leser sind technisch versiert, aber aus einem anderen Fach (z. B. VC, Software, Beratung). Fachspezifische "
                     "Abkürzungen und Jargon aus Maschinenbau, Fertigung und Raumfahrt (z. B. MBSE, WBS, ECLSS, STL/STEP, "
                     "Voxel, CAM, TIG/MAG) beim ersten Vorkommen ausschreiben oder durch einfache Worte ersetzen (z. B. "
                     "„Voxel-Modelle“ → „3D-Rastermodelle“, „MBSE-Datenbank“ → „zentrales Systemmodell (MBSE)“). "
                     "Lieber sagen, was es bewirkt, als wie das Werkzeug heißt.",
        "fachfremd": "Leser sind fachfremd (HR, Business). Keine Fachabkürzungen ohne Erklärung, Werkzeug- und Methodennamen "
                     "nur, wenn die Anzeige sie nennt; stattdessen in Alltagssprache sagen, was gemacht wurde und wozu.",
    }[l.get("leser", "technisch")]
    ausland = ("Englischer Text für ein internationales Publikum: deutsche Rechtsformen, Abschlüsse und Begriffe (GbR, e.V., "
               "Hiwi, Werkstudent, Abitur, Fachhochschule) nicht unerklärt verwenden, sondern umschreiben (z. B. „co-founded "
               "a small company (GbR)“ → „co-founded a small business“, Hiwi → „student research assistant“). Firmennamen "
               "bleiben unverändert.") if l.get("sprache") == "en" else ""
    return "\n".join(x for x in (f"Region: {l.get('region')}", zahlen, leser, ausland) if x)


DATEN_IM_SYSTEM = ("Regeln, Leitlinien, Gruppen, Stammdaten mit Kenntnis-Inventar und alle Stationen stehen im "
                   "Systemprompt (Abschnitt „Feste Daten des Bewerbers“).")


def system_mit_daten(person: Dict[str, Any], stationen_yaml: str, regeln: str) -> str:
    """SYSTEM plus alle festen Daten des Bewerbers. Bleibt über Bewerbungen und Änderungsrunden gleich und wird
    deshalb von Claude gecacht: die rund 25k Tokens der Stationen kosten ab dem zweiten Aufruf nur noch einen Bruchteil."""
    return (f"{SYSTEM}\n\nFeste Daten des Bewerbers (gelten für jede Aufgabe). Widersprechen sich gelernte Regeln, gilt die neuere, "
            f"also weiter unten stehende:\n\n{_kontext(person, stationen_yaml, regeln)}")


def _kontext(person: Dict[str, Any], stationen_yaml: str, regeln: str) -> str:
    from . import db
    inventar = {
        "headlines": person.get("headlines"),
        "sprachen": person.get("sprachen"),
        "kenntnisse": person.get("kenntnisse"),
        "interessen": person.get("interessen"),
    }
    gruppen = [{"ref": f"gruppe:{g['id']}", "titel": g.get("titel"), "stationen": g.get("stationen")}
               for g in db.gruppen().values()]
    return f"""<regeln>
{regeln}
</regeln>

<leitlinien>
{LEITLINIEN.format(**db.umfang())}

{SCHREIBSTIL}
</leitlinien>

<gruppen>
{_j(gruppen) if gruppen else "(keine)"}
</gruppen>

<stammdaten_und_kenntnis_inventar>
{_j(inventar)}
</stammdaten_und_kenntnis_inventar>

<stationen>
{stationen_yaml}
</stationen>"""


SCHREIBSTIL = """Schreibstil (Humanizer: keine typischen KI-Muster, der Text soll klingen wie von der Person selbst):
- Keine Gedankenstriche (— oder –) und kein „--“ im Fließtext. Stattdessen Punkt, Komma, Doppelpunkt oder Klammer.
  Zahlenbereiche (falls laut Lesart überhaupt Zahlen genannt werden) mit „bis“ bzw. „to“ schreiben.
- Keine Kontrast-Floskeln „nicht nur … sondern (auch)“, „nicht X, sondern Y“, „not just/not only … but“, „rather than“,
  wenn die erste Hälfte nichts korrigiert, was jemand wirklich glaubt. Den Punkt direkt sagen.
- Keine aufgezählten Dreiergruppen, nur weil drei gut klingt. Keine Einleitungssätze, die etwas ankündigen
  („Gerne möchte ich …“, „Here's the thing“), keine Schlusssätze, die nur wiederholen.
- Keine aufgeblähten Wörter: entscheidend, maßgeblich, zentral, wegweisend, Leidenschaft/leidenschaftlich,
  begeistert, wertvoll, vielfältig, spannend, Herzstück, nachhaltig (im übertragenen Sinn), unter Beweis stellen;
  EN: crucial, pivotal, key (Adjektiv), passionate, valuable, vibrant, robust (übertragen), leverage, showcase,
  highlight/underscore (Verb), foster, delve, meticulous, testament, landscape.
- Keine angehängten Deutungen („…, was zeigt, wie …“, „…, highlighting/ensuring …“). Fakt nennen, fertig.
- Einfache Verben: „ist/hat/habe gemacht“ statt „fungiert als/stellt dar/zeichnet sich aus durch“.
- Keine Werbesprache, keine Ehrfurcht vor der Firma, keine unbelegten Behauptungen über Wirkung.
- Satzlängen mischen; Sätze dürfen auch mal kurz und schlicht sein. Nichts hinzuerfinden.
- Lesefluss vor Kürze: Gedanken, die zusammengehören, mit Nebensätzen und Verbindungen („weil“, „dabei“, „sodass“,
  „which“, „so“) in einem Satz verbinden. Nie drei oder mehr kurze Hauptsätze hintereinander. Fällt ein Gedankenstrich
  weg, lieber ein Komma oder einen Nebensatz setzen als einen neuen Satz."""


LEITLINIEN = """Leitlinien für starke Lebensläufe (nach Harvard Career Services, angepasst an deutsche Lebensläufe):
- Konkret statt allgemein, aktiv statt passiv, sachlich statt blumig („express, not impress“). Keine Floskeln,
  keine Eigenlob-Adjektive (z. B. „engagiert“, „erfolgreich“), keine Personalpronomen, kein Erzählstil.
- Jeder Stichpunkt beginnt mit einem starken, präzisen Verb (EN: Developed, Modelled, Analysed, Led …; DE: im
  einheitlichen Stil der Regeln) und zeigt Ergebnis oder Wirkung. Ob und wie Zahlen genannt werden, steht in
  <lesart_fuer_diese_stelle>. Keine Zahlen erfinden.
- Kurz: höchstens {woerter_pro_punkt} Wörter pro Stichpunkt (Ziel: eine Zeile). Wortbudget je Station: Einträge mit
  prio 1 (die wichtigsten für diese Stelle) höchstens {punkte_pro_station_prio1} Stichpunkte / {woerter_pro_station_prio1} Wörter,
  alle anderen höchstens {punkte_pro_station} Stichpunkte / {woerter_pro_station} Wörter. Lieber ein starker Punkt als drei schwache.
- Fachbegriffe und Abkürzungen so, dass die Leser dieser Stelle sie verstehen (siehe <lesart_fuer_diese_stelle>).
  Begriffe aus der Anzeige selbst dürfen immer verwendet werden (wichtig für ATS-Systeme).
- Abschnitte nach Wichtigkeit für die Stelle ordnen. Bei Studierenden steht meist die Ausbildung vorne – außer die
  Berufserfahrung ist für diese Stelle das stärkere Argument. Innerhalb der Abschnitte neueste Einträge zuerst.
- Ausbildung: Abschluss, Note falls vorhanden, Abschlussarbeit, relevante Fächer, Auslandsaufenthalt.
- Engagement/Führung wie Erfahrung behandeln: Rolle und eigener Beitrag.
- Kenntnisse & Interessen: technische Kenntnisse, Sprachen mit Niveau, ggf. Interessen (nur aus dem Inventar).
- Keine unerklärten Lücken im Werdegang; gleichartige Kleinjobs lieber zusammenfassen (siehe Gruppen).
- Einheitliche Form: gleiche Zeitform, gleiche Schreibweisen, gleicher Satzbau über alle Stichpunkte."""


AUFBAU = """Aufbau-Hinweise:
- "abschnitte": Reihenfolge der Abschnitte = Reihenfolge im Lebenslauf. Üblich: berufserfahrung, ausbildung,
  (projekte), kenntnisse, engagement. Ein Abschnitt "kenntnisse" hat leere "eintraege"; die Zeilen stehen in "kenntnisse".
- Titel, Organisation, Ort und Datum kommen automatisch aus der Datenbank – schreibe sie NICHT in die Stichpunkte.
- Gruppen: Statt einzelner Stationen darfst du einen Gruppeneintrag verwenden ("station": "gruppe:<id>"). Tu das,
  wenn die Einzelstationen für die Stelle wenig relevant sind (z. B. mehrere Kellnerjobs → ein Eintrag). Nie Gruppe
  UND eines ihrer Mitglieder gleichzeitig. Quellen eines Gruppeneintrags sind Fakten der Mitglieds-Stationen.
- Einträge ohne sinnvolle Stichpunkte (z. B. Auszeichnungen) mit leerer "punkte"-Liste aufnehmen.
- "kenntnisse": 2–3 Zeilen, z. B. Label "Technisch"/"Technical", "Methoden"/"Methods", "Sprachen"/"Languages".
  Nur Einträge aus dem Kenntnis-Inventar und den Sprachen, die für die Stelle relevantesten zuerst, Format wie
  "Python, MATLAB, Siemens NX (CAD)". Sprachen im Format "Deutsch, Vietnamesisch (Muttersprache)  |  Englisch (verhandlungssicher)  |  …".
- "headline": eine der hinterlegten Headlines oder eine ehrliche, leichte Anpassung an die Stelle (kein Jobtitel, den die Person nicht hat).
- "abdeckung": jede Muss- und wichtige Kann-Anforderung mit Status und Beleg (Station/Fakt) bzw. warum sie fehlt.
- "passung": ehrliche Einschätzung, wie gut die Person auf diese Stelle passt (score 0–100: 80+ starke Passung,
  60–79 solide mit Lücken, 40–59 Stretch, <40 eher unpassend), die größten Stärken, die fehlenden Erfahrungen mit
  Gewicht und konkretem Weg, sie zu schließen, sowie "richtungen": 2–4 Rollen-/Stellenrichtungen, die aktuell besser
  passen bzw. in die sich die Person entwickeln sollte, um auf solche Stellen zuzutreffen. Nicht schönreden.
- Auswahl: Nicht jede Station gehört rein. Stationen ohne Bezug zur Stelle weglassen – außer ihr Fehlen würde
  eine auffällige Lücke im Werdegang erzeugen (dann knapp, ohne Stichpunkte).
- Platz: {max_seiten} Seite(n). Eine Seite fasst unter dem Kopfbereich ca. 48 Zeilen (Abschnittsüberschrift ≈ 2,
  Eintrag mit Titel und Untertitel ≈ 2,5, Stichpunkt ≈ 1 Zeile pro 95 Zeichen).
- Prioritäten: Liefere bewusst etwas MEHR als auf die Seite passt (ca. 15–20 % Reserve) und vergib für jeden
  Stichpunkt "prio" (1 unverzichtbar, 2 wichtig, 3 nur wenn Platz) und für jeden Eintrag "prio" (1 muss rein,
  2 sollte rein, 3 optional). Das System streicht automatisch von unten nach Priorität, bis alles passt –
  ordne deshalb die Stichpunkte je Eintrag nach Wichtigkeit. Die Reserve entsteht über zusätzliche Punkte mit prio 2/3;
  die prio-1-Punkte eines Eintrags müssen zusammen ins Wortbudget der Station passen.
- Priorität heißt Relevanz für DIESE Stelle aus Sicht ihrer Leser, nicht technische Beeindruckung. Geh die Muss- und
  Kann-Anforderungen und Aufgaben der Anzeige durch und gib jedem Fakt prio 1, der eine davon direkt belegt. Bei Rollen
  mit Business-Anteil (Venture Capital, Beratung, Vertrieb, Produkt- oder Projektmanagement, Gründung) zählen Fakten zu
  Angeboten/Ausschreibungen, Budgets, Kunden, Stakeholdern, Gründung, Bewertung von Ideen und Entscheidungen mindestens
  so viel wie technische Details."""


def lebenslauf_erstellen(stelle: Dict[str, Any], person: Dict[str, Any], stationen_yaml: str, regeln: str,
                         sprache: str, max_seiten: int, lesart: Optional[Dict[str, Any]] = None) -> str:
    return f"""Erstelle einen auf diese Stelle zugeschnittenen Lebenslauf in der Sprache "{sprache}".

{DATEN_IM_SYSTEM}

<stelle>
{_j(stelle)}
</stelle>

<lesart_fuer_diese_stelle>
{lesart_block(lesart or {})}
</lesart_fuer_diese_stelle>

Vorgehen:
1. Welche Stationen und Fakten belegen die Anforderungen der Stelle am stärksten?
2. Auswahl: relevante Stationen mit 1–4 Stichpunkten, weniger relevante knapp oder ohne Punkte (oder per Gruppe
   zusammengefasst). Ausbildung immer vollständig. Nutze nur die gelieferten Stationen und Gruppen.
3. Stichpunkte in der Sprache "{sprache}" formulieren: Wirkung und Relevanz für die Stelle zuerst, Keywords der
   Anzeige verwenden, wo sie inhaltlich zutreffen. Die "cv_beispiele" zeigen bewährten Stil.

{AUFBAU.format(max_seiten=max_seiten)}"""


def reparieren(cv: Dict[str, Any], fehler: List[str], zusatz: str = "") -> str:
    return f"""Der folgende Lebenslauf-Entwurf hat Fehler. Korrigiere genau diese Punkte und gib den vollständigen,
korrigierten Lebenslauf zurück. Ändere sonst nichts. Erfinde keine neuen Fakten – bei falscher Quellenangabe zuerst
die richtige Quelle suchen, nur Aussagen ganz ohne Beleg entfernen. Was ein Kommentar des Bewerbers (falls unten
genannt) ausdrücklich verlangt, bleibt erhalten; zum Kürzen andere Teile des Satzes straffen.
{zusatz}

<fehler>
{chr(10).join('- ' + f for f in fehler)}
</fehler>

<entwurf>
{_j(cv)}
</entwurf>"""


def kuerzen(cv: Dict[str, Any], seiten: int, max_seiten: int, zeilen: int) -> str:
    return f"""Der Lebenslauf ist {seiten} Seiten lang, erlaubt sind {max_seiten}. Auf den überzähligen Seiten stehen
ca. {zeilen} Textzeilen (eine Zeile ≈ 95 Zeichen; ein Eintrag mit Titel ≈ 2 Zeilen). Kürze um etwa {zeilen + 2} Zeilen –
gezielt, nicht mehr als nötig, damit die Seite gut gefüllt bleibt:
- zuerst weniger relevante Stichpunkte streichen oder zusammenfassen, lange Punkte straffen,
- dann wenig relevante Einträge im Engagement entfernen,
- Ausbildungseinträge und die stärksten Belege für die Stelle behalten.
Gib den vollständigen, gekürzten Lebenslauf zurück (gleiches Format, Quellen beibehalten).

<lebenslauf>
{_j(cv)}
</lebenslauf>"""


def auffuellen(cv: Dict[str, Any], stelle: Dict[str, Any], stationen_yaml: str, regeln: str, frei: int,
               lesart: Optional[Dict[str, Any]] = None) -> str:
    return f"""Der Lebenslauf passt, aber unten auf der Seite sind noch ca. {frei} Zeilen frei (eine Zeile ≈ 95 Zeichen,
ein neuer Eintrag mit Titel kostet ca. 2 Zeilen). Nutze höchstens {max(frei - 2, 1)} Zeilen davon sinnvoll:
ergänze die für die Stelle relevantesten bisher weggelassenen Fakten als Stichpunkte oder nimm weggelassene
Einträge (z. B. Engagement/Auszeichnungen) wieder auf. Nichts erfinden, nichts Bestehendes verschlechtern.
Gib den vollständigen Lebenslauf zurück.

{DATEN_IM_SYSTEM}

<stelle>
{_j(stelle)}
</stelle>

<lesart_fuer_diese_stelle>
{lesart_block(lesart or {})}
</lesart_fuer_diese_stelle>

<lebenslauf>
{_j(cv)}
</lebenslauf>"""


KOMMENTARE_VORRANG = """Die Kommentare des Bewerbers haben Vorrang vor allen anderen Regeln (Zahlenstil, Fachbegriffe,
Wortbudget, Stilvorgaben). Was ein Kommentar ausdrücklich verlangt, wird umgesetzt, auch wenn eine Regel sonst dagegen
spräche. Nennt ein Kommentar eine Zahl oder Formulierung, übernimm sie genau so (keine Abschwächung wie „around“,
wenn der Kommentar sie nicht enthält). Wird ein Stichpunkt dadurch zu lang, kürze an anderer Stelle desselben Punkts
(z. B. einen langen Titel), nicht am gewünschten Inhalt. Titel und Untertitel eines Eintrags kommen aus der Datenbank;
verlangt ein Kommentar eine Änderung daran, setze für diesen Eintrag "titel_ersetzen" bzw. "untertitel_ersetzen"
(gilt nur für diese Bewerbung). Zeiträume lassen sich hier nicht ändern; dann in "aenderungen" sagen, dass das unter
„Daten“ korrigiert werden muss."""


def _lernaufgabe(gemerkt: str, frueher: Optional[List[Dict[str, str]]] = None) -> str:
    liste = "\n".join(f"- [{k['firma']}, {k['dokument']}] {k['text']}" + (f"  (Bezug: {k['bezug']})" if k.get("bezug") else "")
                      for k in frueher or []) or "(noch keine)"
    return f""""neue_regeln": Merke allgemeine Entscheidungen des Bewerbers, damit er sie nicht wiederholen muss, höchstens zwei.
   Aufnehmen:
   - was erkennbar über diese Stelle hinaus gilt (z. B. „Das Neuschreiben des Planungstools nie erwähnen“, „Betreff immer kurz“),
   - jeden Wunsch, der inhaltlich schon in <fruehere_kommentare> aus einer anderen Bewerbung vorkommt (auch anders formuliert,
     z. B. zweimal „Lesefluss verbessern“ oder zweimal „Planungstool zuerst“). Wiederholung heißt: das gilt allgemein,
   - dauerhafte Korrekturen an Fakten aus der Datenbank („stimmt nicht“, „nicht im Zweierteam“) und bevorzugte
     Formulierungen, die er schon einmal verlangt hat.
   Nicht aufnehmen: einmalige Wünsche nur für diese Stelle oder diesen einen Satz, neue Fakten und was unten schon steht.
   Als kurze Anweisung ohne Firmenbezug formulieren, mit Station, falls nötig („Werkstudent X: …“).
   Widerspricht ein Kommentar einer gemerkten Regel dauerhaft, formuliere die neue Regel so, dass klar ist, was jetzt gilt.
<bereits_gemerkt>
{gemerkt or "(noch nichts)"}
</bereits_gemerkt>
<fruehere_kommentare>
{liste}
</fruehere_kommentare>"""


def feedback(stelle: Dict[str, Any], cv: Dict[str, Any], kommentare: List[Dict[str, Any]], person: Dict[str, Any],
             stationen_yaml: str, regeln: str, verlauf: List[Dict[str, Any]], max_seiten: int,
             lesart: Optional[Dict[str, Any]] = None, gemerkt: str = "", frueher: Optional[List[Dict[str, str]]] = None) -> str:
    liste = "\n".join(f"[{i}] Bezug: {k['bezug']}\n    Kommentar: {k['text']}" for i, k in enumerate(kommentare))
    return f"""Überarbeite den Lebenslauf anhand der Kommentare.

{DATEN_IM_SYSTEM}

<stelle>
{_j(stelle)}
</stelle>

<lesart_fuer_diese_stelle>
{lesart_block(lesart or {})}
</lesart_fuer_diese_stelle>

<aktueller_lebenslauf>
{_j(cv)}
</aktueller_lebenslauf>

<kommentare>
{liste}
</kommentare>

{KOMMENTARE_VORRANG}

Aufgaben:
1. Setze alle Kommentare im Lebenslauf um (vollständiger Lebenslauf in "cv"). Weiterhin nichts erfinden.
   Alles, was kein Kommentar betrifft, bleibt unverändert (gleiche Abschnittsreihenfolge, gleiche Einträge, gleiche
   Formulierungen) – außer ein allgemeiner Kommentar verlangt es oder es ist nötig, damit alles auf die Seite passt.
   Wenn ein Kommentar neue Fakten liefert (z. B. "ich habe dort auch X gemacht"), darfst du sie verwenden und gibst
   als Quelle "station-id.neu" an.
2. "aenderungen": 1–3 Sätze, was du geändert hast. Wenn ein Kommentar nicht oder nur teilweise umsetzbar war, sag das.
3. {_lernaufgabe(gemerkt, frueher)}

{AUFBAU.format(max_seiten=max_seiten)}"""


def station_ergaenzen(freitext: str, station_yaml: str, schema_doku: str, vorhandene_ids: List[str]) -> str:
    basis = f"<bestehende_station>\n{station_yaml}\n</bestehende_station>" if station_yaml else \
        f"Es gibt noch keine Station dazu – lege eine neue an. Vorhandene IDs (nicht doppelt vergeben): {', '.join(vorhandene_ids)}"
    return f"""Überführe die Erzählung in die strukturierte Stations-Datenbank.

<schema>
{schema_doku}
</schema>

{basis}

<erzaehlung>
{freitext}
</erzaehlung>

Regeln:
- Nur übernehmen, was in der Erzählung oder der bestehenden Station steht. Nichts ausschmücken.
- Bestehende Inhalte und Kommentare beibehalten, außer die Erzählung korrigiert sie ausdrücklich.
- Neue Details als einzelne Fakten (kurze IDs, kebab-case) mit konkreten Werkzeugen, Kompetenzen und Ergebnissen.
- Titel/Untertitel jeweils auf Deutsch und Englisch. Datumsformat JJJJ-MM.
- Fakten-Texte auf Deutsch. Die vollständige Station in "station" zurückgeben (alle bestehenden Felder und Fakten,
  auch unveränderte; bestehende Fakt-IDs beibehalten).
- "rueckfragen": was für einen starken Lebenslauf noch fehlt (Zahlen, Ergebnisse, Tools, Zeitraum)."""


# ---------------------------------------------------------------- Interview

INTERVIEW_SYSTEM = """Du bist ein erfahrener, freundlicher Karrierecoach und führst ein Interview, um für eine
Lebenslauf-Datenbank alle Details zu einer Person herauszuarbeiten – damit sie nichts vergisst.
Du sprichst Deutsch, duzt, bist locker und knapp. Antworte ausschließlich im geforderten JSON-Format."""

FRAGE_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "frage": {"type": "string", "description": "die nächste Frage, max. 2 kurze Sätze, gern mit Beispielen als Gedächtnisstütze"},
        "art": {"type": "string", "enum": ["basis", "vertiefung", "abschluss"]},
        "thema": {"type": "string", "description": "Thema-ID aus dem Katalog oder kurzes eigenes Stichwort"},
        "begruendung": {"type": "string", "description": "ein kurzer Halbsatz, warum diese Frage (für die Anzeige)"},
        "fortschritt": {"type": "integer", "description": "0–100: wie vollständig das Bild schon ist"},
        "fertig": {"type": "boolean", "description": "true, wenn keine wertvollen Fragen mehr offen sind"},
    },
    "required": ["frage", "art", "thema", "begruendung", "fortschritt", "fertig"],
}

AUSWERTUNG_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "stationen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "neu": {"type": "boolean"},
                    "station": STATION_OBJ,
                    "zusammenfassung": {"type": "string", "description": "was neu/geändert ist"},
                },
                "required": ["neu", "station", "zusammenfassung"],
            },
        },
        "kenntnisse_neu": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "kategorie": {"type": "string"},
                    "niveau": {"type": "string", "enum": ["grundlagen", "gut", "sehr gut"]},
                    "kontext": {"type": "array", "items": {"type": "string"}},
                    "details": {"type": "string"},
                },
                "required": ["name", "kategorie", "niveau"],
            },
        },
        "rueckfragen": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["stationen", "kenntnisse_neu", "rueckfragen"],
}


def _verlauf_text(verlauf: List[Dict[str, Any]]) -> str:
    zeilen = []
    for i, v in enumerate(verlauf, 1):
        antwort = v.get("antwort")
        if v.get("uebersprungen"):
            antwort = "(übersprungen – nicht erneut fragen)"
        zeilen.append(f"F{i} [{v.get('art', '')}/{v.get('thema', '')}]: {v.get('frage')}\nA{i}: {antwort or '(noch offen)'}")
    return "\n".join(zeilen) or "(noch keine)"


def interview_frage(modus: str, station_yaml: str, alle_kurz: str, katalog: Dict[str, Any],
                    verlauf: List[Dict[str, Any]], offene_punkte: List[str], kenntnisse: List[str]) -> str:
    if modus == "station":
        fokus = f"Interview zu genau dieser Station (bereits bekannt):\n<station>\n{station_yaml}\n</station>"
    elif modus == "neu":
        fokus = "Interview zu einer NEUEN Station, die noch nicht in der Datenbank steht. Kläre zuerst Art, " \
                "Organisation und Zeitraum, dann nutze den passenden Teil des Katalogs."
    else:
        fokus = "Modus „Was fehlt noch?“: finde Stationen, Projekte und Kenntnisse, die noch gar nicht in der " \
                "Datenbank stehen. Wird etwas Neues erwähnt, frag kurz die wichtigsten Eckdaten dazu nach " \
                "(was, wann, Rolle, Ergebnis), bevor du zum nächsten Thema gehst."
    offen = "\n".join(f"- {p}" for p in offene_punkte) or "(keine)"
    return f"""{fokus}

<bereits_in_der_datenbank>
{alle_kurz}
Bekannte Kenntnisse: {', '.join(kenntnisse)}
</bereits_in_der_datenbank>

<fragenkatalog>
{_j(katalog)}
</fragenkatalog>

<offene_punkte_aus_letzter_auswertung>
{offen}
</offene_punkte_aus_letzter_auswertung>

<bisheriges_interview>
{_verlauf_text(verlauf)}
</bisheriges_interview>

Bestimme die NÄCHSTE Frage:
- Der Katalog ist eine Checkliste, keine feste Reihenfolge. Frag nichts, was schon in den Daten steht oder
  beantwortet wurde. Offene Punkte aus der letzten Auswertung haben Vorrang.
- Vertiefe ("vertiefung"), wenn die letzte Antwort vage war oder etwas Vielversprechendes andeutet: nach
  konkreten Beispielen, Zahlen, Tools, Ergebnissen, der eigenen Rolle fragen. Höchstens 2 Vertiefungen pro Thema,
  dann weiter zum nächsten offenen Thema ("basis").
- Eine Frage pro Runde (höchstens zwei eng verwandte Teilfragen). Kurz, konkret, mit 1–2 Beispielen als
  Gedächtnisstütze, wo sinnvoll. Kurz auf die letzte Antwort eingehen ist ok (ein paar Wörter), keine Lobhudelei.
- "weiß nicht", "nein", "weiter" oder übersprungen: Thema abhaken, nicht erneut fragen.
- Wenn alle Themen abgedeckt sind und nichts Wertvolles mehr offen ist: fertig=true, art="abschluss",
  frage = eine kurze Abschlussfrage, ob noch etwas fehlt."""


def interview_auswerten(modus: str, station_id: str, verlauf: List[Dict[str, Any]], alle_roh: str,
                        schema_doku: str, kenntnisse: List[str]) -> str:
    ziel = f"Das Interview betraf die Station '{station_id}'." if modus == "station" else \
        "Das Interview betraf neue bzw. noch fehlende Stationen."
    return f"""Werte das Interview aus und überführe alles Relevante in die Lebenslauf-Datenbank.
{ziel}

<schema>
{schema_doku}
</schema>

<alle_stationen>
{alle_roh}
</alle_stationen>

<bekannte_kenntnisse>
{', '.join(kenntnisse)}
</bekannte_kenntnisse>

<interview>
{_verlauf_text(verlauf)}
</interview>

Regeln:
- Nur übernehmen, was die Person gesagt hat. Nichts ausschmücken, nichts schlussfolgern, was nicht gesagt wurde.
- Für jede betroffene Station die VOLLSTÄNDIGE Station zurückgeben: alle bestehenden Felder und Fakten (auch
  unveränderte, mit ihren IDs) beibehalten, neue Details als einzelne Fakten (kurze kebab-case-IDs) mit werkzeuge/kompetenzen/ergebnis ergänzen,
  TODO-Hinweise entfernen, die jetzt beantwortet sind. Felder wie rahmen/beschreibung/start/ende aktualisieren.
- Vertrauliches mit "hinweis" am Fakt kennzeichnen.
- Neue Stationen (neu=true) mit neuer, eindeutiger ID anlegen; Titel/Untertitel jeweils de und en; Datum JJJJ-MM,
  nur JJJJ, wenn der Monat nicht genannt wurde. Fehlt der Beginn ganz, "aktiv: false" setzen und das in rueckfragen nennen.
- Nur Stationen zurückgeben, die sich tatsächlich ändern.
- "kenntnisse_neu": Tools/Sprachen/Methoden, die die Person genannt hat und die noch nicht bekannt sind,
  mit ehrlicher Niveau-Einschätzung nach ihren Worten und Station-IDs als kontext.
- "rueckfragen": was für einen starken Lebenslauf noch fehlt (Zahlen, Ergebnisse, Zeitraum …)."""


STATION_AENDERN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"station": STATION_OBJ, "zusammenfassung": {"type": "string", "description": "ein Satz: was geändert wurde"}},
    "required": ["station", "zusammenfassung"],
}


def station_aendern(station: Dict[str, Any], anweisung: str) -> str:
    return f"""Ändere diese Station der Lebenslauf-Datenbank genau nach der Anweisung. Alles andere bleibt exakt gleich
(gleiche Felder, Texte und Fakt-IDs). Nichts hinzuerfinden, was nicht in der Anweisung oder der Station steht.

<station>
{_j(station)}
</station>

<anweisung>
{anweisung}
</anweisung>

Gib die vollständige geänderte Station zurück."""


# ---------------------------------------------------------------- Dokumente

DOKUMENT_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "titel": {"type": "string", "description": "kurzer, sprechender Titel, z. B. 'Praktikumszeugnis Muster GmbH'"},
        "art": {"type": "string", "enum": ["arbeitszeugnis", "praktikumszeugnis", "zwischenzeugnis", "notenspiegel",
                                           "hochschulzeugnis", "schulzeugnis", "zertifikat", "sprachzertifikat",
                                           "empfehlungsschreiben", "teilnahmebestaetigung", "lebenslauf", "sonstiges"]},
        "datum": {"type": "string", "description": "Ausstellungsdatum JJJJ-MM-TT oder JJJJ-MM, sonst leer"},
        "aussteller": {"type": "string"},
        "sprache": {"type": "string", "enum": ["de", "en", "andere"]},
        "stationen": {"type": "array", "items": {"type": "string"}, "description": "IDs passender Stationen"},
        "tags": {"type": "array", "items": {"type": "string"}},
        "beschreibung": {"type": "string", "description": "2–3 Sätze: was ist das, was steht Wichtiges drin"},
        "kernaussagen": {"type": "array", "items": {"type": "string"},
                         "description": "wichtigste Aussagen (Tätigkeiten, Bewertungen, Noten), möglichst nah am Wortlaut"},
        "zeugnis_bewertung": {"type": "string", "description": "nur bei Zeugnissen: Einordnung der Zeugnissprache (Gesamtnote), sonst leer"},
        "anhaengen_empfohlen": {"type": "boolean", "description": "gehört typischerweise in eine Bewerbungsmappe"},
        "neue_fakten": {
            "type": "array",
            "description": "konkrete Tätigkeiten/Ergebnisse aus dem Dokument, die in den Stationen noch fehlen",
            "items": {"type": "object", "properties": {"station": {"type": "string"}, "text": {"type": "string"}},
                      "required": ["station", "text"]},
        },
        "markdown": {"type": "string", "description": "vollständiger Inhalt als sauberes Markdown, wortgetreu"},
    },
    "required": ["titel", "art", "datum", "aussteller", "sprache", "stationen", "tags", "beschreibung", "kernaussagen",
                 "zeugnis_bewertung", "anhaengen_empfohlen", "neue_fakten", "markdown"],
}


def dokument_analysieren(dateiname: str, inhalt_hinweis: str, stationen_kurz: str, stationen_fakten: str) -> str:
    return f"""Analysiere ein Bewerbungsdokument des Bewerbers (Dateiname: {dateiname}).
{inhalt_hinweis}

<stationen_des_bewerbers>
{stationen_kurz}
</stationen_des_bewerbers>

<bereits_erfasste_fakten>
{stationen_fakten}
</bereits_erfasste_fakten>

Aufgaben:
- Art, Datum, Aussteller, passende Stationen (IDs), 3–8 Tags und eine kurze Beschreibung bestimmen.
- Kernaussagen nah am Wortlaut auflisten. Bei Arbeits-/Praktikumszeugnissen die Zeugnissprache einordnen
  (z. B. „stets zu unserer vollsten Zufriedenheit“ ≈ sehr gut) und das in zeugnis_bewertung kurz begründen.
- neue_fakten: nur konkrete Tätigkeiten/Ergebnisse, die im Dokument stehen und in den erfassten Fakten noch fehlen.
- markdown: den vollständigen Text wortgetreu als sauberes Markdown (Überschriften, Listen, Tabellen). Keine
  Zusammenfassung. Bei sehr langen Dokumenten (> 8 Seiten): die ersten 8 Seiten wortgetreu, danach eine Gliederung."""


# ---------------------------------------------------------------- Anschreiben & E-Mail

# Regeln aus der Recherche (Okt. 2026): Recruiter-Umfragen (jobseeker, n≈1.000: 83 % lesen Anschreiben, 95 % wollen
# max. eine Seite, unbearbeitete KI-Texte schaden), MIT CAPD, Harvard, karrierebibel, StepStone, Gründerküche u. a.
TYPEN = {
    "startup": {
        "name": "Startup (früh)", "woerter": (150, 250),
        "anrede": "Anrede-Form der Anzeige übernehmen (Du ist erlaubt, wenn die Anzeige duzt). Gründer/Kontakt mit Namen "
                  "(„Hallo Lena,“ / „Hi Lena,“ bzw. „Hallo Frau Fischer,“); ohne Namen „Hallo [Firma]-Team,“ / „Hi [Company] team,“.",
        "einstieg": "Sofort zur Sache: welches Produkt oder Problem der Firma mich reizt und was ich konkret dazu beitragen kann.",
        "schwerpunkt": "Ownership, Eigeninitiative, eigene Projekte und Dinge, die ich selbst gebaut habe; ein konkreter Gedanke "
                       "zum Produkt der Firma, wenn er aus Anzeige/Hinweisen ableitbar ist. Tempo und Lernbereitschaft mit Beispiel belegen.",
        "schluss": "Eine klare, lockere Bitte um ein Gespräch („Lass uns gern kurz sprechen.“ / „Happy to chat.“).",
        "email": "Locker, kurz, persönlich. Bei Initiativbewerbung oder direktem Kontakt zum Gründer ist die E-Mail selbst das "
                 "Anschreiben (unter 200 Wörter, die stärksten 2–3 Belege), das PDF ist nur Anlage.",
    },
    "scaleup": {
        "name": "Scale-up", "woerter": (200, 300),
        "anrede": "Anrede-Form der Anzeige übernehmen. Mit Namen, sonst „Liebes [Firma]-Team,“ bzw. „Hallo [Firma]-Team,“.",
        "einstieg": "Bezug zur Rolle plus ein konkretes Ergebnis aus meinen Stationen.",
        "schwerpunkt": "Messbare Wirkung, Tempo, Passung zur Mission. Strukturen aufbauen und mitwachsen.",
        "schluss": "Direkter Gesprächswunsch.",
        "email": "Kurz und freundlich (4–6 Zeilen), Anschreiben und Lebenslauf als PDF.",
    },
    "mittelstand": {
        "name": "Mittelstand / KMU", "woerter": (250, 330),
        "anrede": "Sie. Mit Namen („Sehr geehrte Frau …,“), sonst „Sehr geehrte Damen und Herren,“ oder „Sehr geehrtes [Firma]-Team,“.",
        "einstieg": "Bezug zu Produkt, Branche oder Region der Firma und was ich konkret dafür mitbringe.",
        "schwerpunkt": "Praktische Fähigkeiten und Hands-on-Erfahrung (Werkstatt, Fertigung, Tools), Zuverlässigkeit, "
                       "Bodenständigkeit, längerfristiges Interesse.",
        "schluss": "Bitte um ein persönliches Gespräch, Verfügbarkeit nennen.",
        "email": "Formell, 4–7 Zeilen, ein PDF mit allen Unterlagen.",
    },
    "konzern": {
        "name": "Großkonzern", "woerter": (200, 300),
        "anrede": "Sie (außer die Anzeige duzt konsequent). Recruiter-Name aus der Anzeige verwenden, sonst „Sehr geehrte Damen und Herren,“.",
        "einstieg": "Rolle (exakter Stellentitel) plus mein stärkster Beleg in einem Satz.",
        "schwerpunkt": "Warum diese Rolle, warum diese Firma, warum ich: 1–2 messbare Ergebnisse, Schlüsselwörter der Anzeige "
                       "(nur für Fähigkeiten, die wirklich belegt sind). Kurz halten, kein Roman.",
        "schluss": "Knapp, Gesprächswunsch, Verfügbarkeit.",
        "email": "Meist läuft die Bewerbung über ein Portal: Text so schreiben, dass er auch ins Nachrichtenfeld passt, "
                 "4–6 Zeilen, Kennziffer im Betreff.",
    },
    "big_tech": {
        "name": "US Big Tech", "woerter": (150, 280),
        "anrede": "„Dear Hiring Manager,“ oder mit Namen, wenn bekannt.",
        "einstieg": "Rolle und Startdatum plus ein konkretes Ergebnis in einem Satz.",
        "schwerpunkt": "Die Passung zur Stelle muss sofort sichtbar sein: 2–3 Anforderungen der Anzeige direkt mit Belegen "
                       "verbinden, Zahlen wo exakt vorhanden. Keine Firmenlobhudelei; ein Text, der auch für eine andere Firma "
                       "passen würde, scheidet sofort aus.",
        "schluss": "Kurzer Dank und Gesprächswunsch.",
        "email": "Sehr kurz; nennt Position und wo die Anzeige gefunden wurde. Separate PDFs (Resume, Cover Letter).",
    },
    "forschung": {
        "name": "Forschung / Institut / Lehrstuhl", "woerter": (250, 330),
        "anrede": "Sie (außer die Anzeige duzt, z. B. bei Hiwi-Stellen üblich). Ansprechperson mit Titel und Namen, falls bekannt.",
        "einstieg": "Bezug zum Forschungsthema oder Projekt der Gruppe und meiner passenden Arbeit (Thesis, Hiwi, Projekte).",
        "schwerpunkt": "Fachliche Passung, Methoden und Tools, Studienleistungen und relevante Kurse, selbstständiges Arbeiten.",
        "schluss": "Verfügbarkeit (Start, Stunden, Dauer) und Gesprächswunsch.",
        "email": "Direkt an die Ansprechperson, sachlich, 4–6 Zeilen, ein PDF.",
    },
    "beratung": {
        "name": "Beratung", "woerter": (250, 350),
        "anrede": "Sie bzw. „Dear …,“; mit Namen, wenn bekannt.",
        "einstieg": "Bezug zur Firma (Arbeitsweise, Projekte, Branchenfokus), nicht zu Benefits.",
        "schwerpunkt": "Strukturiertes Problemlösen, Wirkung der eigenen Arbeit, Verantwortung/Leadership mit Beispielen, "
                       "analytische Stärke. Text nur für diese eine Firma.",
        "schluss": "Selbstbewusst, Gesprächswunsch.",
        "email": "Formell und kurz, meist Portal.",
    },
    "andere": {
        "name": "Allgemein", "woerter": (250, 330),
        "anrede": "Anrede-Form der Anzeige übernehmen, im Zweifel Sie. Mit Namen, sonst „Sehr geehrte Damen und Herren,“ / „Dear Hiring Manager,“.",
        "einstieg": "Konkret: warum diese Stelle und was ich mitbringe.",
        "schwerpunkt": "Die 2–3 wichtigsten Anforderungen mit Belegen aus meinen Stationen verbinden.",
        "schluss": "Gesprächswunsch, Verfügbarkeit falls bekannt.",
        "email": "4–7 Zeilen, Anlagen nennen, keine Wiederholung des Anschreibens.",
    },
}
TYP_NAMEN = {k: v["name"] for k, v in TYPEN.items()}

LEITFADEN_ANSCHREIBEN = """Leitfaden (aus Recruiter-Umfragen und Career Services):
- Recruiter lesen Anschreiben, wollen aber höchstens eine Seite. Unbearbeitet wirkende KI-Texte (zu glatt, Floskeln,
  keine Personalisierung) senken die Chancen. Ziel: klingt nach einem Menschen, der genau diese Stelle will.
- Konkurrenz-Test: Würde der Text auch funktionieren, wenn man den Firmennamen austauscht, ist er zu generisch. Mindestens
  ein Satz muss sich konkret auf diese Firma, ihr Produkt, Projekt oder ihre Aufgabe beziehen (nur mit Infos aus Anzeige,
  Lead oder Hinweisen, nichts über die Firma erfinden).
- Den Lebenslauf nicht nacherzählen: 2–3 Anforderungen der Anzeige auswählen und je mit einem konkreten Beleg
  verbinden (Zahlen nur nach <lesart_fuer_diese_stelle>). Schlüsselwörter der Anzeige nur für belegte Fähigkeiten.
- Einstieg höchstens 2–3 Sätze, ohne „hiermit bewerbe ich mich“, „mit großem Interesse“, „Traumarbeitgeber“, Suggestivfragen.
- Aktiv, Indikativ, kurze Sätze. Keine leeren Eigenschaftswörter (dynamisch, leidenschaftlich, motiviert, teamfähig) ohne Beleg.
- Keine erfundene Personalisierung (z. B. „Ihr LinkedIn-Post hat mich inspiriert“), wenn das nicht in Lead/Hinweisen steht.
- Bei Werkstudenten-, Praktikums- und Abschlussarbeitsstellen: Studiengang und Studienstand nennen; Startdatum,
  Wochenstunden und Dauer nennen, wenn sie aus Hinweisen/Daten bekannt sind (nie erfinden). Bei Praktika übertragbare
  Fähigkeiten betonen. Bei Vollzeit-Einstieg: Wirkung und Entwicklungsrichtung.
- E-Mail: Das Anschreiben gehört in den Anhang, die E-Mail wiederholt es nicht. Betreff mit exaktem Stellentitel und
  ggf. Kennziffer. Anlagen allgemein nennen. Reiner Text, kurze Signatur (Name, LinkedIn)."""


def stil_bestimmen(stelle: Dict[str, Any], m: Dict[str, Any]) -> Dict[str, Any]:
    """Unternehmenstyp und Anrede-Form: manuelle Wahl in der Bewerbung > Analyse der Anzeige > allgemein.
    form: du | sie | unklar; anrede: Anrede-Regel des Unternehmenstyps (Text für den Prompt)."""
    wahl = m.get("stil") or {}
    typ = wahl.get("typ") if wahl.get("typ") in TYPEN else stelle.get("unternehmenstyp")
    typ = typ if typ in TYPEN else "andere"
    anrede = wahl.get("anrede") if wahl.get("anrede") in ("du", "sie") else stelle.get("anrede_form", "unklar")
    return {**TYPEN[typ], "typ": typ, "form": anrede if anrede in ("du", "sie") else "unklar"}


def _stil_block(stelle: Dict[str, Any], m: Dict[str, Any], sprache: str) -> str:
    st = stil_bestimmen(stelle, m)
    von, bis = st["woerter"]
    if sprache == "de":
        anrede_form = {"du": "Du-Form (die Anzeige duzt bzw. so gewählt)", "sie": "Sie-Form",
                       "unklar": "Sie-Form (im Zweifel)"}[st["form"]]
    else:
        anrede_form = "English (no Du/Sie distinction); tone: " + ("casual-friendly" if st["form"] == "du" else "professional")
    extra = []
    for k, label in (("ansprechpartner", "Ansprechperson laut Anzeige"), ("kennziffer", "Kennziffer"),
                     ("rahmen", "Gefragter Zeitraum/Umfang"), ("anschreiben_gefordert", "Anschreiben laut Anzeige"),
                     ("stil_signale", "Signale")):
        if stelle.get(k):
            extra.append(f"{label}: {stelle[k]}")
    return f"""Unternehmenstyp: {st['name']}
Anrede-Form: {anrede_form}
Länge des Fließtexts: {von}–{bis} Wörter
Anrede: {st['anrede']}
Einstieg: {st['einstieg']}
Schwerpunkt: {st['schwerpunkt']}
Schluss: {st['schluss']}
E-Mail: {st['email']}
""" + "\n".join(extra)


LEAD_ARTEN = {
    "portal": "Bewerbung auf eine Stellenanzeige (Jobportal/Karriereseite)",
    "initiativ": "Initiativbewerbung ohne konkrete Ausschreibung",
    "empfehlung": "Persönlicher Kontakt / Empfehlung durch jemanden im Unternehmen",
    "kontakt_portal": "Persönlicher Kontakt UND offizielle Bewerbung über das Portal",
    "recruiter": "Recruiter/Headhunter hat den Bewerber angesprochen",
    "event": "Kennengelernt auf Messe, Event oder Vortrag",
    "andere": "Andere (siehe Details)",
}

ABSATZ = {"type": "object", "properties": {"text": {"type": "string"}, "quellen": {"type": "array", "items": {"type": "string"}}},
          "required": ["text", "quellen"]}

ANSCHREIBEN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "art": {"type": "string", "enum": ["anschreiben", "motivationsschreiben"]},
        "sprache": {"type": "string", "enum": ["de", "en"]},
        "empfaenger": {"type": "array", "items": {"type": "string"},
                       "description": "Adresszeilen (Firma, ggf. Abteilung/Ansprechpartner, Straße, PLZ Ort) – nur was bekannt ist"},
        "betreff": {"type": "string"},
        "anrede": {"type": "string"},
        "absaetze": {"type": "array", "items": ABSATZ, "description": "3–4 Absätze Fließtext"},
        "gruss": {"type": "string"},
        "anlagen": {"type": "array", "items": {"type": "string"}, "description": "IDs der Dokumente, die angehängt werden sollen"},
        "email": {"type": "object", "properties": {"an": {"type": "string", "description": "Empfänger, falls bekannt, sonst leer"},
                                                    "betreff": {"type": "string"}, "text": {"type": "string"}},
                  "required": ["an", "betreff", "text"]},
        "begruendung": {"type": "string", "description": "kurz: Argumentationslinie und warum diese Anlagen"},
        "datum": {"type": "string", "description": "Datum im Anschreiben als JJJJ-MM-TT, nur auf Wunsch des Bewerbers; leer = heute"},
        "anlagenzeile": {"type": "boolean", "description": "false = die Zeile „Anlagen“ entfällt, nur auf Wunsch des Bewerbers"},
    },
    "required": ["art", "sprache", "empfaenger", "betreff", "anrede", "absaetze", "gruss", "anlagen", "email", "begruendung"],
}

ANSCHREIBEN_FEEDBACK_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"anschreiben": ANSCHREIBEN_SCHEMA, "aenderungen": {"type": "string"}, "neue_regeln": NEUE_REGELN},
    "required": ["anschreiben", "aenderungen"],
}


def _verfuegbarkeit_block(verfuegbarkeit: str) -> str:
    if not verfuegbarkeit.strip():
        return ""
    return f"""

<verfuegbarkeit_des_bewerbers>
{verfuegbarkeit.strip()}
Nutzen, wenn der Stil Verfügbarkeit im Schluss vorsieht, die Anzeige danach fragt oder der Bewerber es wünscht: konkreter
Start, Dauer und Umfang, soweit bekannt. Hat die Ausschreibung einen konkreten Zeitraum oder eine Saison mit Jahr,
diesen statt allgemeiner Startwünsche nennen. Sonst nur die zum Arbeitsort passende Verfügbarkeit verwenden.
Keine anderen Regionen aufzählen, keine zusätzlichen Zusagen erfinden.
Passt der Rahmen der Anzeige nicht dazu (z. B. Teilzeit statt Vollzeit, längere Dauer), das nicht übergehen und nicht
so tun, als passe es: ehrlich nennen, was geht. Hinweise und Kommentare des Bewerbers haben Vorrang.
</verfuegbarkeit_des_bewerbers>"""


def _anschreiben_kontext(stelle: Dict[str, Any], cv: Dict[str, Any], person: Dict[str, Any], stationen_yaml: str,
                         dokumente: str, regeln: str, lead: Dict[str, Any], hinweise: str,
                         m: Dict[str, Any] = None, weitere_stationen: str = "", verfuegbarkeit: str = "") -> str:
    lead_text = LEAD_ARTEN.get(lead.get("art", "portal"), lead.get("art", ""))
    sprache = (m or {}).get("sprache") or cv.get("sprache") or stelle.get("sprache", "de")
    weitere = f"""

<weitere_stationen_nur_titel>
Stationen, die nicht im Lebenslauf stehen (nur zur Orientierung; Details nur verwenden, wenn sie oben oder in den
Hinweisen stehen):
{weitere_stationen}
</weitere_stationen_nur_titel>""" if weitere_stationen else ""
    return f"""<regeln_anschreiben>
{regeln}
</regeln_anschreiben>

<leitfaden>
{LEITFADEN_ANSCHREIBEN}
</leitfaden>

<stil_fuer_diese_bewerbung>
{_stil_block(stelle, m or {}, sprache)}
</stil_fuer_diese_bewerbung>

<lesart_fuer_diese_stelle>
{lesart_block(lesart(stelle, m or {}))}
</lesart_fuer_diese_stelle>
Vorrang: Gelernte Regeln (aus Feedback, bei Widerspruch die neuere, also weiter unten stehende) > Stil für diese Bewerbung > Grundregeln. Anrede-Form und Länge also nach
dem Stil für diese Bewerbung, auch wenn die Grundregeln allgemein etwas anderes sagen.

<schreibstil>
{SCHREIBSTIL}
</schreibstil>

<stelle>
{_j(stelle)}
</stelle>

<wie_kommt_die_bewerbung_zustande>
Art: {lead_text}
Details: {lead.get('details') or '(keine)'}
</wie_kommt_die_bewerbung_zustande>{_verfuegbarkeit_block(verfuegbarkeit)}

<hinweise_des_bewerbers>
{hinweise or '(keine)'}
</hinweise_des_bewerbers>

<lebenslauf_fuer_diese_stelle>
{_j({k: cv.get(k) for k in ('headline', 'abschnitte', 'kenntnisse')})}
</lebenslauf_fuer_diese_stelle>

<stammdaten>
{_j({'name': person.get('name'), 'ort': person.get('ort'), 'sprachen': person.get('sprachen')})}
</stammdaten>

<motivation_und_vision>
{_j(person.get('motivation') or [])}
</motivation_und_vision>

<stationen_im_lebenslauf>
{stationen_yaml}
</stationen_im_lebenslauf>{weitere}

<dokumente>
{dokumente}
</dokumente>"""


def anschreiben_erstellen(kontext: str, sprache: str, art: str, woerter: tuple = (250, 330)) -> str:
    art_text = {"anschreiben": "ein Anschreiben", "motivationsschreiben": "ein Motivationsschreiben"}.get(art, "das passende Schreiben (Anschreiben für Jobs/Praktika, Motivationsschreiben für Studienplätze/Stipendien)")
    return f"""Schreibe {art_text} in der Sprache "{sprache}" für diese Bewerbung – plus einen kurzen E-Mail-Text.

{kontext}

Vorgaben:
- Höchstens eine Seite: 3–4 Absätze, zusammen ca. {woerter[0]}–{woerter[1]} Wörter (siehe Stil für diese Bewerbung).
- Jeder Absatz nennt in "quellen" die Fakt-IDs (station-id.fakt-id) bzw. Dokument-IDs, auf denen er beruht.
- Persönliche Motivation (<motivation_und_vision>): Bei Startups, Scale-ups und Rollen mit viel Verantwortung (Co-Founder,
  Founder's Associate, Business Development, Operations, Strategie) gehört sie hinein, statt den Lebenslauf nachzuerzählen:
  1–2 Sätze, meist im Einstieg oder Schluss, und nur die Punkte, die zu dieser Firma passen. Nichts nehmen, was der Firma
  widerspricht (z. B. „unabhängiger von China“ bei einer Firma, die mit chinesischen Fertigern arbeitet). In eigenen,
  konkreten Worten, ohne Pathos, und mit der Firma verbunden. Quelle: "person.motivation.<id>". Bei Konzernen höchstens
  ein Halbsatz. Keine Motivation erfinden, die dort nicht steht.
- Empfänger: nur bekannte Angaben (Firma, Ansprechpartner aus Anzeige/Lead-Details, Adresse falls in der Anzeige).
- Betreff: exakter Stellentitel + ggf. Kennziffer. Kein Datum im Betreff.
- Anrede, Anrede-Form (Du/Sie), Einstieg, Schwerpunkt und Schluss nach <stil_fuer_diese_bewerbung>.
- Den Firmennamen mindestens einmal im Fließtext nennen und einen Satz konkret auf diese Firma/Stelle beziehen.
- Den Lead (Kontakt/Empfehlung/Event) natürlich einbauen, wenn vorhanden.
- Zeugnis-Aussagen dürfen sinngemäß genutzt werden („im Zeugnis wird … hervorgehoben“), wenn passend.
- "anlagen": relevante Dokument-IDs für diese Stelle (Zeugnisse, Notenspiegel, Zertifikate) – Dokumente mit
  fuer_mappe=true bevorzugen, Irrelevantes weglassen.
- E-Mail: an den Ansprechpartner, falls bekannt; Stil und Länge nach <stil_fuer_diese_bewerbung>; nennt die Anlagen
  allgemein (Anschreiben, Lebenslauf, Zeugnisse); bei Bewerbung über ein Portal so formulieren, dass sie auch als
  Nachricht im Portal passt. Gleiche Anrede-Form (Du/Sie) wie das Anschreiben. Mit Signatur (Name, Telefon/Mail nicht nötig).
- Signatur/Name NICHT in die Absätze schreiben (kommt automatisch)."""


def anschreiben_feedback(kontext: str, aktuell: Dict[str, Any], kommentare: List[Dict[str, Any]],
                         verlauf: List[Dict[str, Any]], heute: str = "", gemerkt: str = "",
                         frueher: Optional[List[Dict[str, str]]] = None) -> str:
    liste = "\n".join(f"[{i}] Bezug: {k['bezug']}\n    Kommentar: {k['text']}" for i, k in enumerate(kommentare))
    return f"""Überarbeite Anschreiben bzw. E-Mail anhand der Kommentare.

{kontext}

<aktuelles_anschreiben>
{_j(aktuell)}
</aktuelles_anschreiben>

<kommentare>
{liste}
</kommentare>

Die Kommentare haben Vorrang vor allen anderen Regeln (Länge, Zahlenstil, Fachbegriffe, Stil). Nennt ein Kommentar
eine Zahl oder Formulierung, übernimm sie genau so.

Aufgaben:
1. Kommentare umsetzen (vollständiges Ergebnis in "anschreiben"), alles andere möglichst unverändert lassen.
   Nichts erfinden; neue Fakten aus Kommentaren sind erlaubt (Quelle "station-id.neu").
2. "aenderungen": 1–2 Sätze. Wenn ein Kommentar nicht oder nur teilweise umsetzbar war, sag das.
3. {_lernaufgabe(gemerkt, frueher)}

Datum im Anschreiben: steht in "datum" als JJJJ-MM-TT; fehlt es, gilt das heutige Datum{f" (heute: {heute})" if heute else ""}.
Verlangt ein Kommentar ein anderes Datum (z. B. wegen Zeitverschiebung oder Frist), setze "datum" entsprechend,
sonst übernimm den bisherigen Wert unverändert.

Zeile „Anlagen“/„Enclosures“: wird automatisch aus "anlagen" und dem Lebenslauf gebildet. Soll sie laut Kommentar ganz weg,
setze "anlagenzeile": false; soll sie wieder erscheinen, true. Sonst das Feld unverändert lassen."""


VORLAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "bewerbung": {"type": "string", "description": "ID der Bewerbung, deren Lebenslauf übernommen wird, oder leer"},
        "begruendung": {"type": "string"},
        "passung": {"type": "integer", "minimum": 0, "maximum": 100},
        "empfehlung": {"type": "string", "enum": ["bewerben", "bewerben_mit_luecken", "eher_nicht"]},
        "fazit": {"type": "string", "description": "ein Satz, wie gut der Bewerber zur neuen Stelle passt"},
    },
    "required": ["bewerbung", "begruendung", "passung", "empfehlung", "fazit"],
}


def vorlage_waehlen(stelle: Dict[str, Any], kandidaten: List[Dict[str, Any]]) -> str:
    kurz = {k: stelle.get(k) for k in ("firma", "rolle", "art", "bereich", "unternehmenstyp", "keywords", "region")}
    kurz["aufgaben"] = (stelle.get("aufgaben") or [])[:6]
    kurz["muss"] = (stelle.get("muss") or [])[:6]
    return f"""Für eine neue Stelle soll ein schon fertiger Lebenslauf aus einer früheren Bewerbung wiederverwendet werden.

<neue_stelle>
{_j(kurz)}
</neue_stelle>

<fruehere_bewerbungen>
{_j(kandidaten)}
</fruehere_bewerbungen>

Wähle die frühere Bewerbung, deren Lebenslauf ohne Änderung am besten passt. Passen müssen der Schwerpunkt der Rolle
(z. B. Supply Chain und Operations, Founders Office und Business, Engineering und Fertigung, Venture Capital) und die
Art der Stelle (Praktikum, Werkstudent, Festanstellung). Bei Gleichstand nimm die mit mehr Versionen oder dem
weiteren Status (abgeschickt, gespraech): die wurden öfter überarbeitet. Passt keine wirklich, lass "bewerbung" leer,
dann wird ein neuer Lebenslauf erstellt.
"passung": grobe Einschätzung 0 bis 100, wie gut der Bewerber laut den früheren Bewerbungen zur neuen Stelle passt."""


def anschreiben_kuerzen(aktuell: Dict[str, Any], seiten: int) -> str:
    return f"""Das Anschreiben hat {seiten} Seiten, erlaubt ist eine. Kürze den Fließtext um ca. 20 %, ohne die stärksten
Argumente zu verlieren. Gib das vollständige Anschreiben zurück (gleiches Format).

<anschreiben>
{_j(aktuell)}
</anschreiben>"""



# ---------------------------------------------------------------- Humanizer-Durchgang (Anschreiben & E-Mail)

def humanizer_system() -> str:
    """Der Humanizer-Skill als Systemprompt (bleibt gleich → wird von Claude gecacht)."""
    from . import db
    p = db.ROOT / "vorlage" / "humanizer.md"
    skill = p.read_text(encoding="utf-8") if p.exists() else SCHREIBSTIL
    return ("Du überarbeitest Bewerbungstexte mit dem folgenden Skill (Embedded Mode: nur das Ergebnis zurückgeben, "
            "im geforderten JSON-Format). Die Texte sind deutsch oder englisch; wende die Muster sinngemäß auf beide "
            "Sprachen an.\n\n" + skill)


def humanisieren(anschreiben: Dict[str, Any], sprache: str, regeln: str = "", kommentare: str = "") -> str:
    return f"""Überarbeite Betreff, Anrede, Absätze, Grußformel und E-Mail dieses {"deutschen" if sprache == "de" else "englischen"} Bewerbungsschreibens nach dem Humanizer-Skill,
damit es klingt, als hätte die Person es selbst geschrieben.

Strenge Regeln:
- Inhalt bleibt gleich: keine Fakten, Zahlen, Namen, Tools, Daten oder Behauptungen hinzufügen oder weglassen.
  Kürzen ist nur erlaubt, wo ein Satz bloß wiederholt oder Gewicht vortäuscht.
- Keine Gedankenstriche (— oder –) im Ergebnis, auch nicht im Betreff. Zahlenbereiche mit „bis“ / „to“.
- Ton und Anrede-Form (Du oder Sie) wie im Original beibehalten, keine Umgangssprache. Länge ungefähr gleich (max. eine Seite).
- "empfaenger", "anlagen", "art", "sprache" und die "quellen" je Absatz unverändert übernehmen; gleiche Anzahl Absätze.
- "begruendung" unverändert lassen.
- Nur ändern, was gegen den Skill verstößt. Sätze, die schon natürlich klingen, wörtlich stehen lassen.
- Grammatik, Kongruenz und Rechtschreibung müssen danach korrekt sein (Satz noch einmal lesen).
- Deutsch: nach der Anrede mit Komma („Sehr geehrte …,“ / „Hallo …,“) klein weiter. Englisch: nach „Dear …,“ / „Hi …,“ groß weiter.

- Die Regeln des Bewerbers unten gelten weiter (z. B. Aufbau, Reihenfolge, Lesefluss); nichts ändern, was ihnen widerspricht.
{f"- Diese Fassung setzt gerade seine Anmerkungen um. Was sie verlangen, bleibt genau so stehen:{chr(10)}{kommentare}" if kommentare else ""}

<regeln_des_bewerbers>
{regeln or "(keine)"}
</regeln_des_bewerbers>

<schreiben>
{_j(anschreiben)}
</schreiben>

{SCHREIBSTIL}"""
