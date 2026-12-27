"""Prompts und JSON-Schemas für die Stellensuche (Phase 1: Suchinterview und Suchprofil).

Eigene Datei, damit prompts.py nicht weiter wächst. Das Frage-Schema teilt sich das Suchinterview mit den
Stationen-Interviews.
"""
from __future__ import annotations

import json
from typing import Any, Dict, List

from . import prompts
from .prompts import _verlauf_text

FRAGE_SCHEMA = prompts.FRAGE_SCHEMA  # gleiches Frage-Format wie die Stationen-Interviews

ARTEN = ["praktikum", "werkstudent", "festanstellung", "abschlussarbeit", "trainee", "freelance"]
UMFANG = ["vollzeit", "teilzeit", "egal"]
REMOTE = ["egal", "bevorzugt", "nur", "nein"]
GEWICHTE = ["hoch", "mittel", "niedrig"]

ERSTE_FRAGE = ("Erzähl einfach frei: Was suchst du gerade, ab wann und für wie lange? Und was steht danach an, "
               "zum Beispiel ein Masterstart oder ein fester Einstieg?")
ERSTE_FRAGE_UPDATE = ("Was hat sich an deiner Suche geändert, seit wir das Profil angelegt haben? "
                      "Zeitraum, Bereiche, Orte, alles ist offen.")

INTERVIEW_SYSTEM = """Du bist ein erfahrener Karrierecoach. In einem kurzen Gespräch klärst du, welche Stelle eine
Person gerade sucht, damit danach gezielt Stellen gesucht und bewertet werden können.
Du sprichst Deutsch, duzt, bist locker und knapp. Keine Gedankenstriche, keine Floskeln, kein Lob.
Antworte ausschließlich im geforderten JSON-Format."""

PROFIL_SYSTEM = """Du bist ein erfahrener Karrierecoach und Recruiter mit gutem Überblick über den deutschen und
europäischen Arbeitsmarkt, besonders Startups, Venture Capital und Tech. Du fasst Gespräche präzise zusammen und
erfindest nichts dazu. Antworte ausschließlich im geforderten JSON-Format."""

THEMEN: Dict[str, str] = {
    "situation": "Was machst du gerade, warum suchst du jetzt, was kommt danach (z. B. Master ab Oktober)?",
    "zeitraum": "Frühester und spätester Start (Monat/Jahr), Dauer, Verlängerung oder Teilzeit danach möglich?",
    "art_umfang": "Praktikum, Werkstudent, Festanstellung, Abschlussarbeit; Vollzeit oder Teilzeit",
    "bereiche": "Rollen und Aufgaben, die reizen (z. B. Founders Associate, VC, BizOps, Strategy, Produkt)",
    "firmen": "Firmentyp, Phase und Größe, Branchen, Beispiele für Wunschfirmen oder Vorbilder",
    "ort": "Städte, Remote, Umzug, Ausland",
    "sprache": "Arbeitssprache(n)",
    "verguetung": "Untergrenze oder wie wichtig Bezahlung ist",
    "muss_nogo": "Was muss unbedingt passen, was ist ausgeschlossen (z. B. Zeitarbeit, Konzern)?",
    "ziel": "Was soll die Stelle konkret bringen (Netzwerk, Übernahme, Referenz)? Persönliche Motivation klärt ein anderes Gespräch, nicht danach fragen.",
}

