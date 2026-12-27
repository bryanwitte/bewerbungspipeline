"""Stellenquellen ohne KI: holt Treffer und bringt sie in ein gemeinsames Format.

Quellen: Bundesagentur für Arbeit (inoffizielle, aber stabile Jobsuche-Schnittstelle), Arbeitnow (freie API),
LinkedIn-Gastsuche (ohne Login und ohne Cookies, verstößt gegen die LinkedIn-Bedingungen, bewusste Entscheidung
vom 19.10.), die öffentlichen Job-Schnittstellen der Bewerbungssysteme Greenhouse, Lever, Ashby und Personio
und die Suche hinter Getro-Jobboards von VCs (alle offenen Stellen der Portfoliofirmen, inoffiziell, ohne Login).

Antworten werden unter suche/cache/ zwischengespeichert, damit wiederholte Suchläufe die Quellen schonen.
"""
from __future__ import annotations

import base64
import hashlib
import html
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Any, Callable, Dict, List, Optional

import httpx
from bs4 import BeautifulSoup

from . import stelle, suchprofil

KURZTEXT = 400          # Zeichen Anzeigentext je Treffer (mehr braucht die Bewertung nicht)
ZEITLIMIT = 20          # Sekunden je Anfrage
STUNDE = 3600

BA_URL = "https://rest.arbeitsagentur.de/jobboerse/jobsuche-service/pc/v6/jobs"
BA_KEY = "jobboerse-jobsuche"  # öffentliche Client-ID der Jobbörse, kein Geheimnis
ARBEITNOW_URL = "https://www.arbeitnow.com/api/job-board-api"
LINKEDIN_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
GETRO_URL = "https://api.getro.com/api/v2/collections/{netz}/search/jobs"
GETRO_JE_SEITE = 20     # mehr gibt die Schnittstelle nicht zurück
GETRO_MAX_SEITEN = 50   # Obergrenze je Board (1000 Stellen)
GETRO_PAUSE = 0.3       # Sekunden zwischen den Seiten


class QuellenFehler(RuntimeError):
    pass


class QuelleGesperrt(QuellenFehler):
    """Die Quelle blockt gerade (429/999). Der Suchlauf macht ohne sie weiter."""


# ------------------------------------------------------------------ Erkennen und Vereinheitlichen

ARTEN_MUSTER = [  # Reihenfolge zählt: „PRAKTIKUM_TRAINEE“ ist ein Praktikum
    ("abschlussarbeit", r"masterarbeit|bachelorarbeit|abschlussarbeit|\bthesis\b"),
    ("werkstudent", r"werkstudent|working[ _]student"),
    ("praktikum", r"praktik|\binterns?\b|internship"),
    ("trainee", r"\btrainee"),
    ("freelance", r"freelanc"),
]


def art_erkennen(titel: str, typ: str = "") -> str:
    """Art der Stelle aus Titel und Typ-Angabe der Quelle; leer, wenn nicht eindeutig."""
    text = f"{titel} {typ}".lower()
    for art, muster in ARTEN_MUSTER:
        if re.search(muster, text):
            return art
    return ""


def umfang_erkennen(text: str) -> str:
    t = text.lower()
    if re.search(r"teilzeit|part[- ]?time", t):
        return "teilzeit"
    if re.search(r"vollzeit|full[- ]?time", t):
        return "vollzeit"
    return ""


def _text(roh: str) -> str:
    if not roh:
        return ""
    if "<" in roh or "&" in roh:
        roh = stelle._html_zu_text(html.unescape(roh))
    return re.sub(r"\s+", " ", roh).strip()


def _datum(v: Any) -> str:
    """ISO-Zeitpunkt, Sekunden oder Millisekunden seit 1970 → JJJJ-MM-TT."""
    if v in (None, ""):
        return ""
    if isinstance(v, (int, float)):
        sek = v / 1000 if v > 10 ** 11 else v
        return datetime.fromtimestamp(sek, tz=timezone.utc).strftime("%Y-%m-%d")
    s = str(v)
    return s[:10] if re.match(r"^\d{4}-\d{2}-\d{2}", s) else ""


