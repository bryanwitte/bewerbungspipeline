"""Bewerbungsformulare vorausfüllen (Stufe 2 der Warteschlange).

Ein eigenes Chromium (Playwright, Profil in suche/browser/) läuft unsichtbar ohne Fenster. Je Bewerbung öffnet es die
Anzeige, findet das Formular (auch in iframes oder hinter „Apply“), liest die Felder aus, lässt Claude jedem Feld einen
Wert zuordnen und merkt sich die Antworten in der Bewerbung. Zum Ansehen öffnet formular_fenster.py das Formular in
einem normalen Chromium-Fenster und füllt es dort aus den gemerkten Antworten (ohne neuen KI-Aufruf), markiert grün
ausgefüllt und gelb bitte prüfen. Abgeschickt wird nie. Login, CAPTCHA und LinkedIn bleiben beim Bewerber.
Alle Playwright-Aufrufe laufen in einem einzigen Thread (Playwright ist nicht threadsicher)."""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import shutil

from . import anschreiben, db, dokumente, formular_anschreiben, formular_gedaechtnis, formular_js, llm, pipeline, prompts_formular

Fortschritt = Callable[[str], None]
TEXTARTEN = {"text", "email", "tel", "url", "number", "langtext", "date", "month", "input", "textarea"}
ATS_FORMULAR = {"jobs.ashbyhq.com": "/application", "jobs.lever.co": "/apply", "ats.rippling.com": "/apply"}
LADEZEIT_MS = 25000
FORMULAR_MS = 25000       # so lange darf das Formular nach dem Laden der Seite noch auf sich warten lassen
FORMULAR_TAKT_MS = 500
ANSICHT = {"width": 1200, "height": 820}  # Fenstergröße des unsichtbaren Browsers
MAX_OFFEN = 12            # so viele Formulare bleiben gleichzeitig offen, ältere werden beim Ansehen neu gefüllt
_THREAD = ThreadPoolExecutor(max_workers=1, thread_name_prefix="formular")
_ZUSTAND: Dict[str, Any] = {"pw": None, "ctx": None, "seiten": {}}


# ------------------------------------------------------------------ reine Hilfen (ohne Browser, getestet)

def ziel_url(m: Dict[str, Any]) -> str:
    for url in (m.get("formular"), m.get("quelle")):
        if url and re.match(r"^https?://", str(url)):
            return str(url)
    return ""


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def formular_adresse(url: str) -> str:
    """Bei Bewerbungssystemen mit eigener Formularseite gleich dorthin (Ashby: …/application, Lever: …/apply)."""
    endung = ATS_FORMULAR.get(_host(url))
    pfad = urlparse(url).path.rstrip("/")
    if endung and not pfad.endswith(endung):
        return url.split("?")[0].rstrip("/") + endung
    return url


def passende_option(wert: str, optionen: List[str]) -> Optional[str]:
    """Option, die am besten zum Wert passt: gleich, enthalten, sonst ähnlich genug (sonst None)."""
    w = wert.strip().casefold()
    if not w or not optionen:
        return None
    for o in optionen:
        if o.strip().casefold() == w:
            return o
    for o in optionen:
        if w in o.casefold() or o.casefold() in w:
            return o
    beste = max(optionen, key=lambda o: SequenceMatcher(None, w, o.casefold()).ratio())
    return beste if SequenceMatcher(None, w, beste.casefold()).ratio() >= 0.6 else None


def wahr(wert: Any) -> bool:
    return str(wert).strip().casefold() in {"true", "ja", "yes", "1", "x", "checked"}


def zuordnung(antwort: List[Dict[str, Any]], felder: List[Dict[str, Any]], dateien: Dict[str, Path]) -> List[Dict[str, Any]]:
    """Claudes Antwort mit den echten Feldern abgleichen: unbekannte IDs weg, Dateien nur, wenn es sie gibt,
    Pflichtfelder ohne Antwort kommen als leer und unsicher dazu."""
    bekannt = {f["id"]: f for f in felder}
    out: Dict[str, Dict[str, Any]] = {}
    for a in antwort:
        f = bekannt.get(str(a.get("id")))
        if not f:
            continue
        datei = str(a.get("datei") or "")
        if f["art"] == "datei":
            if datei not in dateien:
                continue
            out[f["id"]] = {**f, "wert": "", "datei": datei, "sicher": bool(a.get("sicher", True))}
            continue
        wert = str(a.get("wert") or "").strip()
        if f.get("max"):
            wert = wert[: int(f["max"])]
        out[f["id"]] = {**f, "wert": wert, "datei": "", "sicher": bool(a.get("sicher")) and bool(wert)}
    for f in felder:
        if f.get("pflicht") and f["id"] not in out:
            out[f["id"]] = {**f, "wert": "", "datei": "", "sicher": False}
    return list(out.values())


