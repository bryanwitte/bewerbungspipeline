"""Firmenlogos für die Bewerbungsliste.

Die Domain kommt aus der Bewerbung selbst (Link der Anzeige, wenn er nicht zu einem Jobportal gehört), sonst aus den
Kontakten, den Treffern oder den Firmenprofilen. Das Logo ist das größte Icon der Startseite (apple-touch-icon, icon),
sonst das Favicon über Google. Es wird als PNG in suche/cache/logos/ abgelegt; gibt es keins, merkt sich eine
.none-Datei das für eine Woche, damit nicht bei jedem Seitenaufruf neu gesucht wird."""
from __future__ import annotations

import io
import ipaddress
import json
import re
import threading
import time
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageStat

from . import firmenprofile, kontakte, pipeline, stelle, suchprofil, treffer

ZEITLIMIT = 5.0
MAX_BYTES = 1_000_000
GROESSE = 256          # Kantenlänge des gespeicherten PNG höchstens (Kachel bis 64 px bei doppelter Auflösung scharf)
MIN_KANTE = 32         # kleinere Icons sehen hochskaliert matschig aus
SCHARF_GENUG = 180     # ab dieser Kante wird nicht weiter gesucht
RAND = 0.14           # Rand um das Logo, Anteil der Kachel
KEIN_LOGO_TAGE = 7
GLEICHZEITIG = threading.Semaphore(4)   # die Liste fragt viele Logos auf einmal an
_SPERREN: Dict[str, threading.Lock] = {}
_SPERREN_LOCK = threading.Lock()

JOBPORTALE = (
    "linkedin.com", "greenhouse.io", "lever.co", "myworkdayjobs.com", "workday.com", "personio.de", "personio.com",
    "join.com", "stepstone.de", "indeed.com", "ashbyhq.com", "smartrecruiters.com", "recruitee.com", "workable.com",
    "softgarden.io", "softgarden.de", "teamtailor.com", "wellfound.com", "xing.com", "glassdoor.com", "glassdoor.de",
    "successfactors.com", "successfactors.eu", "icims.com", "jobvite.com", "bamboohr.com", "breezy.hr", "rippling.com",
    "ycombinator.com", "workatastartup.com", "welcometothejungle.com", "arbeitsagentur.de", "google.com",
)
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")
ZWEITEILIGE_ENDUNGEN = {"co", "com", "ac", "org", "net", "gov", "edu"}


def _ordner() -> Path:
    return suchprofil.SUCHE / "cache" / "logos" / "v2"  # v2: Kacheln statt roher Icons


# ------------------------------------------------------------------ Domain finden

def _host(url: str) -> str:
    try:
        return (urlparse(url if "://" in url else f"https://{url}").hostname or "").lower().strip(".")
    except ValueError:
        return ""


def domain(text: str) -> str:
    """Registrierbare Domain aus URL oder Host: careers.example.com → example.com, shop.example.co.uk → example.co.uk."""
    host = _host(text.strip())
    if not host or not DOMAIN_RE.match(host) or host == "localhost":
        return ""
    teile = host.split(".")
    n = 3 if len(teile) >= 3 and len(teile[-1]) == 2 and teile[-2] in ZWEITEILIGE_ENDUNGEN else 2
    return ".".join(teile[-n:])


def _ist_portal(d: str) -> bool:
    return any(d == p or d.endswith("." + p) for p in JOBPORTALE)


def _firmen_domain(*kandidaten: str) -> str:
    for k in kandidaten:
        d = domain(k or "")
        if d and not _ist_portal(d):
            return d
    return ""


