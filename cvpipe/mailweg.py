"""Mail statt LinkedIn, solange das LinkedIn-Wochenlimit pausiert ist (linkedin_limit).

Je Firma eine kurze Kaltmail an eine Person, mit dem Lebenslauf der fertigen Bewerbung als PDF im Anhang:
1. Adresse der Person über Hunter (Email Finder, 1 Credit nur bei Treffer). Kennt Hunter sie nicht, kommt die nächste
   Person der Firma dran.
2. Hat keine Person eine Adresse, sucht Hunter in der Firmendomain eine ähnliche Person (Domain Search, 1 Credit) und
   legt sie als Kontakt an.
3. Recherche zur Person (wie bei LinkedIn), dann die Kaltmail als .eml in suche/kaltmails/. Abgeschickt wird von Hand.
Ist Hunter leer, gesperrt oder ohne Schlüssel, nimmt der Weg die aus dem Firmenmuster gebaute Adresse (vermutet).
Initiativbewerbungen gehen ohnehin als Mail an eine Person raus und bekommen deshalb keine zusätzliche Kaltmail."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import emaildienst, kaltmail, kontakte, pipeline, suchprofil

Fortschritt = Callable[[str], None]

SICHER = ("oeffentlich", "dienst", "dienst_geprueft", "manuell")
PAUSE_BEI_FEHLER = timedelta(days=1)
WICHTIGE_BEREICHE = {"engineering": 3, "it": 2, "management": 2, "executive": 2, "research": 2, "operations": 1}
STUFE = {"executive": 2, "senior": 2, "junior": 0}


# ------------------------------------------------------------------ Hunter bereit?

def _status_pfad() -> Path:
    return suchprofil.SUCHE / "hunter.json"


def bereit(jetzt: Optional[datetime] = None) -> bool:
    """Schlüssel da und nicht gerade leer oder gesperrt."""
    if not emaildienst.schluessel():
        return False
    try:
        bis = json.loads(_status_pfad().read_text(encoding="utf-8")).get("pause_bis") or ""
        return not bis or datetime.fromisoformat(bis) <= (jetzt or datetime.now())
    except (FileNotFoundError, ValueError):
        return True


def _hunter_pausieren(grund: str) -> None:
    p = _status_pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    bis = (datetime.now() + PAUSE_BEI_FEHLER).isoformat(timespec="minutes")
    p.write_text(json.dumps({"pause_bis": bis, "grund": grund}, ensure_ascii=False), encoding="utf-8")


def _dienstfehler(e: ValueError) -> bool:
    """Kontingent leer oder Schlüssel ungültig: Hunter einen Tag lang auslassen, statt jede Firma scheitern zu lassen."""
    t = str(e)
    if "Kontingent" in t or "Schlüssel" in t:
        _hunter_pausieren(t)
        return True
    return False


def nur() -> Optional[List[str]]:
    """Testbetrieb: steht in suche/mailweg.json eine Liste „nur“, läuft der Mail-Weg nur für diese Firmen-IDs.
    Ohne Datei oder ohne Liste für alle Firmen."""
    try:
        liste = json.loads((suchprofil.SUCHE / "mailweg.json").read_text(encoding="utf-8")).get("nur")
    except (FileNotFoundError, ValueError, AttributeError):
        return None
    return [str(x) for x in liste] if isinstance(liste, list) else None


# ------------------------------------------------------------------ Wer bekommt die Mail?

def adresse_sicher(k: Dict[str, Any]) -> bool:
    return bool(k.get("email")) and k.get("email_quelle") in SICHER


def nutzbar(k: Dict[str, Any], hunter: bool) -> bool:
    """Kommt die Person für eine Mail noch in Frage? Hat Hunter sie nicht gefunden, bleibt nur eine sichere Adresse."""
    if adresse_sicher(k):
        return True
    if k.get("hunter_gesucht"):
        return False
    return hunter or bool(k.get("email"))


def _passung(p: Dict[str, Any], rollen: List[str]) -> float:
    position = str(p.get("position") or "").lower()
    worte = {w for r in rollen for w in re.findall(r"[a-zäöüß]{4,}", r.lower())}
    treffer = sum(1 for w in worte if w in position)
    return (treffer * 3 + WICHTIGE_BEREICHE.get(str(p.get("department") or ""), 0)
            + STUFE.get(str(p.get("seniority") or ""), 1) + int(p.get("confidence") or 0) / 100)


def ersatz_waehlen(personen: List[Dict[str, Any]], vorhanden: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Persönliche Adresse mit Namen, möglichst ähnliche Rolle wie die recherchierten Kontakte, nicht schon bekannt."""
    bekannt = {str(k.get("email") or "").lower() for k in vorhanden} | {str(k.get("name") or "").lower() for k in vorhanden}
    rollen = [str(k.get("rolle") or "") for k in vorhanden]
    kandidaten = [p for p in personen if p.get("type", "personal") == "personal" and p.get("first_name") and p.get("last_name")
                  and str(p.get("value") or "").lower() not in bekannt
                  and f"{p['first_name']} {p['last_name']}".lower() not in bekannt]
    return max(kandidaten, key=lambda p: _passung(p, rollen), default=None)


