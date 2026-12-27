"""Stellensuche Phase 3: Treffer mit Claude bewerten und aus einem Treffer eine Bewerbung starten.

Bewertet wird in Paketen (Standard 25 Treffer je Aufruf, Sonnet mit wenig Denkaufwand). Jedes Paket wird sofort
gespeichert; bricht ein Aufruf ab, bleibt der Fortschritt erhalten und der nächste Klick macht weiter.
Claude sieht pro Treffer nur Eckdaten und den Kurztext, dazu das Suchprofil und die letzten Likes und Dislikes.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import (db, firmenprofile, geschmack, initiativ, interview, kontakte, llm, pipeline, prompts, prompts_suche, quellen,
               suchprofil, treffer)

Fortschritt = Callable[[str], None]


def offene(kategorie_id: str, limit: int) -> List[Dict[str, Any]]:
    """Unbewertete, nicht ausgeblendete Treffer der Kategorie, neueste zuerst."""
    return [t for t in treffer.liste(kategorie_id) if not t.get("bewertung") and t.get("status") != "ausgeblendet"][:limit]


def _kategorie(kategorie_id: str) -> Dict[str, Any]:
    profil = suchprofil.profil()
    if not profil:
        raise ValueError("Bitte zuerst ein Suchprofil anlegen (Interview oder YAML).")
    kat = next((k for k in profil["kategorien"] if k["id"] == kategorie_id), None)
    if not kat:
        raise ValueError(f"Die Kategorie „{kategorie_id}“ gibt es im Suchprofil nicht.")
    return kat


def _auswerten(antwort: Dict[str, Any], paket: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Antwort von Claude den Treffern zuordnen; unbekannte Nummern und kaputte Einträge fallen weg."""
    jetzt = datetime.now().isoformat(timespec="seconds")
    out: Dict[str, Dict[str, Any]] = {}
    for b in antwort.get("bewertungen") or []:
        try:
            nr, passung = int(b["nr"]), int(b["passung"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 1 <= nr <= len(paket):
            continue
        typ = b.get("firmentyp") if b.get("firmentyp") in prompts_suche.FIRMENTYPEN else "unklar"
        zeitraum = b.get("zeitraum") if b.get("zeitraum") in prompts_suche.ZEITRAUM else "unklar"
        out[paket[nr - 1]["id"]] = {"passung": max(0, min(100, passung)), "begruendung": str(b.get("begruendung") or "").strip(),
                                    "bereich": str(b.get("bereich") or "").strip(), "firmentyp": typ, "zeitraum": zeitraum,
                                    "zeit": jetzt}
    return out


def _firmen_merken(antwort: Dict[str, Any], paket: List[Dict[str, Any]]) -> None:
    """Die kurzen Firmenprofile aus der Bewertung speichern (für Sichtungskarten und Kontakte)."""
    for b in antwort.get("bewertungen") or []:
        try:
            nr = int(b.get("nr"))
        except (TypeError, ValueError):
            continue
        if 1 <= nr <= len(paket) and isinstance(b.get("firma"), dict):
            firmenprofile.setzen(paket[nr - 1]["firma"], b["firma"], "bewertung")


def bewerten(kategorie_id: str, fp: Fortschritt = lambda _: None, wunsch: str = "") -> Dict[str, int]:
    """wunsch: Zusatz nur für diese Suche (z. B. „nur Seed-Startups“), hat Vorrang in der Bewertung."""
    kat = _kategorie(kategorie_id)
    cfg = treffer._cfg()
    groesse = max(1, int(cfg.get("paket_groesse", 25)))
    limit = max(1, int(cfg.get("max_treffer_pro_lauf", 100)))
    alle_offenen = len(offene(kategorie_id, 10 ** 6))
    liste = offene(kategorie_id, limit)
    if not liste:
        return {"bewertet": 0, "offen": 0}
    if geschmack.faellig():
        try:
            geschmack.aktualisieren(fp)
        except llm.LLMFehler:
            pass  # ohne neue Zusammenfassung weiter, die letzten Urteile gehen trotzdem mit
    profil_text, lebenslauf, vorlieben_text = suchprofil.profil_text(), interview._kurzuebersicht(), geschmack.text()
    heute = datetime.now().strftime("%Y-%m-%d")
    bewertet = 0
    for start in range(0, len(liste), groesse):
        paket = liste[start:start + groesse]
        fp(f"Claude bewertet Treffer {start + 1} bis {start + len(paket)} von {len(liste)} …")
        prompt = prompts_suche.bewertung(profil_text, kat, lebenslauf,
                                         treffer.vorlieben(anzahl=5, ausser=tuple(t["id"] for t in paket)), paket, heute,
                                         geschmack_text=vorlieben_text, wunsch=wunsch.strip())
        try:
            r = llm.aufrufen(prompt, prompts_suche.BEWERTUNG_SCHEMA, prompts_suche.BEWERTUNG_SYSTEM, db.modell("suche"),
                             schritt="suche_bewertung", effort=db.effort("suche"))
        except llm.LLMFehler as e:
            raise llm.LLMFehler(f"{e} ({bewertet} Treffer sind schon bewertet, der Rest folgt beim nächsten Klick.)")
        ergebnis = _auswerten(r, paket)
        treffer.bewertungen_setzen(ergebnis)
        _firmen_merken(r, paket)
        bewertet += len(ergebnis)
    fp(f"Fertig: {bewertet} Treffer bewertet.")
    return {"bewertet": bewertet, "offen": max(0, alle_offenen - bewertet)}


def bewerbung_erstellen(tid: str, fp: Fortschritt = lambda _: None, kontakt: Optional[Tuple[str, str]] = None) -> str:
    """Lädt den vollen Anzeigentext und startet die normale Bewerbungs-Pipeline. Gibt die Bewerbungs-ID zurück.
    kontakt: (Firma-ID, Kontakt-ID) aus den Kontakten, wird als Lead „Kontakt und Portal“ mitgegeben."""
    t = treffer.finden(tid)
    if t.get("typ") == "firma":  # Initiativbewerbung: Firmenprofil statt Anzeige
        lead = {"art": "initiativ", "details": kontakte.lead_text(*kontakt) if kontakt else ""}
        text = initiativ.bewerbungstext(t)
    else:
        lead = {"art": "kontakt_portal", "details": kontakte.lead_text(*kontakt)} if kontakt else None
        fp("Anzeigentext wird geladen …")
        try:
            text = quellen.volltext(t)
        except quellen.QuellenFehler as e:
            raise ValueError(str(e))
    typ = (t.get("bewertung") or {}).get("firmentyp")
    stil = {"typ": typ if typ in prompts.TYPEN else "auto", "anrede": "auto"}
    bid = pipeline.neue_bewerbung(t["url"], text, "auto", fp, stil=stil, lead=lead)
    treffer.bewerbung_setzen(tid, bid)
    return bid


def finden(kategorie_id: str, fp: Fortschritt = lambda _: None, mit_bewertung: bool = True,
           mit_firmen: bool = False, wunsch: str = "", orte: Optional[List[str]] = None) -> Dict[str, Any]:
    """Schritt „Finden“ in einem Lauf: auf Wunsch zuerst passende Firmen für Initiativbewerbungen (Websuche, füllt auch
    die Merkliste), dann der Suchlauf ohne KI (inklusive der neuen Karriereseiten), dann die Bewertung neuer Treffer.
    Scheitert ein KI-Teil, bleibt der Rest erhalten. wunsch und orte gelten nur für diesen Lauf (Anpassungen)."""
    out: Dict[str, Any] = {"firmen": None}
    if mit_firmen:
        try:
            out["firmen"] = initiativ.suchen(kategorie_id, fp, wunsch=wunsch, orte=orte)
        except llm.LLMFehler as e:
            out["firmen_fehler"] = str(e)
    out["lauf"] = treffer.suchlauf(kategorie_id, fp, orte=orte)
    out["bewertung"] = None
    if mit_bewertung:
        try:
            out["bewertung"] = bewerten(kategorie_id, fp, wunsch=wunsch)
        except llm.LLMFehler as e:
            out["bewertung_fehler"] = str(e)
    return out