PROFIL_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "zusammenfassung": {"type": "string", "description": "2 bis 4 Sätze: Situation und was gesucht wird"},
        "hart": {
            "type": "object",
            "description": "Kriterien, nach denen ohne KI gefiltert wird. Unbekanntes leer lassen bzw. 'egal'.",
            "properties": {
                "start_fruehestens": {"type": "string", "description": "JJJJ-MM oder leer"},
                "start_spaetestens": {"type": "string", "description": "JJJJ-MM oder leer"},
                "dauer_monate": {"type": "integer", "description": "gewünschte Dauer in Monaten, 0 = offen/unbefristet"},
                "umfang": {"type": "string", "enum": UMFANG},
                "arten": {"type": "array", "items": {"type": "string", "enum": ARTEN}},
                "orte": {"type": "array", "items": {"type": "string"}, "description": "Städte/Regionen, 'Remote' als eigener Ort erlaubt"},
                "remote": {"type": "string", "enum": REMOTE},
                "sprachen": {"type": "array", "items": {"type": "string"}, "description": "ISO-Kürzel, z. B. de, en"},
                "ausschluss": {"type": "array", "items": {"type": "string"}, "description": "Ausschlusswörter für Titel/Firma"},
            },
            "required": ["start_fruehestens", "start_spaetestens", "dauer_monate", "umfang", "arten", "orte",
                         "remote", "sprachen", "ausschluss"],
        },
        "weich": {
            "type": "array",
            "description": "Wünsche, die die Bewertung gewichten, aber nicht filtern",
            "items": {
                "type": "object",
                "properties": {"text": {"type": "string"}, "gewicht": {"type": "string", "enum": GEWICHTE}},
                "required": ["text", "gewicht"],
            },
        },
        "kategorien": {
            "type": "array",
            "description": "3 bis 6 Suchkategorien, wichtigste zuerst",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string", "description": "kurze kebab-case-ID"},
                    "name": {"type": "string"},
                    "beschreibung": {"type": "string", "description": "ein Satz: was für Stellen das sind"},
                    "suchbegriffe": {"type": "array", "items": {"type": "string"},
                                     "description": "4 bis 8 Begriffe, wie sie in Anzeigentiteln stehen, deutsch und englisch"},
                    "warum": {"type": "string", "description": "ein Satz: warum das zur Person passt"},
                },
                "required": ["id", "name", "beschreibung", "suchbegriffe", "warum"],
            },
        },
        "rueckfragen": {"type": "array", "items": {"type": "string"},
                        "description": "was für eine gute Suche noch unklar ist (höchstens 3)"},
    },
    "required": ["zusammenfassung", "hart", "weich", "kategorien", "rueckfragen"],
}


def _j(x: Any) -> str:
    return json.dumps(x, ensure_ascii=False, indent=1)


def interview_frage(verlauf: List[Dict[str, Any]], profil_text: str, lebenslauf_kurz: str,
                    offene_punkte: List[str], heute: str) -> str:
    offen = "\n".join(f"- {p}" for p in offene_punkte) or "(keine)"
    return f"""Ziel: ein Suchprofil, mit dem danach Stellen gesucht und bewertet werden. Harte Kriterien filtern
(Zeitraum, Umfang, Art, Ort, Sprache, Ausschlüsse), weiche Kriterien gewichten (Bereiche, Firmentyp, Ziele).
Heute ist {heute}.

<lebenslauf_kurz>
{lebenslauf_kurz}
</lebenslauf_kurz>

<bisheriges_suchprofil>
{profil_text or "(noch keins)"}
</bisheriges_suchprofil>

<themen>
{_j(THEMEN)}
</themen>

<offene_punkte_aus_letzter_auswertung>
{offen}
</offene_punkte_aus_letzter_auswertung>

<bisheriges_gespraech>
{_verlauf_text(verlauf)}
</bisheriges_gespraech>

Bestimme die NÄCHSTE Frage:
- Die Themen sind eine Checkliste, keine Reihenfolge. Frag nichts, was schon beantwortet ist oder aus Lebenslauf
  und bisherigem Profil klar hervorgeht. Offene Punkte haben Vorrang.
- Das Gespräch soll kurz bleiben, insgesamt etwa 6 bis 10 Fragen. Fasse verwandte Themen zusammen.
- Zeitangaben konkret machen lassen (Monat und Jahr). Bei Bereichen nach Beispielen fragen, gern mit
  2 bis 3 eigenen Vorschlägen, die zum Lebenslauf passen.
- "weiß nicht", "egal", "weiter" oder übersprungen: Thema abhaken, nicht erneut fragen.
- Eine Frage pro Runde, höchstens zwei kurze Sätze.
- fertig=true, sobald Zeitraum, Art, Umfang, Orte und die gesuchten Bereiche klar sind und mindestens zwei
  weiche Kriterien bekannt sind. Dann art="abschluss" und eine kurze Frage, ob noch etwas fehlt."""