# ------------------------------------------------------------------ Schritte

def email_finden(fid: str, kid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    firma, k = kontakte.laden().get(fid) or {}, kontakte._kontakt(fid, kid)
    fp(f"Hunter sucht die Adresse von {k['name']} …")
    try:
        r = emaildienst.finden(firma.get("domain", ""), k["name"])
    except ValueError as e:
        if _dienstfehler(e):
            raise
        r = {"email": "", "score": None}  # nicht gefunden oder Name unvollständig: nächste Person
    jetzt = kontakte._jetzt()
    if r["email"]:
        return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "email": r["email"], "email_quelle": "dienst",
                                                               "email_score": r.get("score"), "hunter_gesucht": jetzt})
    fp(f"Hunter kennt keine Adresse von {k['name']}.")
    return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "hunter_gesucht": jetzt})


def ersatz_finden(fid: str, fp: Fortschritt = lambda _: None) -> Optional[Dict[str, Any]]:
    """Ähnliche Person aus derselben Firma über die Hunter-Domainsuche, als neuer Kontakt."""
    firma = kontakte.laden().get(fid) or {}
    fp(f"Hunter sucht eine Ansprechperson bei {firma.get('name', fid)} …")
    try:
        personen = emaildienst.personen(firma.get("domain", ""))
    except ValueError as e:
        if _dienstfehler(e):
            raise
        personen = []
    wahl = ersatz_waehlen(personen, firma.get("kontakte") or [])
    neu = None
    if wahl:
        name = f"{wahl['first_name']} {wahl['last_name']}"
        roh = {"name": name, "rolle": wahl.get("position") or "", "email": wahl["value"],
               "warum": "Von Hunter gefunden, ähnliche Rolle wie die recherchierten Kontakte."}
        neu = kontakte._neuer_kontakt(roh, firma.get("name", ""), firma.get("domain", ""), "")
        if neu:
            neu = {**neu, "email_quelle": "dienst", "email_score": wahl.get("confidence"), "prioritaet": 2,
                   "hunter_gesucht": kontakte._jetzt()}
    with kontakte.SPERRE:
        d = kontakte.laden()
        f = d.get(fid) or {}
        alle = f.get("kontakte") or []
        if neu and any(k["id"] == neu["id"] for k in alle):
            neu = None
        kontakte._schreiben({**d, fid: {**f, "kontakte": [*alle, *([neu] if neu else [])],
                                         "hunter_ersatz": kontakte._jetzt()}})
    fp(f"Neuer Kontakt: {neu['name']}." if neu else "Hunter hat niemand Passenden gefunden.")
    return neu


def lebenslauf_pdf(bid: str) -> Optional[Path]:
    if not bid:
        return None
    try:
        p = pipeline.ordner(bid) / f"{pipeline._dateiname(pipeline.meta(bid))}.pdf"
    except (FileNotFoundError, KeyError, ValueError):
        return None
    return p if p.exists() else None


def kaltmail_schreiben(e: Dict[str, Any], kid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    """Kurze Kaltmail zur Stelle, Lebenslauf als PDF dabei, Entwurf als .eml."""
    fid, bid = e["id"], e.get("bewerbung_id", "")
    mit_cv = lebenslauf_pdf(bid) is not None
    # Immer zur Stelle: Initiativbewerbungen nehmen den Mail-Weg nicht, und die Stelle steht notfalls in der Bewerbung.
    kaltmail.entwerfen(fid, kid, "stelle", fp, erzwingen=True, lebenslauf=mit_cv)
    return kaltmail.mail_entwurf(fid, kid, "erst", lebenslauf=bid if mit_cv else "")