def freitext_auffuellen(werte: List[Dict[str, Any]], anschreiben_text: str) -> List[Dict[str, Any]]:
    """Leere Freitextfelder (Motivation, „Was sollten wir noch wissen?“) nie leer lassen: notfalls der Anfang des
    Anschreibens, gelb zum Prüfen."""
    text = re.sub(r"\s+", " ", anschreiben_text).strip()
    if not text:
        return werte
    out = []
    for w in werte:
        if w["art"] == "langtext" and not w.get("wert"):
            grenze = int(w.get("max") or 1200)
            passend = text if len(text) <= grenze else text[:grenze].rsplit(". ", 1)[0].rstrip(".") + "."
            if formular_anschreiben.kurz(w):
                passend = " ".join(re.split(r"(?<=[.!?])\s+", passend)[:2])
            w = {**w, "wert": passend, "sicher": False}
        out.append(w)
    return out


def aus_speicher(gemerkt: List[Dict[str, Any]], felder: List[Dict[str, Any]]) -> Optional[List[Dict[str, Any]]]:
    """Frühere Antworten auf neu gelesene Felder übertragen (gleiche Art und Beschriftung). None, wenn das Formular
    sich zu sehr geändert hat: dann ordnet Claude neu zu."""
    if not gemerkt:
        return None
    # Bis Dezember 2026 zählte das unsichtbare Hilfsfeld neben jedem Pflicht-Dropdown als eigenes Feld: nicht mitzählen
    dropdowns = {g.get("label") for g in gemerkt if g.get("art") == "suche"} | {"Select..."}
    gemerkt = [g for g in gemerkt if g.get("art") != "input" or g.get("label") not in dropdowns]
    alt = {(g.get("art"), g.get("label")): g for g in gemerkt}
    werte = []
    for f in felder:
        g = alt.get((f["art"], f.get("label")))
        if g:
            werte.append({**f, "wert": g.get("wert", ""), "datei": g.get("datei", ""), "sicher": bool(g.get("sicher"))})
        elif f.get("pflicht"):
            return None
    return werte if len(werte) >= 0.8 * len(gemerkt) else None


