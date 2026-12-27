"""Firmen-Merkliste: Firmen, deren Karriereseiten bei jedem Suchlauf ohne KI mit abgefragt werden.

Das Bewerbungssystem (Greenhouse, Lever, Ashby, Personio) oder ein Getro-Jobboard eines VCs wird aus der
Karriere-URL oder, falls nötig, aus dem Seiteninhalt erkannt. Firmen ohne erkanntes System bleiben auf der Liste (für später, z. B. Kontakte),
werden aber nicht automatisch abgefragt.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import httpx

from . import quellen, suchprofil

SPERRE = threading.Lock()

# Reihenfolge zählt: Getro zuerst (VC-Boards verlinken die Systeme ihrer Portfoliofirmen), dann eingebettete Greenhouse-Boards
ATS_MUSTER: List[Tuple[str, str]] = [
    ("getro", r"api\.getro\.com/api/v\d+/collections/(\d+)"),
    ("getro", r"__GETRO_BOARD_POLICY\s*=\s*\{\s*\"network_id\"\s*:\s*\"?(\d+)"),
    ("greenhouse", r"greenhouse\.io/embed/job_board(?:/js)?\?for=([a-z0-9_-]+)"),
    ("greenhouse", r"(?:job-)?boards(?:\.eu)?\.greenhouse\.io/(?!embed)([a-z0-9_-]+)"),
    ("lever", r"jobs\.(?:eu\.)?lever\.co/([a-z0-9_.-]+)"),
    ("ashby", r"jobs\.ashbyhq\.com/([a-z0-9_.-]+)"),
    ("ashby", r"api\.ashbyhq\.com/posting-api/job-board/([a-z0-9_.-]+)"),
    ("personio", r"([a-z0-9-]+)\.jobs\.personio\.(?:de|com)"),
]
NICHT_ERKANNT = ("Bewerbungssystem nicht erkannt. Die Firma bleibt auf der Liste, ihre Stellen werden aber "
                 "noch nicht automatisch abgefragt.")


def _pfad():
    return suchprofil.SUCHE / "firmen.json"


def ats_aus_text(text: str) -> Optional[Tuple[str, str]]:
    """Findet Bewerbungssystem und Kennung in einer URL oder einem Seiteninhalt."""
    for ats, muster in ATS_MUSTER:
        m = re.search(muster, text or "", re.IGNORECASE)
        if m:
            return ats, m.group(1).lower()
    return None


JOBBOERSEN = re.compile(r"^(?:https?://)?(?:[a-z0-9-]+\.)*(?:join\.com|berlinstartupjobs\.com|indeed\.[a-z.]+|stepstone\.[a-z.]+|"
                        r"linkedin\.com|xing\.com|glassdoor\.[a-z.]+|wellfound\.com|arbeitnow\.com|welcometothejungle\.com|"
                        r"startup\.jobs|arbeitsagentur\.de|getro\.com|otta\.com|ycombinator\.com|jobs\.[a-z0-9-]+\.vc)(?:/|$)",
                        re.IGNORECASE)
JOBBOERSE = ("Link führt zu einer Jobbörse, nicht zur Firma. Bewerbungssystem nicht erkannt; die Anzeige bleibt als Link "
             "auf der Liste.")


VC_BOARD = re.compile(r"^(?:https?://)?(?:[a-z0-9-]+\.)*(?:getro\.com|jobs\.[a-z0-9-]+\.vc)(?:/|$)", re.IGNORECASE)
GETRO_FIRMA = re.compile(r'"company"\s*:\s*\{\s*"id"\s*:\s*(\d+)')


def ist_jobboerse(url: str) -> bool:
    return bool(JOBBOERSEN.match((url or "").strip()))


def _getro_kennung(netz: str, url: str, text: str) -> str:
    """Auf der Seite einer Portfoliofirma (…/companies/<firma>) nur deren Stellen, sonst das ganze Board."""
    m = GETRO_FIRMA.search(text) if re.search(r"/companies/[^/?#]+", url) else None
    return f"{netz}:{m.group(1)}" if m else netz


def erkennen(url: str) -> Tuple[str, str, str]:
    """(ats, kennung, hinweis). Erst die URL, dann der Seiteninhalt. Jobbörsen-Seiten gehören nicht der Firma und
    verlinken oft fremde Systeme; bei ihnen zählt nur ein Getro-Board (VC-Boards wie jobs.<vc>.vc)."""
    gefunden = ats_aus_text(url)
    if gefunden:
        return gefunden[0], gefunden[1], ""
    boerse = ist_jobboerse(url)
    if boerse and not VC_BOARD.match(url.strip()):
        return "", "", JOBBOERSE
    try:
        with quellen._client() as c:
            r = c.get(url)
        gefunden = ats_aus_text(r.text) or ats_aus_text(str(r.url))
    except httpx.HTTPError as e:
        return "", "", f"Karriereseite nicht erreichbar ({e.__class__.__name__}). {NICHT_ERKANNT}"
    if gefunden and gefunden[0] == "getro":
        return "getro", _getro_kennung(gefunden[1], str(r.url), r.text), ""
    if boerse:
        return "", "", JOBBOERSE
    return (gefunden[0], gefunden[1], "") if gefunden else ("", "", NICHT_ERKANNT)


RECHTSFORM = re.compile(r"\b(gmbh|ag|se|kg|co|inc|ltd|ug|gbr|llc|bv|sas|haftungsbeschraenkt)\b")
GERATEN = "Kennung geraten, bitte einmal prüfen, ob die Stellen wirklich zu dieser Firma gehören."


def kennungen(name: str, website: str = "") -> List[str]:
    """Übliche Kennungen einer Firma bei den Bewerbungssystemen: mit Bindestrich, zusammengeschrieben, Domain."""
    basis = RECHTSFORM.sub(" ", suchprofil._slug(name).replace("-", " ")).split()
    domain = re.sub(r"^(?:https?://)?(?:www\.)?([^/.]+)\..*$", r"\1", website.lower()) if website and not ist_jobboerse(website) else ""
    kandidaten = ["-".join(basis), "".join(basis), domain]
    return [k for i, k in enumerate(kandidaten) if k and re.match(r"^[a-z0-9-]+$", k) and k not in kandidaten[:i]]


def ats_raten(name: str, website: str = "") -> Optional[Tuple[str, str]]:
    """Probiert die Kennungen bei Greenhouse, Lever, Ashby und Personio durch (ohne KI, wenige Anfragen)."""
    for kennung in kennungen(name, website):
        for ats in ("greenhouse", "lever", "ashby", "personio"):
            try:
                quellen.FIRMEN_ADAPTER[ats](kennung, name)
                return ats, kennung
            except quellen.QuellenFehler:
                continue
    return None


def liste() -> List[Dict[str, Any]]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/firmen.json ist beschädigt: {e}")


def _schreiben(eintraege: List[Dict[str, Any]]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(eintraege, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def hinzufuegen(name: str, url: str, quelle: str = "manuell", warum: str = "", website: str = "",
                raten: bool = False, kategorie: str = "") -> Dict[str, Any]:
    """raten: Bewerbungssystem notfalls über übliche Kennungen suchen (für entdeckte Firmen)."""
    name, url = (name or "").strip(), (url or "").strip()
    if not name:
        raise ValueError("Bitte einen Firmennamen angeben.")
    if not re.match(r"^https?://[^\s/]+", url):
        raise ValueError("Bitte die Karriereseite als vollständige Adresse angeben (https://…).")
    fid = suchprofil._slug(name)
    if any(f["id"] == fid for f in liste()):
        raise ValueError(f"{name} steht schon auf der Merkliste.")
    ats, kennung, hinweis = erkennen(url)  # Netzabruf außerhalb der Sperre
    if not ats and raten:
        geraten = ats_raten(name, website or ("" if ist_jobboerse(url) else url))
        if geraten:
            ats, kennung, hinweis = geraten[0], geraten[1], GERATEN
    eintrag = {"id": fid, "name": name, "karriere_url": url, "ats": ats, "kennung": kennung, "hinweis": hinweis,
               "quelle": quelle, "hinzugefuegt": datetime.now().isoformat(timespec="seconds"),
               **({"warum": warum.strip()} if warum.strip() else {}), **({"website": website} if website else {}),
               **({"kategorie": kategorie} if kategorie else {})}
    with SPERRE:
        vorhanden = liste()
        if any(f["id"] == fid for f in vorhanden):
            raise ValueError(f"{name} steht schon auf der Merkliste.")
        _schreiben([*vorhanden, eintrag])
    return eintrag


def entfernen(fid: str) -> None:
    with SPERRE:
        vorhanden = liste()
        rest = [f for f in vorhanden if f["id"] != fid]
        if len(rest) == len(vorhanden):
            raise KeyError(fid)
        _schreiben(rest)
