"""Stellenanzeige aus Link oder Text holen."""
from __future__ import annotations

import json
import re
from typing import Dict

import httpx
from bs4 import BeautifulSoup

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/126.0 Safari/537.36",
    "Accept-Language": "de-DE,de;q=0.9,en;q=0.8",
}


class StellenFehler(RuntimeError):
    pass


def _html_zu_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for t in soup(["script", "style", "noscript", "svg", "nav", "footer", "header", "form"]):
        t.decompose()
    text = soup.get_text("\n")
    zeilen = [re.sub(r"\s+", " ", z).strip() for z in text.splitlines()]
    return "\n".join(z for z in zeilen if z)


def _jsonld_jobposting(soup: BeautifulSoup) -> str:
    """Viele Jobportale (StepStone, Personio, Workday, …) liefern die Anzeige als JSON-LD mit."""
    for s in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(s.string or "")
        except (json.JSONDecodeError, TypeError):
            continue
        kandidaten = data if isinstance(data, list) else data.get("@graph", [data]) if isinstance(data, dict) else []
        for d in kandidaten:
            if isinstance(d, dict) and "JobPosting" in str(d.get("@type")):
                teile = [
                    d.get("title", ""),
                    (d.get("hiringOrganization") or {}).get("name", "") if isinstance(d.get("hiringOrganization"), dict) else "",
                    _html_zu_text(d.get("description", "")),
                    _html_zu_text(d.get("qualifications", "") or ""),
                    _html_zu_text(d.get("responsibilities", "") or ""),
                ]
                return "\n".join(t for t in teile if t)
    return ""


def laden(url: str) -> Dict[str, str]:
    try:
        r = httpx.get(url, headers=HEADERS, follow_redirects=True, timeout=25)
        r.raise_for_status()
    except httpx.HTTPError as e:
        raise StellenFehler(f"Seite konnte nicht geladen werden ({e}). Bitte den Anzeigentext einfügen.")
    soup = BeautifulSoup(r.text, "html.parser")
    titel = soup.title.get_text(strip=True) if soup.title else ""
    text = _jsonld_jobposting(soup)
    if len(text) < 400:
        text = _html_zu_text(r.text)
    if len(text) < 400:
        raise StellenFehler("Auf der Seite wurde kaum Text gefunden (evtl. Login oder JavaScript nötig). "
                            "Bitte den Anzeigentext direkt einfügen.")
    return {"quelle": url, "titel": titel, "text": text[:30000]}
