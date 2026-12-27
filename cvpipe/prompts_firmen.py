"""Prompts und Schemas rund um Firmen: Kurzprofile (aus Bewertung oder Modellwissen) und die Firmensuche für
Initiativbewerbungen per Websuche."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .prompts_suche import FIRMENTYPEN

PROFIL_FELDER: Dict[str, Any] = {
    "kurz": {"type": "string", "description": "1 bis 2 Sätze: was die Firma macht, für wen"},
    "ort": {"type": "string", "description": "Hauptsitz, Stadt"},
    "standorte": {"type": "array", "items": {"type": "string"}},
    "gegruendet": {"type": "string", "description": "Jahr und ggf. Ort der Gründung, leer wenn unbekannt"},
    "themen": {"type": "array", "items": {"type": "string"}, "description": "2 bis 4 Stichworte, z. B. Robotik, KI"},
    "phase": {"type": "string", "description": "z. B. Pre-Seed, Seed, Series A, Scale-up, etabliert; leer wenn unbekannt"},
    "finanzierung": {"type": "string", "description": "Investoren oder Summe, nur wenn bekannt"},
    "mitarbeiter": {"type": "string", "description": "ungefähre Größe, nur wenn bekannt"},
}

# Teil des Bewertungs-Schemas: kurzes Firmenprofil je Stelle
FIRMA_KURZ: Dict[str, Any] = {
    "type": "object",
    "description": "kurzes Firmenprofil, nur aus der Anzeige oder sicherem Wissen, sonst Felder leer lassen",
    "properties": {k: PROFIL_FELDER[k] for k in ("kurz", "ort", "phase", "themen")},
    "required": ["kurz", "ort", "phase", "themen"],
}

ERGAENZEN_SYSTEM = """Du kennst die europäische Startup- und Tech-Landschaft gut und beschreibst Firmen knapp und
sachlich. Was du nicht sicher weißt, lässt du leer. Antworte ausschließlich im geforderten JSON-Format."""

ERGAENZEN_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"firmen": {"type": "array", "items": {
        "type": "object", "properties": {"nr": {"type": "integer"}, **FIRMA_KURZ["properties"]},
        "required": ["nr", "kurz", "ort", "phase", "themen"]}}},
    "required": ["firmen"],
}


def ergaenzen(firmen: List[Dict[str, str]]) -> str:
    liste = "\n\n".join(f"[{i}] {f['name']}\n{f.get('text') or '(kein Anzeigentext)'}" for i, f in enumerate(firmen, 1))
    return f"""Beschreibe jede Firma in einem kurzen Profil. Nutze den Auszug aus ihrer Stellenanzeige und dein sicheres Wissen.

<firmen>
{liste}
</firmen>

Regeln:
- kurz: 1 bis 2 Sätze, was die Firma macht und für wen. Kein Werbesprech, keine Gedankenstriche.
- ort, phase, themen nur, wenn du dir sicher bist oder es im Text steht. Sonst leer.
- Verwechslungsgefahr bei ähnlichen Namen: lieber leer lassen als raten.
- Jede Firma genau einmal, nr wie angegeben."""


INITIATIV_SYSTEM = """Du recherchierst im Web Firmen, bei denen sich eine Person initiativ bewerben kann. Du nennst nur
Firmen, die es wirklich gibt, mit belegbaren Angaben. Du arbeitest sparsam: wenige gezielte Suchen, dann eine Antwort.
Antworte ausschließlich im geforderten JSON-Format."""

INITIATIV_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {"firmen": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "name": {"type": "string"},
            "website": {"type": "string"},
            **PROFIL_FELDER,
            "firmentyp": {"type": "string", "enum": FIRMENTYPEN},
            "passung": {"type": "integer", "description": "0 bis 100: wie gut die Firma für eine Initiativbewerbung passt"},
            "warum": {"type": "string", "description": "ein konkreter Satz, warum gerade diese Firma"},
        },
        "required": ["name", "website", "kurz", "ort", "standorte", "gegruendet", "themen", "phase", "finanzierung",
                     "mitarbeiter", "firmentyp", "passung", "warum"]}}},
    "required": ["firmen"],
}


def initiativ(profil_text: str, firmensuche: Dict[str, Any], geschmack_text: str, bekannte: List[str],
              anzahl: int, heute: str, wunsch: str = "", orte: Optional[List[str]] = None) -> str:
    b = firmensuche.get("beispiel")
    bp = firmensuche.get("beispiel_profil") or {}
    beispiel = (f"""
<aehnlich_zu>
Gesucht sind Firmen, die dieser ähnlich sind: {b['firma']}. {bp.get('kurz') or b.get('kurztext') or ''}
{('Themen: ' + ', '.join(bp.get('themen') or [])) if bp.get('themen') else ''} {('Phase: ' + bp['phase']) if bp.get('phase') else ''}
</aehnlich_zu>
""" if b else "")
    vorgaben = "\n".join(x for x in [f"Nur Firmen mit Sitz oder Standort in: {', '.join(orte)}." if orte else "",
                                      f"Wunsch: {wunsch}" if wunsch else ""] if x)
    vorgaben = f"""
<vorgaben_fuer_diese_suche>
{vorgaben}
Diese Vorgaben haben Vorrang vor Suchprofil und Beschreibung.
</vorgaben_fuer_diese_suche>
""" if vorgaben else ""
    return f"""Finde bis zu {anzahl} Firmen für Initiativbewerbungen. Heute ist {heute}.
{vorgaben}
<gesuchte_firmen>
{firmensuche['name']}: {firmensuche['beschreibung']}
</gesuchte_firmen>
{beispiel}

<suchprofil_der_person>
{profil_text}
</suchprofil_der_person>

<geschmack>
{geschmack_text or "(noch nicht bekannt)"}
</geschmack>

<schon_bekannt>
{', '.join(bekannte) or "(keine)"}
</schon_bekannt>

Vorgehen:
- Höchstens 3 Websuchen, die Suchtreffer (Titel, Ausschnitt, URL) reichen meist: Startup-Datenbanken und Rankings, Gründerszene, Portfolio-Seiten
  von VCs und Inkubatoren, Hochschul-Ausgründungen, Presse zu Finanzierungsrunden.
- Keine Firma aus schon_bekannt. Nur Firmen, die zur Beschreibung und zu Orten und Wünschen im Suchprofil passen.
- Profil je Firma knapp und belegbar: was sie macht, Hauptsitz und weitere Standorte, Gründungsjahr, Themen,
  Phase, Finanzierung (Investoren oder Summe), ungefähre Größe. Unbekanntes leer lassen, nichts raten.
- passung: wie gut sich eine Initiativbewerbung lohnt (Nähe zu Gründern, Lernkurve, passt zum Profil).
- warum: ein konkreter Satz, ohne Gedankenstriche und ohne Floskeln."""