def neu_treffer(quelle: str, extern_id: str, titel: str, firma: str, url: str, ort: str = "",
                remote: Optional[bool] = None, art: str = "", umfang: str = "", eintritt: str = "",
                veroeffentlicht: str = "", kurztext: str = "", typ: str = "") -> Dict[str, Any]:
    titel = re.sub(r"\s+", " ", titel or "").strip()
    text = _text(kurztext)
    return {
        "id": f"{quelle}:{extern_id}", "quelle": quelle, "titel": titel, "firma": (firma or "").strip(),
        "ort": re.sub(r"\s+", " ", ort or "").strip(), "remote": remote,
        "art": art or art_erkennen(titel, typ), "umfang": umfang or umfang_erkennen(f"{typ} {titel}"),
        "eintritt": (eintritt or "")[:7], "veroeffentlicht": _datum(veroeffentlicht), "url": url,
        "kurztext": text if len(text) <= KURZTEXT else text[:KURZTEXT].rsplit(" ", 1)[0] + "…",
    }


# ------------------------------------------------------------------ Abruf mit Cache

def _client() -> httpx.Client:
    return httpx.Client(headers=stelle.HEADERS, follow_redirects=True, timeout=ZEITLIMIT)


def _cache_pfad(schluessel: str):
    return suchprofil.SUCHE / "cache" / f"{hashlib.sha1(schluessel.encode()).hexdigest()[:20]}.json"


def _cache_lesen(schluessel: str, ttl: int) -> Optional[Any]:
    p = _cache_pfad(schluessel)
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        if time.time() - float(d["zeit"]) < ttl:
            return d["daten"]
    except (FileNotFoundError, json.JSONDecodeError, KeyError, ValueError):
        pass
    return None


def _cache_schreiben(schluessel: str, daten: Any) -> None:
    p = _cache_pfad(schluessel)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"zeit": time.time(), "daten": daten}, ensure_ascii=False), encoding="utf-8")


def _holen(name: str, url: str, params: Optional[Dict[str, str]] = None, headers: Optional[Dict[str, str]] = None,
           ttl: int = 0, json_antwort: bool = True, body: Optional[Dict[str, Any]] = None) -> Any:
    """GET, mit body als POST mit JSON."""
    schluessel = url + json.dumps(params or {}, sort_keys=True) + (json.dumps(body, sort_keys=True) if body is not None else "")
    if ttl:
        alt = _cache_lesen(schluessel, ttl)
        if alt is not None:
            return alt
    try:
        with _client() as c:
            if body is None:
                r = c.get(url, params=params, headers=headers)
            else:
                r = c.post(url, params=params, headers=headers, json=body)
    except httpx.HTTPError as e:
        raise QuellenFehler(f"{name}: keine Verbindung ({e.__class__.__name__}).")
    if r.status_code in (429, 999):
        raise QuelleGesperrt(f"{name} blockt gerade ({r.status_code}). Später noch einmal versuchen.")
    if r.status_code == 404:
        raise QuellenFehler(f"{name}: nicht gefunden (404). Stimmt die Kennung?")
    if r.status_code >= 400:
        raise QuellenFehler(f"{name}: Fehler {r.status_code}.")
    if json_antwort:
        try:
            daten = r.json()
        except ValueError:
            raise QuellenFehler(f"{name}: unerwartete Antwort (kein JSON).")
    else:
        daten = r.text
    if ttl:
        _cache_schreiben(schluessel, daten)
    return daten


# ------------------------------------------------------------------ Breite Quellen

BA_TEILZEIT = ("arbeitszeitTeilzeitAbend", "arbeitszeitTeilzeitNachmittag", "arbeitszeitTeilzeitVormittag",
               "arbeitszeitTeilzeitFlexibel")


