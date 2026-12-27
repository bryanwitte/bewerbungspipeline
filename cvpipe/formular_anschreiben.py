"""Anschreiben für Bewerbungsformulare.

Bietet ein Formular ein Feld fürs Anschreiben (Upload oder großes Textfeld), auch ein freiwilliges, und hat die
Bewerbung noch keins, wird es vor dem Ausfüllen geschrieben. Das Upload-Feld bekommt danach immer die Anschreiben-PDF,
auch wenn die gemerkten Antworten eines früheren Ausfüllens es leer gelassen hatten. Steht die Einstellung
„Anschreiben in der Warteschlange“ auf „nie“, wird keins geschrieben."""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Callable, Dict, List

from . import anschreiben, db

Fortschritt = Callable[[str], None]
MUSTER = re.compile(r"cover[\s_-]*letter|anschreiben|motivations?(schreiben|letter)|motivation\s+letter|"
                    r"lettre\s+de\s+motivation|covering\s+letter", re.IGNORECASE)
ARTEN = {"datei", "langtext"}


# Offene Felder, in denen man sich vorstellt. Steht so eins allein, ist es die einzige Gelegenheit dafür.
OFFEN = re.compile(r"additional (info|comment|note)|anything else|more about you|about yourself|little (bit )?about you|"
                   r"message|nachricht|weitere (info|angaben|anmerk)|zusätzliche (info|angaben)|noch (über dich |über sie )?wissen|"
                   r"sonst noch|über dich|über sie", re.I)
WARUM = re.compile(r"\bwhy\b|warum|motivat|motivier|good fit|great fit", re.I)
KURZ = re.compile(r"\b(sentences?|sätzen?|words|wörter|characters|zeichen|short|brief(ly)?|kurz)\b", re.I)
AUFFORDERUNG = re.compile(r"\b(add|attach|include|paste|write|provide|share|submit|upload|einfügen|füge|ergänze|schreib\w*|kopier\w*)\b", re.I)
ABLEHNUNG = re.compile(r"\b(instead|no|not|without|never|statt|anstatt|anstelle|kein\w*|nicht|ohne)\b|n['’]t\b", re.I)
MIN_PLATZ = 800  # Zeichen: darunter lohnt kein langer Text


def _text(f: Dict[str, Any]) -> str:
    """Beschriftung samt Hilfetext am Feld."""
    return f"{f.get('label') or ''} {f.get('hinweis') or ''}"