def domain_fuer(bid: str) -> str:
    """Domain der Firma hinter einer Bewerbung, leer wenn keine Quelle etwas hergibt."""
    meta = json.loads((pipeline.ordner(bid) / "meta.json").read_text(encoding="utf-8"))
    firma = str(meta.get("firma") or "")
    d = _firmen_domain(str(meta.get("website") or ""), str(meta.get("quelle") or ""))
    if d:
        return d
    try:
        for t in treffer.laden()["treffer"].values():
            if t.get("bewerbung") == bid:
                d = _firmen_domain(str(t.get("website") or ""), str(t.get("url") or ""))
                if d:
                    return d
    except ValueError:
        pass
    if firma:
        try:
            k = kontakte.laden().get(suchprofil._slug(firma)) or {}
            d = _firmen_domain(str(k.get("domain") or ""), str(k.get("website") or ""))
        except ValueError:
            d = ""
        if d:
            return d
        try:
            p = firmenprofile.finden(firma) or {}
        except ValueError:
            p = {}
        return _firmen_domain(str(p.get("website") or ""))
    return ""


# ------------------------------------------------------------------ Logo holen

def _erlaubt(url: str) -> bool:
    """Nur http(s) zu öffentlichen Namen, keine IP-Adressen und nichts Lokales (auch nach Weiterleitungen)."""
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host or host == "localhost" or host.endswith((".local", ".localhost")):
        return False
    try:
        ipaddress.ip_address(host)
        return False
    except ValueError:
        return bool(DOMAIN_RE.match(host))


def _laden(client: httpx.Client, url: str) -> Optional[httpx.Response]:
    if not _erlaubt(url):
        return None
    try:
        with client.stream("GET", url) as r:
            if r.status_code != 200 or not _erlaubt(str(r.url)):
                return None
            inhalt = b""
            for stueck in r.iter_bytes():
                inhalt += stueck
                if len(inhalt) > MAX_BYTES:
                    return None
            return httpx.Response(200, content=inhalt, headers=r.headers, request=r.request)
    except httpx.HTTPError:
        return None


def _kantenlaenge(sizes: str) -> int:
    werte = [int(a) for a, _ in re.findall(r"(\d+)x(\d+)", sizes or "")]
    return max(werte, default=0)


def icon_links(html: str, basis: str) -> List[str]:
    """Icon-Links der Seite, bestes zuerst: apple-touch-icon, dann nach angegebener Größe. SVG fällt weg (kein Pillow)."""
    gefunden: List[Tuple[int, str]] = []
    for link in BeautifulSoup(html, "html.parser").find_all("link", href=True):
        rel = " ".join(link.get("rel") or []).lower()
        if "icon" not in rel or "mask-icon" in rel:
            continue
        href = urljoin(basis, str(link["href"]).strip())
        if href.lower().split("?")[0].endswith(".svg") or "svg" in str(link.get("type") or ""):
            continue
        rang = _kantenlaenge(str(link.get("sizes") or "")) or (180 if "apple-touch-icon" in rel else 16)
        gefunden.append((rang, href))
    return [h for _, h in sorted(gefunden, key=lambda x: -x[0])]


def _bild(daten: bytes) -> Optional[Image.Image]:
    """Öffnet PNG, ICO, JPEG, WebP …; bei ICO die größte Ebene. None, wenn es kein Bild oder zu klein ist."""
    try:
        with Image.open(io.BytesIO(daten)) as bild:
            if getattr(bild, "format", "") == "ICO" and hasattr(bild, "ico"):
                groesste = max(bild.ico.sizes(), default=None)  # type: ignore[attr-defined]
                if groesste:
                    bild.size = groesste
            bild.load()
            if min(bild.size) < MIN_KANTE:
                return None
            return bild.convert("RGBA")
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


