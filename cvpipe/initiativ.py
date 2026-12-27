"""Firmensuche für Initiativbewerbungen: Claude sucht per Websuche Firmen, die zu einer Suchrichtung und dem
Suchprofil passen (oder ähnlich zu einem Treffer sind), mit Steckbrief und Einschätzung. Jede Firma wird ein Treffer
vom Typ „firma“ (läuft durch Sichten, Gemerkt, Kontakte, Bewerbung) und kommt auf die Firmen-Merkliste, damit auch ihre
offenen Stellen bei den nächsten Suchläufen mitkommen. Eigene Beschreibungen gehen weiter über `firmensuchen` im YAML.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from . import db, firmen, firmenprofile, geschmack, llm, prompts_firmen, prompts_suche, quellen, suchprofil, treffer

Fortschritt = Callable[[str], None]
TITEL = "Initiativbewerbung"
MAX_BEKANNTE = 150


def _bekannte() -> List[str]:
    namen = [f["name"] for f in firmen.liste()] + [t["firma"] for t in treffer.liste() if t.get("firma")]
    return list(dict.fromkeys(namen))[:MAX_BEKANNTE]


def beschreibung_aus_profil(kat: Dict[str, Any], p: Dict[str, Any]) -> str:
    """Was für Firmen gesucht werden, abgeleitet aus Suchrichtung und Suchprofil (nichts neu eingeben)."""
    h = p["hart"]
    teile = [f"Firmen, bei denen sich eine Initiativbewerbung für „{kat['name']}“ lohnt"
             + (f" ({kat['beschreibung']})" if kat.get("beschreibung") else "") + ".",
             f"Typische Rollen dort: {', '.join(kat.get('suchbegriffe') or [])}." if kat.get("suchbegriffe") else "",
             f"Orte: {', '.join(h['orte'])}" + ("" if h["remote"] == "egal" else f", remote {h['remote']}") + "." if h.get("orte") else "",
             f"Wünsche: {'; '.join(w['text'] for w in p.get('weich', []))}." if p.get("weich") else "",
             f"Ausschluss: {', '.join(h['ausschluss'])}." if h.get("ausschluss") else ""]
    return " ".join(x for x in teile if x)


def _firmensuche(sid: str, orte: Optional[List[str]] = None) -> Dict[str, Any]:
    """Firmensuche zu einer Suchrichtung (Beschreibung aus dem Profil) oder einer eigenen Firmensuche aus dem YAML.
    orte: nur für diese Suche statt der Orte aus dem Profil."""
    p = suchprofil.profil()
    if not p:
        raise ValueError("Bitte zuerst ein Suchprofil anlegen.")
    if orte:
        p = {**p, "hart": {**p["hart"], "orte": orte}}
    kat = next((k for k in p["kategorien"] if k["id"] == sid), None)
    if kat:
        return {"id": kat["id"], "name": kat["name"], "beschreibung": beschreibung_aus_profil(kat, p)}
    fs = next((f for f in p["firmensuchen"] if f["id"] == sid), None)
    if not fs:
        raise ValueError(f"Die Suchrichtung „{sid}“ gibt es im Suchprofil nicht.")
    return fs


def _bewertung(f: Dict[str, Any], jetzt: str) -> Dict[str, Any]:
    try:
        passung = max(0, min(100, int(f.get("passung") or 0)))
    except (TypeError, ValueError):
        passung = 0
    typ = f.get("firmentyp") if f.get("firmentyp") in prompts_suche.FIRMENTYPEN else "unklar"
    themen = [str(x) for x in f.get("themen") or [] if str(x).strip()]
    return {"passung": passung, "begruendung": str(f.get("warum") or "").strip(), "bereich": ", ".join(themen[:2]),
            "firmentyp": typ, "zeitraum": "unklar", "zeit": jetzt}


def _merkliste(name: str, website: str, warum: str, sid: str, fp: Fortschritt) -> bool:
    """Firma auf die Merkliste (Bewerbungssystem erkennen oder raten). True, wenn ihre Stellen abgefragt werden können."""
    if not website:
        return False
    fp(f"Karriereseite von {name} wird gesucht …")
    try:
        return bool(firmen.hinzufuegen(name, website if website.startswith("http") else "https://" + website,
                                       quelle="initiativ", warum=warum, website=website, raten=True, kategorie=sid)["ats"])
    except ValueError:
        return False  # schon auf der Liste oder keine brauchbare Adresse


def suchen(sid: str, fp: Fortschritt = lambda _: None, beispiel_id: Optional[str] = None,
           wunsch: str = "", orte: Optional[List[str]] = None) -> Dict[str, Any]:
    """wunsch und orte gelten nur für diese Suche und haben Vorrang vor dem Suchprofil."""
    orte = [o.strip() for o in (orte or []) if o.strip()]
    fs = _firmensuche(sid, orte)
    beispiel = treffer.finden(beispiel_id) if beispiel_id else None
    if beispiel:
        fs = {**fs, "beispiel": beispiel, "beispiel_profil": firmenprofile.finden(beispiel["firma"]) or {}}
    cfg = treffer._cfg()
    prompt = prompts_firmen.initiativ(suchprofil.profil_text(), fs, geschmack.text(), _bekannte(),
                                      int(cfg.get("initiativ_anzahl", 10)), datetime.now().strftime("%Y-%m-%d"),
                                      wunsch=wunsch.strip(), orte=orte)
    fp("Claude sucht im Web nach passenden Firmen (etwa eine Minute) …")
    r = llm.aufrufen(prompt, prompts_firmen.INITIATIV_SCHEMA, prompts_firmen.INITIATIV_SYSTEM, db.modell("entdecken"),
                     schritt="suche_initiativ", effort=db.effort("entdecken"), web=True,
                     seiten_abrufen=bool(cfg.get("websuche_seiten_abrufen", False)),
                     max_turns=int(cfg.get("websuche_max_runden", 12)))
    jetzt = datetime.now().isoformat(timespec="seconds")
    eintraege: List[Dict[str, Any]] = []
    bewertungen: Dict[str, Dict[str, Any]] = {}
    aussortiert = 0
    for f in r.get("firmen") or []:
        name = str(f.get("name") or "").strip()
        if not name:
            continue
        if orte and not treffer.ort_passt_zu([str(f.get("ort") or "")] + [str(x) for x in f.get("standorte") or []], orte):
            aussortiert += 1  # Claude hat sich nicht an die Orte gehalten: verlässlich ohne KI aussortieren
            continue
        firmenprofile.setzen(name, f, "websuche")
        t = {**quellen.neu_treffer(quelle="initiativ", extern_id=firmenprofile.schluessel(name), titel=TITEL, firma=name,
                                   url=str(f.get("website") or "").strip(), ort=str(f.get("ort") or "").strip(),
                                   kurztext=str(f.get("kurz") or "")), "typ": "firma"}
        eintraege.append(t)
        bewertungen[t["id"]] = _bewertung(f, jetzt)
    neu = treffer.aufnehmen(eintraege, sid, bewertungen)
    mit_system = sum(_merkliste(t["firma"], t["url"], bewertungen[t["id"]]["begruendung"], sid, fp) for t in eintraege)
    fp(f"Fertig: {neu} neue Firmen, {mit_system} mit abrufbarer Karriereseite.")
    return {"gefunden": len(eintraege), "neu_firmen": neu, "namen": [t["firma"] for t in eintraege], "mit_system": mit_system,
            "aussortiert_ort": aussortiert}


def _ohne_zeitbezug(text: str) -> str:
    """Sätze mit Terminen (Start, Dauer, Master-Beginn) raus: Der Zeitraum steht eigens da und kann je Bewerbung anders sein."""
    return " ".join(s for s in suchprofil.SATZENDE.split(text or "") if not suchprofil.ZEITBEZUG.search(s)).strip()


# Deutsch nur bei Sitz in Deutschland oder Österreich (oder .de/.at-Website), sonst Englisch. Der Bewerbungstext
# oben ist immer deutsch und taugt deshalb nicht zur Sprachwahl.
DACH = re.compile(r"deutschland|germany|österreich|austria|berlin|münchen|munich|hamburg|köln|cologne|frankfurt|"
                  r"stuttgart|aachen|düsseldorf|leipzig|dresden|karlsruhe|hannover|nürnberg|bremen|mannheim|wien|"
                  r"vienna|graz|linz", re.I)


def sprache(t: Dict[str, Any]) -> str:
    p = firmenprofile.finden(t.get("firma", "")) or {}
    website = str(t.get("url") or p.get("website") or "")
    if re.search(r"^(https?://)?[^/]+\.(de|at)(/|$)", website, re.I):
        return "de"
    return "de" if DACH.search(f"{p.get('ort') or ''} {t.get('ort') or ''}") else "en"


def bewerbungstext(t: Dict[str, Any], verfuegbarkeit: str = "") -> str:
    """Ersatz für die Stellenanzeige bei einer Initiativbewerbung: Firmenprofil plus das, was gesucht wird.
    verfuegbarkeit (z. B. „ab Februar 2027 für 6 Monate“) ersetzt den Zeitraum aus dem Suchprofil."""
    p = firmenprofile.finden(t["firma"]) or {}
    profil = suchprofil.profil() or {"hart": {}, "kategorien": [], "zusammenfassung": ""}
    rollen = ", ".join(k["name"] for k in profil["kategorien"] if k.get("aktiv", True)) or "passende Einstiegsrolle"
    # Studienbeginn aus der Zusammenfassung nicht als Starttermin für das Praktikum übernehmen.
    zeitprofil = {**profil, "zusammenfassung": " ".join(
        s for s in suchprofil.SATZENDE.split(profil.get("zusammenfassung", "")) if "master" not in s.lower())}
    zeilen = [
        f"Initiativbewerbung bei {t['firma']} (keine ausgeschriebene Stelle).",
        f"Über die Firma: {p.get('kurz') or t.get('kurztext') or ''}",
        f"Sitz und Standorte: {', '.join([x for x in [p.get('ort')] + (p.get('standorte') or []) if x]) or t.get('ort') or 'unbekannt'}",
        f"Gegründet: {p.get('gegruendet') or 'unbekannt'}. Phase: {p.get('phase') or 'unbekannt'}. Finanzierung: {p.get('finanzierung') or 'unbekannt'}.",
        f"Themen: {', '.join(p.get('themen') or []) or 'unbekannt'}. Größe: {p.get('mitarbeiter') or 'unbekannt'}.",
        f"Website: {t.get('url') or p.get('website') or ''}",
        f"Gesuchte Rolle: {rollen}. {_ohne_zeitbezug(profil.get('zusammenfassung', ''))}",
        f"Zeitraum: verfügbar {verfuegbarkeit.strip()}, Vollzeit, Praktikum." if verfuegbarkeit.strip() else
        f"Zeitraum nach Arbeitsort auswählen: {suchprofil.verfuegbarkeit_text(zeitprofil) or 'offen'}.",
        f"Warum diese Firma: {(t.get('bewertung') or {}).get('begruendung', '')}",
    ]
    return "\n".join(zeilen)