def profil_auswerten(verlauf: List[Dict[str, Any]], profil_text: str, lebenslauf_kurz: str, heute: str) -> str:
    return f"""Fasse das Gespräch zu einem Suchprofil zusammen. Heute ist {heute}.

<lebenslauf_kurz>
{lebenslauf_kurz}
</lebenslauf_kurz>

<bisheriges_suchprofil>
{profil_text or "(noch keins)"}
</bisheriges_suchprofil>

<gespraech>
{_verlauf_text(verlauf)}
</gespraech>

Regeln:
- Nur übernehmen, was gesagt wurde oder eindeutig daraus folgt. Gibt es ein bisheriges Profil, gilt es weiter,
  soweit das Gespräch nichts anderes sagt.
- Relative Zeitangaben ("ab Januar") in JJJJ-MM umrechnen, bezogen auf heute. start_spaetestens nur setzen,
  wenn es eine echte Grenze gibt (z. B. Masterstart minus Dauer).
- Harte Kriterien eng halten: nur, was eine Stelle wirklich ausschließt. Alles andere gehört zu "weich".
- Kategorien: 3 bis 6 sinnvolle Suchrichtungen, die zu Wünschen und Lebenslauf passen, wichtigste zuerst.
  Suchbegriffe so, wie sie in echten Anzeigentiteln stehen (z. B. "Founders Associate", "Founder's Associate",
  "CEO Office Intern", "Venture Capital Praktikum"), deutsch und englisch gemischt.
- Texte kurz und sachlich, ohne Gedankenstriche und ohne Floskeln."""


# ---------------------------------------------------------------- Phase 3: Treffer bewerten

FIRMENTYPEN = list(prompts.TYPEN.keys()) + ["vc", "unklar"]
ZEITRAUM = ["passt", "passt_nicht", "unklar"]

BEWERTUNG_SYSTEM = """Du bist ein erfahrener Recruiter mit gutem Überblick über Startups, Venture Capital und Tech in
Europa. Du bewertest knapp und ehrlich, wie gut Stellen zu einer Person passen. Du erfindest nichts über Firmen.
Antworte ausschließlich im geforderten JSON-Format."""

BEWERTUNG_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "bewertungen": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "nr": {"type": "integer"},
                    "passung": {"type": "integer", "description": "0 bis 100"},
                    "begruendung": {"type": "string", "description": "ein kurzer Satz: was passt oder fehlt"},
                    "bereich": {"type": "string", "description": "1 bis 3 Wörter, z. B. Founders Office, Venture Capital, BizOps"},
                    "firmentyp": {"type": "string", "enum": FIRMENTYPEN},
                    "zeitraum": {"type": "string", "enum": ZEITRAUM},
                    "firma": {
                        "type": "object",
                        "description": "kurzes Firmenprofil, nur aus der Anzeige oder sicherem Wissen, sonst Felder leer",
                        "properties": {
                            "kurz": {"type": "string", "description": "1 bis 2 Sätze: was die Firma macht, für wen"},
                            "ort": {"type": "string"}, "phase": {"type": "string"},
                            "themen": {"type": "array", "items": {"type": "string"}},
                        },
                        "required": ["kurz", "ort", "phase", "themen"],
                    },
                },
                "required": ["nr", "passung", "begruendung", "bereich", "firmentyp", "zeitraum", "firma"],
            },
        },
    },
    "required": ["bewertungen"],
}


def _vorlieben_text(vorlieben: Dict[str, List[Dict[str, str]]]) -> str:
    def zeilen(liste: List[Dict[str, str]]) -> str:
        return "\n".join(f"- {x['titel']} | {x['firma']}" + (" [sehr interessant]" if x.get("top") else "")
                         + (f" ({x['grund']})" if x.get("grund") else "") for x in liste) or "(noch keine)"
    return f"Gefallen:\n{zeilen(vorlieben.get('gefallen', []))}\nNicht gefallen:\n{zeilen(vorlieben.get('nicht_gefallen', []))}"


def _stelle_text(nr: int, t: Dict[str, Any]) -> str:
    eck = [t.get("ort") or "", "remote" if t.get("remote") else "", t.get("art") or "", t.get("umfang") or "",
           f"Start {t['eintritt']}" if t.get("eintritt") else ""]
    kopf = " | ".join([t.get("titel", ""), t.get("firma", ""), *[e for e in eck if e]])
    return f"[{nr}] {kopf}\n{t.get('kurztext') or '(kein Text)'}"


