"""Sprachwahl und Plausibilitätsprüfung für persönliche Mails und LinkedIn."""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

from . import db, llm

FELDER = {
    "kommunikationssprache": {"type": "string", "enum": ["de", "en", "andere", "unbekannt"]},
    "sprachquelle": {"type": "string", "description": "URL des eigenen Beitrags der Person, sonst leer"},
}
RECHERCHE = """Nutze für kommunikationssprache nur die Originalsprache eigener öffentlicher Beiträge oder
Vorträge der Person. Prüfe, wer den Beitrag verfasst hat. Ein Like oder Repost belegt weder eigene Worte noch
den Werdegang der Person. Ein Profil-Link muss zur Person selbst gehören, sonst leer lassen. Gib die URL als sprachquelle an. Keine zusätzliche Suche dafür. Ohne Beleg „unbekannt“,
bei mehrsprachigen internationalen Beiträgen Englisch. Nie aus Namen, Herkunft oder übersetzten Profilen ableiten."""


def beleg(roh: Dict[str, Any]) -> Dict[str, str]:
    sprache = roh.get("kommunikationssprache")
    url = str(roh.get("sprachquelle") or "").strip()
    if sprache in ("de", "en", "andere") and re.fullmatch(r"https?://[^/\s]+(?:/\S*)?", url):
        return {"kommunikationssprache": sprache, "sprachquelle": url}
    return {}


# Kurze Betreffzeilen, Namen und einzelne Fachbegriffe sind keine verlässlichen Sprachsignale.
_WOERTER = {
    "de": set("ich mich mein meine meinen habe bin dir du dein deine ihr euch wir sie ihre bei und für ein eine ab wie "
              "wer kann könnte kannst würde gerne wäre suche viele grüße hallo praktikum".split()),
    "en": set("i my me you your we our the is are was this about for and with from would could who can "
              "have where how at to internship thanks best regards".split()),
}


def textsprache(text: str) -> Optional[str]:
    woerter = set(re.findall(r"[^\W\d_]+", text.lower()))
    de, en = (len(woerter & _WOERTER[s]) for s in ("de", "en"))
    if abs(de - en) < 3:
        return None
    return "de" if de > en else "en"


def waehlen(kontakt: Dict[str, Any], stellen: List[Dict[str, Any]]) -> str:
    """Eigene Sprache vor der Ausschreibung. Im Zweifel international anschreiben."""
    person = kontakt.get("person") or {}
    for quelle in (person, kontakt):
        sprache = beleg(quelle).get("kommunikationssprache")
        if sprache:
            return "de" if sprache == "de" else "en"
    # Ältere Recherchen speichern nur Originalzitate, oft auch englische Fachbegriffe.
    worte = " ".join(person.get("eigene_worte") or [])
    if textsprache(worte) == "en":
        return "en"
    stelle = next((s for s in stellen if s.get("typ") != "firma"), {})
    if stelle.get("region") == "usa" or stelle.get("sprache") == "en":
        return "en"
    return "de" if stelle.get("sprache") == "de" else "en"


def vorgabe(sprache: str) -> str:
    ziel = "Englisch" if sprache == "en" else "Deutsch"
    return (f"Verbindliche Zielsprache: {ziel} ({sprache}). Alle Nachrichtentexte einschließlich Betreff, "
            "Anrede und Gruß in dieser Sprache schreiben. Die Sprache der Anweisungen und der Recherche ignorieren.")


def passt(daten: Dict[str, Any], sprache: str) -> bool:
    if daten.get("sprache", sprache) != sprache:
        return False
    return all(textsprache(str(daten.get(feld) or "")) in (None, sprache)
               for feld in ("text", "betreff", "notiz", "nachfassen", "email_betreff", "email_text"))


def schreiben(prompt: str, schema: Dict[str, Any], system: str, schritt: str, sprache: str) -> Dict[str, Any]:
    """Sprache im Schema binden und bei erkennbarem Sprachwechsel einmal neu formulieren."""
    felder = schema["properties"]
    if "sprache" in felder:
        schema = {**schema, "properties": {**felder, "sprache": {"type": "string", "enum": [sprache]}}}
    prompt = vorgabe(sprache) + "\n\n" + prompt
    for _ in range(2):
        entwurf = llm.aufrufen(prompt, schema, system, db.modell("kontakte"), schritt=schritt)
        if passt(entwurf, sprache):
            return entwurf
        prompt += "\nDer letzte Entwurf hatte die falsche Sprache. " + vorgabe(sprache)
    raise ValueError("Der Entwurf hatte zweimal die falsche Sprache. Bitte erneut vorbereiten.")