def _merken(werte: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    original = [{**w, "wert": w["ersatz"], "sicher": False} if w.get("ersatz") else w for w in werte]
    return [{k: w.get(k) for k in ("art", "label", "wert", "datei", "sicher")} for w in original]


# ------------------------------------------------------------------ Bewerbungsdaten für Claude

def _pdf_text(p: Path) -> str:
    try:
        from . import pdflesen  # noqa: PLC0415 – nur hier gebraucht
        return pdflesen.text(p)[:12000]
    except Exception:  # noqa: BLE001 – ohne Text arbeitet Claude mit den übrigen Daten
        return ""


def dateien(bid: str) -> Dict[str, Path]:
    o, m = pipeline.ordner(bid), pipeline.meta(bid)
    out: Dict[str, Path] = {}
    for art, name in (("lebenslauf", m.get("datei")), ("anschreiben", m.get("anschreiben_datei"))):
        p = o / f"{name}.pdf" if name else None
        if p and p.exists():
            out[art] = p
    mappe = (m.get("mail") or {}).get("mappe")
    if mappe and (o / mappe).exists():
        out["mappe"] = o / mappe
    return {**out, **_dokumente(o, str(m.get("sprache") or "de"))}


def _dokumente(o: Path, sprache: str) -> Dict[str, Path]:
    """Zeugnisse und Notenspiegel als PDF mit lesbarem Namen (im Bewerbungsordner unter _formular/)."""
    ziel = o / "_formular"
    ziel.mkdir(exist_ok=True)
    out: Dict[str, Path] = {}
    for d in dokumente.liste():
        try:
            quelle = dokumente.teil_als_pdf(d["id"], sprache, ziel) or dokumente.original(d["id"])
        except (FileNotFoundError, OSError, ValueError):
            continue
        if quelle.suffix.lower() != ".pdf":
            continue
        name = re.sub(r"[^\w.-]+", "_", dokumente.anlagen_name(d, sprache) or d.get("titel") or d["id"]).strip("_")[:80]
        datei = ziel / f"{name}.pdf"
        if quelle != datei:
            shutil.copyfile(quelle, datei)
        out[f"dok_{d['id']}"] = datei
    return out


def _anschreiben_text(o: Path, m: Dict[str, Any]) -> str:
    p = o / f"anschreiben_v{m.get('anschreiben_version')}.json"
    if not m.get("anschreiben_version") or not p.exists():
        return ""
    a = json.loads(p.read_text(encoding="utf-8"))
    return "\n\n".join(str(x.get("text", x) if isinstance(x, dict) else x) for x in a.get("absaetze", []))


def _datei_inhalt(schluessel: str) -> str:
    if schluessel.startswith("dok_"):
        try:
            d = dokumente.meta(schluessel[4:])
            return f"{d.get('titel', '')} ({d.get('art', '')})"
        except (FileNotFoundError, OSError, ValueError):
            return ""
    return {"lebenslauf": "Lebenslauf (CV/Resume)", "anschreiben": "Anschreiben (Cover Letter)",
            "mappe": "Bewerbungsmappe: Lebenslauf, Anschreiben und Anlagen in einem PDF"}.get(schluessel, "")


def _stelle(bid: str) -> Dict[str, Any]:
    try:
        return json.loads((pipeline.ordner(bid) / "stelle.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def gebiet(bid: str) -> str:
    """Rechtsraum der Stelle (USA, EU ...) für gelernte Antworten zu Visum und Arbeitserlaubnis."""
    return formular_gedaechtnis.gebiet(_stelle(bid).get("ort"))


def bewerbungsdaten(bid: str, vorhanden: Dict[str, Path]) -> Dict[str, Any]:
    o, m = pipeline.ordner(bid), pipeline.meta(bid)
    stelle = _stelle(bid)
    person = db.person()
    return {
        "heute": date.today().isoformat(),
        "name": person.get("name"),
        "kurzprofil": person.get("headlines"),
        "motivation": person.get("motivation"),
        "firma": m.get("firma"), "rolle": m.get("rolle"), "sprache_bewerbung": m.get("sprache"),
        "lead": m.get("lead"),
        "verfuegbarkeit": anschreiben._verfuegbarkeit(m),
        "stelle": {k: stelle.get(k) for k in ("ort", "art", "rahmen", "region", "zusammenfassung", "unternehmenstyp")},
        "wohnort": (person.get("ort") or {}).get("en") or (person.get("ort") or {}).get("de"),
        "sprachen": person.get("sprachen"),
        "ausbildung": [{"titel": (st.get("titel") or {}).get("en") if isinstance(st.get("titel"), dict) else st.get("titel"),
                        "start": st.get("start"), "ende": st.get("ende"), "abgeschlossen": db.abgeschlossen(st)}
                       for st in db.stationen(nur_aktiv=True).values() if st.get("kategorie") == "ausbildung"],
        "lebenslauf_text": _pdf_text(vorhanden["lebenslauf"]) if "lebenslauf" in vorhanden else "",
        "anschreiben_text": _anschreiben_text(o, m),
        "dateien": [{"datei": k, "inhalt": _datei_inhalt(k)} for k in sorted(vorhanden)],
    }


# ------------------------------------------------------------------ Browser (nur im Formular-Thread)

def _im_browser(fn: Callable[..., Any], *args: Any) -> Any:
    return _THREAD.submit(fn, *args).result(timeout=180)


def pw() -> Any:
    """Playwright, einmal gestartet (nur im Formular-Thread)."""
    if _ZUSTAND["pw"] is None:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415 – Abhängigkeit nur für diese Funktion
        _ZUSTAND["pw"] = sync_playwright().start()
    return _ZUSTAND["pw"]


# Weniger Prüfungen (CAPTCHA): Chromium ohne die Kennzeichen eines ferngesteuerten Browsers starten.
TARNUNG = {"args": ["--disable-blink-features=AutomationControlled"], "ignore_default_args": ["--enable-automation"]}


def _kontext() -> Any:
    ctx = _ZUSTAND["ctx"]
    if ctx is not None:
        return ctx
    pw()
    ordner = db.ROOT / "suche" / "browser"
    ordner.mkdir(parents=True, exist_ok=True)
    ctx = _starten(ordner, _ZUSTAND.get("ua"))
    ua = ctx.pages[0].evaluate("navigator.userAgent") if ctx.pages else ""
    if "HeadlessChrome" in ua:  # manche Portale sperren „HeadlessChrome“: einmal mit normaler Kennung neu starten
        ctx.close()
        _ZUSTAND["ua"] = ua.replace("HeadlessChrome", "Chrome")
        ctx = _starten(ordner, _ZUSTAND["ua"])

    def weg(*_: Any) -> None:
        _ZUSTAND["ctx"], _ZUSTAND["seiten"] = None, {}
    ctx.on("close", weg)
    _ZUSTAND["ctx"] = ctx
    return ctx


# Im Hintergrund darf nichts abgeschickt werden: Formulare können nicht senden, und Anfragen, die nach Absenden
# aussehen, werden verworfen. Abgeschickt wird nur von Hand im sichtbaren Fenster.
NIE_ABSENDEN_JS = """(() => {
  const halt = (e) => { e.preventDefault(); e.stopImmediatePropagation(); };
  window.addEventListener("submit", halt, true);
  HTMLFormElement.prototype.submit = function () {};
  HTMLFormElement.prototype.requestSubmit = function () {};
})();"""
ABSENDEN_URL = re.compile(r"appl(y|ication)|submit|bewerb|candidate", re.I)


def sieht_nach_absenden(methode: str, url: str, daten: str) -> bool:
    if methode.upper() not in ("POST", "PUT", "PATCH"):
        return False
    return bool(ABSENDEN_URL.search(url)) or "mutation" in (daten or "")


def _absenden_sperren(route: Any) -> None:
    r = route.request
    try:
        daten = r.post_data or ""
    except Exception:  # noqa: BLE001 – binäre Daten (Datei-Upload): nach der URL entscheiden
        daten = ""
    if sieht_nach_absenden(r.method, r.url, daten):
        route.abort()
    else:
        route.continue_()


def _starten(ordner: Any, ua: Optional[str]) -> Any:
    """Volles Chromium ohne Fenster und ohne Dock-Symbol, nur fürs Vorausfüllen im Hintergrund."""
    ctx = _ZUSTAND["pw"].chromium.launch_persistent_context(
        str(ordner), channel="chromium", headless=True, accept_downloads=False, viewport=ANSICHT,
        locale="de-DE", **TARNUNG, **({"user_agent": ua} if ua else {}))
    ctx.add_init_script(NIE_ABSENDEN_JS)
    ctx.route("**/*", _absenden_sperren)
    return ctx


def _felder_in(frame: Any) -> List[Dict[str, Any]]:
    try:
        return frame.evaluate(formular_js.FELDER)
    except Exception:  # noqa: BLE001 – fremde oder gerade wechselnde Frames
        return []


def _bestes_frame(page: Any) -> Tuple[Any, List[Dict[str, Any]]]:
    beste: Tuple[Any, List[Dict[str, Any]]] = (page.main_frame, [])
    for frame in page.frames:
        felder = _felder_in(frame)
        if len([f for f in felder if f["art"] != "datei"]) > len([f for f in beste[1] if f["art"] != "datei"]):
            beste = (frame, felder)
    return beste


def _warten(page: Any) -> None:
    try:
        page.wait_for_load_state("networkidle", timeout=8000)
    except Exception:  # noqa: BLE001 – manche Seiten werden nie ganz ruhig
        page.wait_for_timeout(1500)


def _oeffnen(bid: str, url: str) -> Dict[str, Any]:
    alt = _ZUSTAND["seiten"].pop(bid, None)
    if alt and not alt["page"].is_closed():
        alt["page"].close()
    offen = sorted(((b, e) for b, e in _ZUSTAND["seiten"].items() if not e["page"].is_closed()), key=lambda x: x[1]["seit"])
    for b, e in offen[: max(0, len(offen) - MAX_OFFEN + 1)]:
        e["page"].close()
        _ZUSTAND["seiten"].pop(b, None)
    page = _kontext().new_page()
    lage = formular_laden(page, url)
    _ZUSTAND["seiten"][bid] = {"page": page, "frame": lage.pop("frame"), "seit": time.time(), "felder": lage["felder"]}
    return lage


def _auf_formular_warten(page: Any, knopf_reicht: bool) -> Tuple[Any, List[Dict[str, Any]]]:
    """Bestes Frame mit Feldern. Bei langsamem Netz erscheint das Formular erst lange nach der Seite: so lange nachsehen,
    bis es da ist, eine Anmeldung oder Prüfung davor steht oder (knopf_reicht) ein „Bewerben“-Knopf zu sehen ist."""
    frame, felder = _bestes_frame(page)
    for _ in range(FORMULAR_MS // FORMULAR_TAKT_MS):
        if len(felder) >= 3 or hindernis(page) in ("login", "pruefung"):
            break
        if knopf_reicht and page.evaluate(formular_js.BEWERBEN_KNOPF):
            break
        page.wait_for_timeout(FORMULAR_TAKT_MS)
        frame, felder = _bestes_frame(page)
    return frame, felder


def formular_laden(page: Any, url: str) -> Dict[str, Any]:
    """Seite laden und das Formular darauf finden (einmal „Bewerben“ klicken, wenn nötig)."""
    page.goto(formular_adresse(url), wait_until="domcontentloaded", timeout=LADEZEIT_MS)
    _warten(page)
    frame, felder = _auf_formular_warten(page, knopf_reicht=True)
    if len(felder) < 3:  # Anzeige ohne Formular: einmal auf „Bewerben“
        ziel = page.evaluate(formular_js.BEWERBEN_KNOPF)
        if ziel:
            if ziel == "#klick":
                page.locator("[data-cvpipe-bewerben]").first.click()
            else:
                page.goto(ziel, wait_until="domcontentloaded", timeout=LADEZEIT_MS)
            _warten(page)
            frame, felder = _auf_formular_warten(page, knopf_reicht=False)
    return {"url": page.url, "felder": felder, "hindernis": hindernis(page), "frame": frame}


def hindernis(page: Any) -> str:
    gefunden = ""
    for f in page.frames:
        try:
            gefunden = gefunden or f.evaluate(formular_js.HINDERNIS)
        except Exception:  # noqa: BLE001
            pass
    return gefunden


def _ein_feld(frame: Any, f: Dict[str, Any], dateien_: Dict[str, Path]) -> bool:
    loc = frame.locator(f'[data-cvpipe="{f["id"]}"]')
    art, wert = f["art"], f["wert"]
    if art == "datei":
        loc.first.set_input_files(str(dateien_[f["datei"]]))
        return True
    if not wert:
        return False
    if art == "knopf":
        knoepfe = frame.locator(f'[data-cvpipe-knopf="{f["id"]}"]')
        optionen = [knoepfe.nth(i).get_attribute("data-cvpipe-option") or "" for i in range(knoepfe.count())]
        o = passende_option(wert, optionen)
        if o is None:
            return False
        knoepfe.nth(optionen.index(o)).click()
        return True
    if art == "haken":
        loc.first.set_checked(wahr(wert), force=True)
        return True
    if art in ("eins", "mehrere") and loc.first.evaluate("el => el.tagName") != "SELECT":
        gewuenscht = [w for w in wert.split("|") if w.strip()] if art == "mehrere" else [wert]
        optionen = [loc.nth(i).get_attribute("data-cvpipe-option") or "" for i in range(loc.count())]
        treffer = False
        for w in gewuenscht:
            o = passende_option(w, optionen)
            if o is not None:
                loc.nth(optionen.index(o)).check(force=True)
                treffer = True
        return treffer
    if art in ("liste", "mehrere"):
        gewuenscht = [w for w in wert.split("|") if w.strip()]
        gewaehlt = [o for o in (passende_option(w, f.get("optionen") or []) for w in gewuenscht) if o]
        if not gewaehlt:
            return False
        loc.first.select_option(label=gewaehlt if art == "mehrere" else gewaehlt[0])
        return True
    if art == "suche":
        loc.first.click()
        loc.first.fill(wert)
        frame.page.wait_for_timeout(700)
        optionen = frame.get_by_role("option")
        genau = optionen.filter(has_text=re.compile(rf"^\s*{re.escape(wert)}\s*$", re.I))  # „Male“ steckt auch in „Female“
        for option in (genau.first, optionen.filter(has_text=re.compile(re.escape(wert[:30]), re.I)).first):
            if option.count():
                option.click()
                return True
        # Nie „Enter“: in einem Formular schickt Enter es ab (so ging eine Bewerbung ungewollt raus).
        return False
    loc.first.fill(wert)
    return True


def _versuchen(frame: Any, f: Dict[str, Any], dateien_: Dict[str, Path]) -> bool:
    try:
        return _ein_feld(frame, f, dateien_)
    except Exception:  # noqa: BLE001 – ein störrisches Feld stoppt nicht das ganze Formular
        return False


def _fuellen(bid: str, werte: List[Dict[str, Any]], dateien_: Dict[str, Path],
             ablage: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    eintrag = (_ZUSTAND["seiten"] if ablage is None else ablage).get(bid)
    if not eintrag or eintrag["page"].is_closed():
        raise ValueError("Das Formular wurde inzwischen geschlossen.")
    frame = eintrag["frame"]
    marken, pruefen, ausgefuellt = [], [], 0
    for f in werte:
        ok = _versuchen(frame, f, dateien_)
        gut = ok and f["sicher"]
        if not ok and f.get("ersatz"):
            ok = _versuchen(frame, {**f, "wert": f["ersatz"]}, dateien_)
        ausgefuellt += int(ok)
        marken.append([f["id"], "ok" if gut else "pruefen"])
        if not gut:
            pruefen.append(f.get("label") or f["art"])
    try:
        frame.evaluate(formular_js.MARKIEREN, marken)
    except Exception:  # noqa: BLE001
        pass
    return {"ausgefuellt": ausgefuellt, "pruefen": pruefen}


def _schliessen(bid: str) -> None:
    eintrag = _ZUSTAND["seiten"].pop(bid, None)
    if eintrag and not eintrag["page"].is_closed():
        eintrag["page"].close()


def _offen(bid: str) -> bool:
    eintrag = _ZUSTAND["seiten"].get(bid)
    return bool(eintrag) and not eintrag["page"].is_closed()


# ------------------------------------------------------------------ öffentlich

def _stand_speichern(bid: str, stand: Dict[str, Any]) -> Dict[str, Any]:
    stand = {**stand, "zeit": datetime.now().isoformat(timespec="seconds")}
    pipeline._meta_speichern(pipeline.ordner(bid), {**pipeline.meta(bid), "formular_stand": stand})
    return stand


def ohne_formular(bid: str, alt: Dict[str, Any], neu: Dict[str, Any]) -> Dict[str, Any]:
    """Versuch ohne gefundenes Formular. War es schon einmal ausgefüllt, bleibt dieser Stand gespeichert (sonst fällt die
    Bewerbung aus „Formular ausgefüllt“), der Bewerber bekommt nur den Hinweis."""
    if alt.get("status") == "bereit" and alt.get("werte"):
        return {**alt, **neu}
    return _stand_speichern(bid, {**alt, **neu})


def ausfuellen(bid: str, fp: Fortschritt = lambda _: None, speicher: bool = False) -> Dict[str, Any]:
    """Formular öffnen und ausfüllen. speicher=True nimmt Claudes frühere Antworten, solange das Formular gleich ist."""
    m = pipeline.meta(bid)
    url = ziel_url(m)
    if not url:
        raise ValueError("Zu dieser Bewerbung gibt es keinen Link zur Anzeige oder zum Formular.")
    if _host(url).endswith("linkedin.com"):
        raise ValueError("LinkedIn-Bewerbungen füllt das Tool nicht aus. Bitte direkt auf LinkedIn bewerben.")
    vorhanden = dateien(bid)
    if "lebenslauf" not in vorhanden:
        raise ValueError("Der Lebenslauf als PDF fehlt. Bitte zuerst die Bewerbung fertig erstellen.")
    fp("Formular wird im Hintergrund geöffnet …")
    lage = _im_browser(_oeffnen, bid, url)
    basis = {"url": lage["url"], "felder": len(lage["felder"])}
    if lage["hindernis"] in ("login", "pruefung"):
        text = {"pruefung": "Die Seite verlangt erst eine Prüfung, dass hier ein Mensch ist. Öffne das Formular, löse sie im Fenster und klick dann „Im Fenster ausfüllen“.",
                "login": "Das Portal verlangt eine Anmeldung. Öffne das Formular, melde dich im Fenster an und klick dann „Im Fenster ausfüllen“."}
        return ohne_formular(bid, m.get("formular_stand") or {},
                             {**basis, "status": lage["hindernis"], "hinweis": text[lage["hindernis"]]})
    if not lage["felder"]:
        return ohne_formular(bid, m.get("formular_stand") or {},
                             {**basis, "status": "kein_formular",
                              "hinweis": "Auf der Seite war kein Bewerbungsformular zu finden."})
    m, vorhanden = mit_anschreiben(bid, m, lage["felder"], vorhanden, fp)
    werte, antwort = _zuordnen(bid, m, lage, vorhanden, speicher, fp)
    fp("Felder werden ausgefüllt …")
    ergebnis = _im_browser(_fuellen, bid, werte, vorhanden)
    _im_browser(_schliessen, bid)  # angesehen wird im eigenen Fenster, das füllt aus den gemerkten Antworten
    hinweise = [str(antwort.get("hinweis") or ""),
                "Vor dem Absenden fragt die Seite nach einer Prüfung (CAPTCHA)." if lage["hindernis"] == "captcha" else ""]
    return _stand_speichern(bid, {**basis, **ergebnis, "status": "bereit", "hinweis": " ".join(h for h in hinweise if h),
                                  "claude_hinweis": str(antwort.get("hinweis") or ""), "werte": _merken(werte),
                                  "gelernt": sum(1 for w in werte if w.get("gelernt"))})


def mit_anschreiben(bid: str, m: Dict[str, Any], felder: List[Dict[str, Any]], vorhanden: Dict[str, Path],
                    fp: Fortschritt) -> Tuple[Dict[str, Any], Dict[str, Path]]:
    """Bietet das Formular ein Anschreiben an und fehlt es noch, wird es jetzt geschrieben (Meta und Dateien neu)."""
    if formular_anschreiben.sicherstellen(bid, felder, vorhanden, fp):
        return pipeline.meta(bid), dateien(bid)
    return m, vorhanden


def _zuordnen(bid: str, m: Dict[str, Any], lage: Dict[str, Any], vorhanden: Dict[str, Path], speicher: bool,
              fp: Fortschritt) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Werte für die Felder: aus dem Speicher dieses Formulars oder neu von Claude, danach geprüfte Antworten
    aus früheren Formularen darüberlegen (die werden grün)."""
    alt = m.get("formular_stand") or {}
    felder, firma = lage["felder"], str(m.get("firma") or "")
    gedaechtnis, ort = formular_gedaechtnis.laden(), gebiet(bid)
    werte = aus_speicher(alt.get("werte") or [], felder) if speicher else None
    werte = [w for w in werte or [] if not w.get("datei") or w["datei"] in vorhanden] or None
    antwort: Dict[str, Any] = {"hinweis": alt.get("claude_hinweis", "")}
    if werte is None:
        fp(f"{len(felder)} Felder gefunden, Claude ordnet zu …")
        bekannt = formular_gedaechtnis.passende(felder, firma, gedaechtnis, ort)
        daten = {**bewerbungsdaten(bid, vorhanden),
                 "bestaetigte_antworten": {f["label"]: bekannt[f["id"]] for f in felder if f["id"] in bekannt},
                 "fruehere_antworten": formular_gedaechtnis.fruehere(gedaechtnis, ort)}
        antwort = llm.aufrufen(prompts_formular.prompt(formular_anschreiben.ausfuehrlich_markieren(felder), daten, lage["url"]),
                               prompts_formular.SCHEMA, prompts_formular.SYSTEM, db.modell("formular"), schritt="formular")
        werte = zuordnung(antwort.get("felder") or [], felder, vorhanden)
    werte = formular_anschreiben.zuordnen(werte, felder, vorhanden, formular_anschreiben.brief(pipeline.ordner(bid), m))
    werte = formular_anschreiben.lebenslauf_sichern(werte, felder, vorhanden)
    werte = freitext_auffuellen(werte, _anschreiben_text(pipeline.ordner(bid), m))  # auch für ältere gemerkte Antworten
    return formular_gedaechtnis.anwenden(werte, felder, firma, gedaechtnis, ort), antwort


def stand(bid: str) -> Dict[str, Any]:
    s = {k: v for k, v in (pipeline.meta(bid).get("formular_stand") or {}).items() if k != "werte"}
    if s:
        from . import formular_fenster  # noqa: PLC0415 – gegenseitiger Import
        s["offen"] = formular_fenster.offen(bid)
    return s