def ausfuehrlich_markieren(felder: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Markiert ein offenes Freitextfeld mit „ausfuehrlich“, wenn es die einzige Gelegenheit ist, sich vorzustellen
    (kein Anschreiben, kein zweites offenes Feld, keine Längenvorgabe). Neue Liste."""
    texte = [f for f in felder if f.get("art") == "langtext"]
    offen = [f for f in texte if OFFEN.search(_text(f)) or WARUM.search(_text(f))]
    if len(texte) > 1 and not any(OFFEN.search(_text(f)) for f in offen):
        return felder  # eine „Warum“-Frage unter mehreren Fragen
    if gefragt(felder) or len(offen) != 1 or kurz(offen[0]) or 0 < int(offen[0].get("max") or 0) < MIN_PLATZ:
        return felder
    return [{**f, "ausfuehrlich": True} if f["id"] == offen[0]["id"] else f for f in felder]


def kurz(f: Dict[str, Any]) -> bool:
    """Gibt das Feld eine Länge vor („1–2 sentences“, „max. 100 words“)?"""
    return bool(KURZ.search(_text(f)))


def _hinweis_will_brief(hinweis: str) -> bool:
    """Fordert der Hilfetext zum Anschreiben auf? „Instead of a cover letter“ und „no cover letter needed“ nicht."""
    return any(MUSTER.search(satz) and AUFFORDERUNG.search(satz) and not ABLEHNUNG.search(satz)
               for satz in re.split(r"(?<=[.!?])\s+", hinweis))


def _passt(f: Dict[str, Any]) -> bool:
    im_label = bool(MUSTER.search(str(f.get("label") or "")))
    if f.get("art") != "langtext":
        return f.get("art") in ARTEN and im_label
    return not kurz(f) and (im_label or _hinweis_will_brief(str(f.get("hinweis") or "")))


def gefragt(felder: List[Dict[str, Any]]) -> bool:
    """Hat das Formular ein Feld fürs Anschreiben?"""
    return any(_passt(f) for f in felder)


def sicherstellen(bid: str, felder: List[Dict[str, Any]], vorhanden: Dict[str, Path],
                  fp: Fortschritt = lambda _: None) -> bool:
    """Schreibt das Anschreiben, wenn das Formular eins anbietet und es noch fehlt. Gibt zurück, ob eins entstand."""
    if "anschreiben" in vorhanden or not gefragt(felder) or db.einstellung("warteschlange.anschreiben") == "nie":
        return False
    fp("Das Formular bietet ein Anschreiben an, es wird geschrieben …")
    anschreiben.erstellen(bid, fp=fp)
    return True


def brief(o: Path, m: Dict[str, Any]) -> str:
    """Das Anschreiben als ganzer Brief (Anrede, Absätze, Gruß, Name) für ein Cover-Letter-Textfeld."""
    p = o / f"anschreiben_v{m.get('anschreiben_version')}.json"
    if not m.get("anschreiben_version") or not p.exists():
        return ""
    a = json.loads(p.read_text(encoding="utf-8"))
    absaetze = [str(x.get("text", "") if isinstance(x, dict) else x).strip() for x in a.get("absaetze") or []]
    gruss = "\n".join(s for s in (str(a.get("gruss") or "").strip(), str(db.person().get("name") or "").strip()) if s)
    return "\n\n".join(s for s in (str(a.get("anrede") or "").strip(), *absaetze, gruss) if s)


def zuordnen(werte: List[Dict[str, Any]], felder: List[Dict[str, Any]], vorhanden: Dict[str, Path],
             text: str = "") -> List[Dict[str, Any]]:
    """Cover-Letter-Felder belegen (neue Liste, Eingabe bleibt unverändert): Upload-Felder mit der Anschreiben-PDF,
    Textfelder mit dem ganzen Brief (gelb zum Prüfen). Allgemeine Freitextfragen bleiben, wie sie sind."""
    pdf = "anschreiben" in vorhanden

    def belegen(f: Dict[str, Any]) -> Dict[str, Any]:
        if f["art"] == "datei":
            return {**f, "wert": "", "datei": "anschreiben", "sicher": True}
        grenze = int(f.get("max") or 0)
        return {**f, "wert": text[:grenze] if grenze else text, "datei": "", "sicher": False}

    ziel = {f["id"] for f in felder if _passt(f) and (pdf if f["art"] == "datei" else bool(text))}
    neu = [belegen(w) if w.get("id") in ziel and not (w["art"] == "datei" and w.get("datei")) else w for w in werte]
    schon = {w.get("id") for w in neu}
    return [*neu, *(belegen(f) for f in felder if f["id"] in ziel and f["id"] not in schon)]


LEBENSLAUF = re.compile(r"lebenslauf|resume|résumé|\bcv\b|curriculum", re.I)
AUTOFILL = re.compile(r"auto-?fill|automatisch (auslesen|ausfüllen)", re.I)


def lebenslauf_sichern(werte: List[Dict[str, Any]], felder: List[Dict[str, Any]],
                       vorhanden: Dict[str, Path]) -> List[Dict[str, Any]]:
    """Ein Upload-Feld, das ausdrücklich nach dem Lebenslauf fragt und leer geblieben ist, bekommt die Lebenslauf-PDF
    (neue Liste). Claude übergeht solche Felder manchmal, wenn ihr Text lang ist (z. B. bei Rippling).
    Ein Autofill-Upload daneben bleibt leer, er würde die übrigen Felder überschreiben."""
    if "lebenslauf" not in vorhanden:
        return werte
    ziel = {f["id"] for f in felder if f.get("art") == "datei" and LEBENSLAUF.search(str(f.get("label") or ""))
            and not _passt(f)}
    autofill = {f["id"] for f in felder if f["id"] in ziel and AUTOFILL.search(str(f.get("label") or ""))}
    if ziel - autofill:
        ziel, werte = ziel - autofill, [w for w in werte if w.get("id") not in autofill]
    belegt = {w.get("id") for w in werte if w.get("datei")}
    neu = [{**w, "wert": "", "datei": "lebenslauf", "sicher": True} if w.get("id") in ziel - belegt else w for w in werte]
    schon = {w.get("id") for w in neu}
    return [*neu, *({**f, "wert": "", "datei": "lebenslauf", "sicher": True} for f in felder
                    if f["id"] in ziel and f["id"] not in schon)]