def _hintergrund(bild: Image.Image) -> Tuple[Tuple[int, int, int], Image.Image]:
    """Farbe der Kachel und Maske des eigentlichen Logos. Transparente Logos bekommen Weiß (helle Logos Dunkelgrau),
    deckende behalten ihre Randfarbe, damit eine farbige App-Kachel farbig bleibt."""
    alpha = bild.getchannel("A")
    if alpha.getextrema()[0] < 250:
        maske = alpha.point(lambda a: 255 if a > 24 else 0)
        hell = ImageStat.Stat(bild.convert("L"), maske).mean[0] if maske.getbbox() else 0
        return ((34, 34, 34) if hell > 220 else (255, 255, 255)), maske
    rgb = bild.convert("RGB")
    w, h = rgb.size
    ecken = [rgb.getpixel(xy) for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    farbe = tuple(sorted(ecken)[1])  # robust gegen eine abweichende Ecke
    abstand = ImageChops.difference(rgb, Image.new("RGB", rgb.size, farbe)).convert("L")
    return farbe, abstand.point(lambda v: 255 if v > 28 else 0)  # type: ignore[return-value]


def kachel(bild: Image.Image) -> Optional[bytes]:
    """Quadratische Logo-Kachel als PNG: Logo auf seinen Inhalt zugeschnitten, mittig mit gleichmäßigem Rand."""
    farbe, maske = _hintergrund(bild)
    box = maske.getbbox()
    if not box:
        return None
    logo_teil = bild.crop(box)
    w, h = logo_teil.size
    seite = max(1, round(max(w, h) / (1 - 2 * RAND)))
    flaeche = Image.new("RGBA", (seite, seite), (*farbe, 255))
    flaeche.alpha_composite(logo_teil, ((seite - w) // 2, (seite - h) // 2))
    ziel = min(GROESSE, max(seite, 128))  # kleine Icons sauber hochrechnen, statt den Browser verwischen zu lassen
    if seite != ziel:
        flaeche = flaeche.resize((ziel, ziel), Image.Resampling.LANCZOS)
    raus = io.BytesIO()
    flaeche.convert("RGB").save(raus, format="PNG", optimize=True)
    return raus.getvalue()


def als_png(daten: bytes) -> Optional[bytes]:
    bild = _bild(daten)
    return kachel(bild) if bild is not None else None


def _kandidaten(client: httpx.Client, d: str) -> Iterable[str]:
    start = _laden(client, f"https://{d}/") or _laden(client, f"https://www.{d}/")
    if start is not None:
        yield from icon_links(start.text, str(start.url))[:5]
    yield f"https://{d}/apple-touch-icon.png"
    yield f"https://www.google.com/s2/favicons?domain={d}&sz=256"


def holen(d: str, client: Optional[httpx.Client] = None) -> Optional[bytes]:
    """Sucht das schärfste Logo für die Domain (alle Quellen, größtes Bild gewinnt) und gibt es als Kachel-PNG zurück."""
    eigener = client is None
    client = client or httpx.Client(headers=stelle.HEADERS, follow_redirects=True, timeout=ZEITLIMIT)
    try:
        bestes: Optional[Image.Image] = None
        for url in dict.fromkeys(_kandidaten(client, d)):
            r = _laden(client, url)
            bild = _bild(r.content) if r is not None else None
            if bild is not None and (bestes is None or min(bild.size) > min(bestes.size)):
                bestes = bild
            if bestes is not None and min(bestes.size) >= SCHARF_GENUG:
                break
        return kachel(bestes) if bestes is not None else None
    finally:
        if eigener:
            client.close()


def _sperre(d: str) -> threading.Lock:
    with _SPERREN_LOCK:
        return _SPERREN.setdefault(d, threading.Lock())


def logo(bid: str) -> Optional[Path]:
    """Pfad zum PNG-Logo der Firma hinter der Bewerbung, None wenn es keins gibt."""
    d = domain_fuer(bid)
    if not d:
        return None
    ordner = _ordner()
    datei, leer = ordner / f"{d}.png", ordner / f"{d}.none"
    with _sperre(d):
        if datei.is_file():
            return datei
        if leer.is_file() and time.time() - leer.stat().st_mtime < KEIN_LOGO_TAGE * 86400:
            return None
        with GLEICHZEITIG:
            png = holen(d)
        ordner.mkdir(parents=True, exist_ok=True)
        if not png:
            leer.write_text("", encoding="utf-8")
            return None
        datei.write_bytes(png)
        leer.unlink(missing_ok=True)
        return datei