def bewertung(profil_text: str, kategorie: Dict[str, Any], lebenslauf_kurz: str,
              vorlieben: Dict[str, List[Dict[str, str]]], stellen: List[Dict[str, Any]], heute: str,
              geschmack_text: str = "", wunsch: str = "") -> str:
    liste = "\n\n".join(_stelle_text(i, t) for i, t in enumerate(stellen, 1))
    zusatz = f"""
<wunsch_fuer_diese_suche>
{wunsch}
Dieser Wunsch hat Vorrang. Widerspricht eine Stelle ihm klar, passung unter 30.
</wunsch_fuer_diese_suche>
""" if wunsch else ""
    return f"""Bewerte, wie gut jede Stelle zur Person und ihrem Suchprofil passt. Heute ist {heute}.
{zusatz}
<suchprofil>
{profil_text}
</suchprofil>

<kategorie>
{kategorie['name']}: {kategorie.get('beschreibung') or ''}
</kategorie>

<lebenslauf_kurz>
{lebenslauf_kurz}
</lebenslauf_kurz>

<geschmack_zusammenfassung>
{geschmack_text or "(noch keine)"}
</geschmack_zusammenfassung>

<letzte_urteile>
{_vorlieben_text(vorlieben)}
</letzte_urteile>

<stellen>
{liste}
</stellen>

Regeln:
- passung 0 bis 100: ab 80 unbedingt ansehen, 50 bis 79 passt teilweise, unter 50 eher nicht.
  Harte Kriterien sind schon vorgefiltert. Gewichte die weichen Kriterien, den Geschmack und die letzten Urteile.
  Ähnelt eine Stelle etwas „sehr interessant“ Markiertem, deutlich aufwerten. Ähnelt eine Stelle
  etwas, das nicht gefallen hat, deutlich abwerten.
- Unklare Punkte (Dauer, Sprache, Seniorität) vorsichtig einpreisen, nicht raten.
- zeitraum: passt, passt_nicht oder unklar, bezogen auf Start und Dauer im Suchprofil.
- begruendung: ein kurzer, konkreter Satz. Keine Gedankenstriche, keine Floskeln.
- firmentyp nur, wenn aus Name oder Text erkennbar, sonst "unklar". vc = Investor oder Venture Builder.
- firma: kurzes Profil der Firma (was sie macht, Hauptsitz, Phase wie Seed oder Series A, 2 bis 4 Themen), aus dem
  Anzeigentext oder sicherem Wissen. Was du nicht sicher weißt, leer lassen. Keine Verwechslung bei ähnlichen Namen.
- Jede Stelle genau einmal, nr wie angegeben."""


# ---------------------------------------------------------------- Phase 4: Geschmack

GESCHMACK_SYSTEM = """Du fasst zusammen, welche Stellen einer Person gefallen und welche nicht, damit spätere
Bewertungen das berücksichtigen. Du verallgemeinerst vorsichtig und erfindest nichts.
Antworte ausschließlich im geforderten JSON-Format."""

GESCHMACK_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "text": {"type": "string", "description": "höchstens 100 Wörter: Muster in Likes und Dislikes"},
        "mag": {"type": "array", "items": {"type": "string"}, "description": "höchstens 6 kurze Stichworte"},
        "mag_nicht": {"type": "array", "items": {"type": "string"}, "description": "höchstens 6 kurze Stichworte"},
    },
    "required": ["text", "mag", "mag_nicht"],
}


def geschmack(urteile: List[Dict[str, Any]], weich: List[Dict[str, str]], bisher: str) -> str:
    def zeile(t: Dict[str, Any]) -> str:
        b = t.get("bewertung") or {}
        teile = [t.get("titel", ""), t.get("firma", ""), b.get("bereich", ""), b.get("firmentyp", "")]
        grund = f" (Grund: {t['urteil_grund']})" if t.get("urteil_grund") else ""
        zeichen = {"top": "++", "like": "+"}.get(t.get("urteil"), "-")
        return f"{zeichen} {' | '.join(x for x in teile if x)}{grund}"
    return f"""Fasse zusammen, welche Art von Stellen der Person gefällt (+), sehr gefällt (++) und welche nicht (-).
Was sehr gefällt, wiegt am meisten.

<weiche_kriterien_aus_dem_profil>
{_j(weich)}
</weiche_kriterien_aus_dem_profil>

<bisherige_zusammenfassung>
{bisher or "(noch keine)"}
</bisherige_zusammenfassung>

<urteile>
{chr(10).join(zeile(t) for t in urteile)}
</urteile>

Regeln:
- Muster erkennen (Bereich, Firmentyp, Phase, Aufgaben, Branche), keine Einzelfälle aufzählen.
- Gründe der Person haben Vorrang vor deinen Vermutungen.
- Kurz und sachlich, ohne Gedankenstriche und ohne Floskeln."""
