"""E-Mail-Adressen für Kontakte: Muster ableiten (kostenlos) und Hunter.io (Gratiskontingent, nur auf Klick).

Der Hunter-Schlüssel steht in der Umgebungsvariable HUNTER_API_KEY oder in suche/schluessel.yaml (nicht in Git,
nur für dich lesbar). Er geht nur im Header an Hunter, nie in URLs, Cache-Dateien oder an die Oberfläche.
Bei Hunter landen Firmendomain und Name der Person (bewusste Entscheidung, siehe docs/ANLEITUNG.md).
"""
from __future__ import annotations

import os
import re
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

import yaml

from . import quellen, suchprofil

HUNTER_URL = "https://api.hunter.io/v2"
MONAT = 30 * 24 * 3600  # Hunter berechnet Wiederholungen im selben Monat nicht, der Cache spart trotzdem Anfragen
MUSTER = ["{first}.{last}", "{first}{last}", "{f}{last}", "{f}.{last}", "{first}_{last}", "{first}-{last}",
          "{last}.{first}", "{first}{l}", "{last}{f}", "{last}", "{first}"]


# ------------------------------------------------------------------ Muster (ohne Dienst)

def _norm(teil: str) -> str:
    s = teil.lower()
    for a, b in (("ä", "ae"), ("ö", "oe"), ("ü", "ue"), ("ß", "ss")):
        s = s.replace(a, b)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z-]", "", s)


def _vor_nach(name: str) -> Tuple[str, str]:
    teile = [t for t in re.sub(r"\(.*?\)|,.*$", "", name or "").split() if t]
    if not teile:
        return "", ""
    return _norm(teile[0]), (_norm(teile[-1]) if len(teile) > 1 else "")


def _einsetzen(muster: str, vor: str, nach: str) -> str:
    return (muster.replace("{first}", vor).replace("{last}", nach)
            .replace("{f}", vor[:1]).replace("{l}", nach[:1]))


def muster_ableiten(email: str, name: str) -> str:
    """Welches Muster steckt in einer bekannten Adresse? Leer, wenn keins passt (z. B. info@)."""
    lokal = (email or "").split("@")[0].lower()
    vor, nach = _vor_nach(name)
    if not lokal or not vor or not nach:
        return ""
    return next((m for m in MUSTER if _einsetzen(m, vor, nach) == lokal), "")


def muster_aus_text(text: str) -> str:
    """Muster aus einer Beschreibung wie „vorname.nachname@firma.de“ oder „{first}.{last}“."""
    t = (text or "").lower().split("@")[0].strip()
    for alt, neu in (("vorname", "{first}"), ("firstname", "{first}"), ("first_name", "{first}"),
                     ("nachname", "{last}"), ("lastname", "{last}"), ("last_name", "{last}")):
        t = t.replace(alt, neu)
    if not re.fullmatch(r"[a-z._{}-]+", t) or not re.search(r"\{(first|f)\}", t):
        return ""
    return t if re.sub(r"\{(first|last|f|l)\}", "", t).strip("._-") == "" else ""


def email_bauen(muster: str, name: str, domain: str) -> str:
    vor, nach = _vor_nach(name)
    if not muster or not domain or not vor or (("{last}" in muster or "{l}" in muster) and not nach):
        return ""
    return f"{_einsetzen(muster, vor, nach)}@{domain.lower()}"


# ------------------------------------------------------------------ Hunter

def _schluessel_pfad():
    return suchprofil.SUCHE / "schluessel.yaml"


def schluessel() -> str:
    if os.environ.get("HUNTER_API_KEY", "").strip():
        return os.environ["HUNTER_API_KEY"].strip()
    try:
        d = yaml.safe_load(_schluessel_pfad().read_text(encoding="utf-8")) or {}
    except (FileNotFoundError, yaml.YAMLError):
        return ""
    return str(d.get("hunter") or "").strip() if isinstance(d, dict) else ""


def schluessel_setzen(wert: str) -> None:
    """Speichert den Schlüssel nur für dich lesbar (600). Leerer Wert entfernt ihn."""
    wert = (wert or "").strip()
    if wert and (len(wert) > 200 or re.search(r"\s", wert)):
        raise ValueError("Das sieht nicht nach einem Hunter-Schlüssel aus.")
    p = _schluessel_pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"# Schlüssel für Hunter.io (E-Mail-Adressen). Nicht weitergeben.\nhunter: {wert}\n" if wert else "")
    os.chmod(p, 0o600)


def _hunter(pfad: str, params: Optional[Dict[str, str]] = None, ttl: int = 0) -> Dict[str, Any]:
    key = schluessel()
    if not key:
        raise ValueError("Kein Hunter-Schlüssel hinterlegt. Unter Stellensuche → Kontakte eintragen.")
    try:
        d = quellen._holen("Hunter", f"{HUNTER_URL}/{pfad}", params, headers={"X-API-KEY": key}, ttl=ttl)
    except quellen.QuelleGesperrt:
        raise ValueError("Hunter: Kontingent oder Limit erreicht. Nächsten Monat geht es weiter.")
    except quellen.QuellenFehler as e:
        if re.search(r"\b(401|403)\b", str(e)):
            raise ValueError("Hunter-Schlüssel ungültig oder gesperrt.")
        raise ValueError(str(e))
    return (d or {}).get("data") or {}


def finden(domain: str, name: str) -> Dict[str, Any]:
    vor, nach = name.split()[0] if name.split() else "", name.split()[-1] if len(name.split()) > 1 else ""
    if not domain or not vor or not nach:
        raise ValueError("Für die Suche braucht es Domain, Vor- und Nachname.")
    d = _hunter("email-finder", {"domain": domain, "first_name": vor, "last_name": nach}, ttl=MONAT)
    return {"email": d.get("email") or "", "score": d.get("score")}


def pruefen(email: str) -> Dict[str, Any]:
    if "@" not in (email or ""):
        raise ValueError("Keine gültige Adresse zum Prüfen.")
    d = _hunter("email-verifier", {"email": email}, ttl=MONAT)
    return {"status": d.get("status") or d.get("result") or "unknown", "score": d.get("score")}


def domain_muster(domain: str) -> str:
    d = _hunter("domain-search", {"domain": domain, "limit": "10"}, ttl=MONAT)
    return muster_aus_text(str(d.get("pattern") or ""))


def personen(domain: str) -> List[Dict[str, Any]]:
    """Bis zu 10 Adressen der Domain mit Name, Position, Bereich und Stufe (Hunter Domain Search, 1 Credit)."""
    if not domain:
        raise ValueError("Für die Suche braucht es die Domain der Firma.")
    d = _hunter("domain-search", {"domain": domain, "limit": "10"}, ttl=MONAT)
    return [p for p in d.get("emails") or [] if isinstance(p, dict) and p.get("value")]


def konto() -> Dict[str, Any]:
    d = _hunter("account")
    credits = ((d.get("requests") or {}).get("credits") or (d.get("requests") or {}).get("searches") or {})
    return {"plan": d.get("plan_name") or "", "verbraucht": credits.get("used"), "verfuegbar": credits.get("available")}