def arbeitsagentur(begriff: str, arten: List[str], cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Jobsuche der Bundesagentur. Die Art filtert die Pipeline selbst (siehe treffer.filtern)."""
    params = {"was": begriff, "size": str(int(cfg.get("ba_max", 50))), "page": "1",
              "veroeffentlichtseit": str(int(cfg.get("max_alter_tage", 45)))}
    d = _holen("Arbeitsagentur", BA_URL, params, headers={"X-API-Key": BA_KEY}, ttl=STUNDE)
    out = []
    for x in d.get("ergebnisliste") or []:
        ref = x.get("referenznummer")
        if not ref:
            continue
        adresse = ((x.get("stellenlokationen") or [{}])[0] or {}).get("adresse") or {}
        umfang = "vollzeit" if x.get("arbeitszeitVollzeit") else ("teilzeit" if any(x.get(k) for k in BA_TEILZEIT) else "")
        out.append(neu_treffer(
            quelle="arbeitsagentur", extern_id=ref, titel=x.get("stellenangebotsTitel") or x.get("hauptberuf", ""),
            firma=x.get("firma", ""), ort=adresse.get("ort", ""), umfang=umfang,
            url=f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{ref}",
            eintritt=(x.get("eintrittszeitraum") or {}).get("von", ""),
            veroeffentlicht=(x.get("veroeffentlichungszeitraum") or {}).get("von", ""),
            typ=x.get("stellenangebotsart", ""), kurztext=x.get("hauptberuf", "")))
    return out


def arbeitnow(cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Arbeitnow hat keine Suche: die neuesten Seiten holen, gefiltert wird später nach Suchbegriffen."""
    out = []
    for seite in range(1, int(cfg.get("arbeitnow_seiten", 3)) + 1):
        d = _holen("Arbeitnow", ARBEITNOW_URL, {"page": str(seite)}, ttl=STUNDE)
        for x in d.get("data") or []:
            out.append(neu_treffer(
                quelle="arbeitnow", extern_id=x.get("slug", ""), titel=x.get("title", ""), firma=x.get("company_name", ""),
                ort=x.get("location", ""), remote=bool(x.get("remote")), url=x.get("url", ""),
                typ=" ".join(x.get("job_types") or []), kurztext=x.get("description", ""),
                veroeffentlicht=x.get("created_at")))
        if not (d.get("links") or {}).get("next"):
            break
    return out


def _linkedin_karten(text: str) -> List[Dict[str, Any]]:
    soup = BeautifulSoup(text or "", "html.parser")
    out = []
    for li in soup.find_all("li"):
        karte = li.find(attrs={"data-entity-urn": True})
        link = li.find("a", class_="base-card__full-link")
        m = re.search(r"(\d+)$", karte["data-entity-urn"]) if karte else None
        if not (m and link):
            continue

        def feld(tag: str, klasse: str) -> str:
            el = li.find(tag, class_=klasse)
            return el.get_text(" ", strip=True) if el else ""

        zeit = li.find("time")
        out.append(neu_treffer(
            quelle="linkedin", extern_id=m.group(1), titel=feld("h3", "base-search-card__title"),
            firma=feld("h4", "base-search-card__subtitle"), ort=feld("span", "job-search-card__location"),
            url=f"https://www.linkedin.com/jobs/view/{m.group(1)}",
            veroeffentlicht=zeit.get("datetime", "") if zeit else ""))
    return out


def linkedin(begriff: str, cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Öffentliche Gastsuche: ohne Account, wenige Seiten, Pause dazwischen."""
    out: List[Dict[str, Any]] = []
    sekunden = int(cfg.get("max_alter_tage", 45)) * 86400
    for seite in range(int(cfg.get("linkedin_max_seiten", 2))):
        if seite:
            time.sleep(float(cfg.get("linkedin_pause_sekunden", 2)))
        params = {"keywords": begriff, "location": str(cfg.get("linkedin_ort", "Germany")),
                  "f_TPR": f"r{sekunden}", "start": str(len(out))}
        try:
            text = _holen("LinkedIn", LINKEDIN_URL, params, ttl=6 * STUNDE, json_antwort=False)
        except QuelleGesperrt:  # LinkedIn drosselt oft nur kurz: einmal mit längerer Pause neu versuchen
            time.sleep(float(cfg.get("linkedin_pause_sekunden", 2)) * 4)
            text = _holen("LinkedIn", LINKEDIN_URL, params, ttl=6 * STUNDE, json_antwort=False)
        karten = _linkedin_karten(text)
        if not karten:
            break
        out += karten
    return out


# ------------------------------------------------------------------ Karriereseiten (Firmen-Merkliste)

def _remote(arbeitsort: str) -> Optional[bool]:
    a = (arbeitsort or "").lower()
    return True if "remote" in a else (False if a in ("onsite", "on-site", "hybrid") else None)


def greenhouse(kennung: str, name: str) -> List[Dict[str, Any]]:
    d = _holen("greenhouse", f"https://boards-api.greenhouse.io/v1/boards/{kennung}/jobs", {"content": "true"}, ttl=6 * STUNDE)
    if not isinstance(d, dict):
        raise QuellenFehler("greenhouse: unerwartete Antwort.")
    out = []
    for x in d.get("jobs") or []:
        typ = " ".join(str(m.get("value")) for m in x.get("metadata") or [] if isinstance(m.get("value"), str))
        out.append(neu_treffer(
            quelle="greenhouse", extern_id=f"{kennung}:{x.get('id')}", titel=x.get("title", ""), firma=name,
            ort=(x.get("location") or {}).get("name", ""), url=x.get("absolute_url", ""), typ=typ,
            veroeffentlicht=x.get("first_published") or x.get("updated_at"), kurztext=x.get("content", "")))
    return out


def lever(kennung: str, name: str) -> List[Dict[str, Any]]:
    try:
        d = _holen("lever", f"https://api.lever.co/v0/postings/{kennung}", {"mode": "json"}, ttl=6 * STUNDE)
    except QuellenFehler as e:
        if "404" not in str(e):
            raise
        d = _holen("lever", f"https://api.eu.lever.co/v0/postings/{kennung}", {"mode": "json"}, ttl=6 * STUNDE)
    if not isinstance(d, list):
        raise QuellenFehler("lever: unerwartete Antwort.")
    out = []
    for x in d:
        kat = x.get("categories") or {}
        out.append(neu_treffer(
            quelle="lever", extern_id=f"{kennung}:{x.get('id')}", titel=x.get("text", ""), firma=name,
            ort=kat.get("location", ""), remote=_remote(x.get("workplaceType", "")), url=x.get("hostedUrl", ""),
            typ=kat.get("commitment", ""), veroeffentlicht=x.get("createdAt"), kurztext=x.get("descriptionPlain", "")))
    return out


def ashby(kennung: str, name: str) -> List[Dict[str, Any]]:
    d = _holen("ashby", f"https://api.ashbyhq.com/posting-api/job-board/{kennung}", ttl=6 * STUNDE)
    if not isinstance(d, dict):
        raise QuellenFehler("ashby: unerwartete Antwort.")
    out = []
    for x in d.get("jobs") or []:
        if x.get("isListed") is False:
            continue
        remote = x.get("isRemote") if isinstance(x.get("isRemote"), bool) else None
        out.append(neu_treffer(
            quelle="ashby", extern_id=f"{kennung}:{x.get('id')}", titel=x.get("title", ""), firma=name,
            ort=x.get("location", ""), remote=remote, url=x.get("jobUrl", ""), typ=x.get("employmentType", ""),
            veroeffentlicht=x.get("publishedAt"), kurztext=x.get("descriptionPlain", "")))
    return out


def personio(kennung: str, name: str) -> List[Dict[str, Any]]:
    try:
        basis = f"https://{kennung}.jobs.personio.de"
        text = _holen("personio", f"{basis}/xml", ttl=6 * STUNDE, json_antwort=False)
    except QuellenFehler as e:
        if "404" not in str(e):
            raise
        basis = f"https://{kennung}.jobs.personio.com"
        text = _holen("personio", f"{basis}/xml", ttl=6 * STUNDE, json_antwort=False)
    try:
        wurzel = ET.fromstring(text)
    except ET.ParseError:
        raise QuellenFehler("personio: unerwartete Antwort (kein gültiges XML).")
    out = []
    for p in wurzel.findall("position"):
        def feld(tag: str) -> str:
            return (p.findtext(tag) or "").strip()

        beschreibung = " ".join((d.findtext("value") or "") for d in p.findall("jobDescriptions/jobDescription"))
        out.append(neu_treffer(
            quelle="personio", extern_id=f"{kennung}:{feld('id')}", titel=feld("name"), firma=name, ort=feld("office"),
            url=f"{basis}/job/{feld('id')}", typ=feld("employmentType"), umfang=umfang_erkennen(feld("schedule")),
            veroeffentlicht=feld("createdAt"), kurztext=beschreibung))
    return out


def getro(kennung: str, name: str) -> List[Dict[str, Any]]:
    """Getro-Jobboard eines VCs. kennung: Board-Nummer („617“) oder Board und Portfoliofirma („617:3316342“).
    Firma ist die Portfoliofirma, nicht der VC; die Links führen zur Anzeige im Bewerbungssystem der Firma."""
    m = re.match(r"^(\d+)(?::(\d+))?$", kennung or "")
    if not m:
        raise QuellenFehler(f"getro: ungültige Kennung „{kennung}“.")
    netz, organisation = m.groups()
    filter_ = {"organization.id": [int(organisation)]} if organisation else {}
    out: List[Dict[str, Any]] = []
    for seite in range(GETRO_MAX_SEITEN):
        if seite:
            time.sleep(GETRO_PAUSE)
        d = _holen("getro", GETRO_URL.format(netz=netz), headers={"Accept": "application/json"}, ttl=6 * STUNDE,
                   body={"hitsPerPage": GETRO_JE_SEITE, "page": seite, "filters": {**filter_, "page": seite}, "query": ""})
        ergebnis = d.get("results") if isinstance(d, dict) else None
        if not isinstance(ergebnis, dict) or not isinstance(ergebnis.get("jobs"), list):
            raise QuellenFehler("getro: unerwartete Antwort.")
        for x in ergebnis["jobs"]:
            org = x.get("organization") or {}
            out.append(neu_treffer(
                quelle="getro", extern_id=f"{netz}:{x.get('id')}", titel=x.get("title", ""), firma=org.get("name") or name,
                ort=", ".join(x.get("locations") or []), remote=_remote((x.get("work_mode") or "").replace("_", "-")),
                url=x.get("url", ""), typ=x.get("seniority") or "", veroeffentlicht=x.get("created_at")))
        if not ergebnis["jobs"] or len(out) >= int(ergebnis.get("count") or 0):
            break
    return out


FIRMEN_ADAPTER: Dict[str, Callable[[str, str], List[Dict[str, Any]]]] = {
    "greenhouse": greenhouse, "lever": lever, "ashby": ashby, "personio": personio, "getro": getro,
}


# ------------------------------------------------------------------ Volltext für die Bewerbung

def _linkedin_volltext(job_id: str) -> str:
    text = _holen("LinkedIn", f"https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{job_id}", json_antwort=False)
    soup = BeautifulSoup(text, "html.parser")
    el = soup.find(class_="show-more-less-html__markup") or soup.find(class_="description__text")
    return el.get_text("\n", strip=True) if el else stelle._html_zu_text(text)


def _ba_volltext(referenz: str) -> str:
    kennung = base64.b64encode(referenz.encode()).decode()
    d = _holen("Arbeitsagentur", f"{BA_URL.rsplit('/pc/', 1)[0]}/pc/v4/jobdetails/{kennung}", headers={"X-API-Key": BA_KEY})
    return str(d.get("stellenangebotsBeschreibung") or "")


def volltext(t: Dict[str, Any]) -> str:
    """Voller Anzeigentext für die Bewerbung. Versucht jede Quelle des Treffers, LinkedIn und Arbeitsagentur
    über ihre Schnittstellen, alles andere über die normale Anzeigen-Erkennung (JSON-LD/HTML)."""
    kopf = "\n".join(x for x in (t.get("titel"), t.get("firma"), t.get("ort")) if x)
    for q in t.get("quellen") or [{"quelle": t.get("quelle"), "id": t.get("id", ""), "url": t.get("url", "")}]:
        try:
            if q["quelle"] == "linkedin":
                text = _linkedin_volltext(q["id"].rsplit(":", 1)[-1])
            elif q["quelle"] == "arbeitsagentur":
                text = _ba_volltext(q["id"].split(":", 1)[1])
            else:
                text = stelle.laden(q["url"])["text"]
        except (QuellenFehler, stelle.StellenFehler, KeyError, IndexError):
            continue
        if len(text.strip()) >= 300:
            return f"{kopf}\n\n{text.strip()}"
    raise QuellenFehler("Der Anzeigentext ließ sich nicht laden. Bitte die Anzeige öffnen und den Text unter "
                        "„Neue Bewerbung“ einfügen.")
