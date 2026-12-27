"""Formular in einem normalen Chromium-Fenster ansehen und abschicken.

Das Vorausfüllen im Hintergrund (formular.ausfuellen) merkt sich Claudes Antworten in der Bewerbung. Beim Öffnen lädt
ein eigenes, sichtbares Chromium (Profil in suche/browser_fenster/, Anmeldungen bleiben dort) die Seite und füllt sie
aus diesen Antworten, ohne neuen KI-Aufruf, solange das Formular gleich ist. Der Bewerber arbeitet im Fenster wie in
jedem Browser: scharf, flüssig, CAPTCHAs und Anmeldungen gehen normal. Klickt er nach einer Anmeldung noch einmal auf
„Im Fenster ausfüllen“, wird das Formular gefüllt, das dann im Fenster steht. Abgeschickt wird nie vom Tool.

Damit sich das Tool auch Antworten merkt, die erst im Fenster geändert wurden, liest es alle paar Sekunden den Stand
der Felder (Endstand). Beim Markieren als abgeschickt wird der zur geprüften Antwort für künftige Formulare."""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List

from . import db, formular, formular_gedaechtnis, formular_js, pipeline
from .formular import _im_browser

Fortschritt = Callable[[str], None]
GROESSE = (1280, 900)
TAKT_S = 3.0            # so oft wird der Stand der Felder im Fenster gelesen
_FENSTER: Dict[str, Any] = {"ctx": None, "seiten": {}, "waechter": None}


# ------------------------------------------------------------------ nur im Formular-Thread

def _kontext() -> Any:
    ctx = _FENSTER["ctx"]
    if ctx is not None:
        return ctx
    ordner = db.ROOT / "suche" / "browser_fenster"
    ordner.mkdir(parents=True, exist_ok=True)
    ctx = formular.pw().chromium.launch_persistent_context(
        str(ordner), channel="chromium", headless=False, no_viewport=True, accept_downloads=False, locale="de-DE",
        args=[*formular.TARNUNG["args"], f"--window-size={GROESSE[0]},{GROESSE[1]}"],
        ignore_default_args=formular.TARNUNG["ignore_default_args"])

    def weg(*_: Any) -> None:  # Fenster vom Bewerber geschlossen (kommt evtl. erst, wenn schon ein neues offen ist)
        if _FENSTER["ctx"] is ctx:
            _FENSTER["ctx"], _FENSTER["seiten"] = None, {}
    ctx.on("close", weg)
    _FENSTER["ctx"] = ctx
    return ctx


def _offen(bid: str) -> bool:
    e = _FENSTER["seiten"].get(bid)
    return bool(e) and not e["page"].is_closed()


def _laden(bid: str, url: str) -> Dict[str, Any]:
    """Neuer Tab im Fenster (der alte Tab dieser Bewerbung geht zu) und das Formular darauf finden."""
    alt = _FENSTER["seiten"].pop(bid, None)
    if alt and not alt["page"].is_closed():
        alt["page"].close()
    ctx = _kontext()
    leer = [p for p in ctx.pages if p.url in ("about:blank", "") and not any(e["page"] is p for e in _FENSTER["seiten"].values())]
    page = leer[0] if leer else ctx.new_page()
    page.bring_to_front()
    lage = formular.formular_laden(page, url)
    _FENSTER["seiten"][bid] = {"page": page, "frame": lage.pop("frame"), "felder": lage["felder"], "endstand": []}
    return lage


def _neu_lesen(bid: str) -> Dict[str, Any]:
    """Das Formular, das jetzt im Tab steht (z. B. nach der Anmeldung), neu auslesen."""
    e = _FENSTER["seiten"][bid]
    page = e["page"]
    page.bring_to_front()
    frame, felder = formular._bestes_frame(page)
    e.update(frame=frame, felder=felder)
    return {"url": page.url, "felder": felder, "hindernis": formular.hindernis(page)}


def _lebt() -> bool:
    """Ist das Fenster noch da? Schließt der Bewerber Chrome, erfährt Playwright das erst bei der nächsten Anfrage."""
    ctx = _FENSTER["ctx"]
    if ctx is None:
        return False
    try:
        ctx.cookies()
    except Exception:  # noqa: BLE001 – geschlossen oder abgestürzt
        return False
    return True


def _anzeigen(bid: str, url: str) -> Dict[str, Any]:
    """Offenes Formular neu lesen oder in neuem Tab laden. Ist das Fenster inzwischen zu, einmal neu starten."""
    for versuch in range(2):
        try:
            return _neu_lesen(bid) if _offen(bid) else _laden(bid, url)
        except Exception:  # noqa: BLE001 – nur wenn das Fenster weg ist, sonst weitergeben
            if versuch or _lebt():
                raise
            _FENSTER["ctx"], _FENSTER["seiten"] = None, {}
    raise RuntimeError("unerreichbar")


def _vorne(bid: str) -> None:
    if _offen(bid):
        _FENSTER["seiten"][bid]["page"].bring_to_front()


def _endstand_lesen(bid: str) -> List[Dict[str, Any]]:
    """Werte der Formularfelder, wie sie gerade im Fenster stehen (leer, wenn das Formular weg ist)."""
    e = _FENSTER["seiten"].get(bid)
    if not e or e["page"].is_closed() or not e.get("felder"):
        return []
    try:
        werte = e["frame"].evaluate(formular_js.WERTE)
    except Exception:  # noqa: BLE001 – Formular schon abgeschickt oder Seite lädt
        return []
    if werte:
        e["endstand"] = [{"label": f["label"], "art": f["art"], "wert": werte[f["id"]]}
                         for f in e["felder"] if f["id"] in werte]
    return list(e["endstand"])


def _alle_endstaende() -> Dict[str, List[Dict[str, Any]]]:
    return {bid: _endstand_lesen(bid) for bid in list(_FENSTER["seiten"])}


# ------------------------------------------------------------------ Endstand im Blick behalten

def _endstand_sichern(bid: str, felder: List[Dict[str, Any]]) -> None:
    """Stand der Felder in der Bewerbung ablegen, wenn er dort noch nicht so steht."""
    try:
        stand = pipeline.meta(bid).get("formular_stand") or {}
        if felder and felder != stand.get("endstand"):
            formular._stand_speichern(bid, {**stand, "endstand": felder})
    except (FileNotFoundError, OSError):
        pass  # Bewerbung inzwischen gelöscht


def _waechter() -> None:
    """Liest regelmäßig den Stand der Felder und sichert Änderungen in der Bewerbung (übersteht Abschicken und Neustart)."""
    while _FENSTER["ctx"] is not None:
        time.sleep(TAKT_S)
        try:
            staende = _im_browser(_alle_endstaende)
        except Exception:  # noqa: BLE001 – Browser gerade beschäftigt oder zu
            continue
        for bid, felder in staende.items():
            _endstand_sichern(bid, felder)


def _waechter_starten() -> None:
    t = _FENSTER["waechter"]
    if t is None or not t.is_alive():
        _FENSTER["waechter"] = threading.Thread(target=_waechter, name="formular-fenster", daemon=True)
        _FENSTER["waechter"].start()


# ------------------------------------------------------------------ öffentlich

def offen(bid: str) -> bool:
    return _FENSTER["ctx"] is not None and _im_browser(_offen, bid)


def oeffnen(bid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    """Formular im Fenster zeigen und ausfüllen. Ist es schon offen, wird das ausgefüllt, was jetzt im Tab steht
    (nach Anmeldung oder Prüfung). Antworten kommen aus dem Speicher, nur bei geändertem Formular fragt es Claude."""
    m = pipeline.meta(bid)
    url = formular.ziel_url(m)
    if not url:
        raise ValueError("Zu dieser Bewerbung gibt es keinen Link zur Anzeige oder zum Formular.")
    vorhanden = formular.dateien(bid)
    if "lebenslauf" not in vorhanden:
        raise ValueError("Der Lebenslauf als PDF fehlt. Bitte zuerst die Bewerbung fertig erstellen.")
    fp("Formular wird im Fenster geöffnet …")
    lage = _im_browser(_anzeigen, bid, url)
    _waechter_starten()
    basis = {"url": lage["url"], "felder": len(lage["felder"])}
    if not lage["felder"]:
        hinweis = {"login": "Bitte im Fenster anmelden und dann „Im Fenster ausfüllen“ klicken.",
                   "pruefung": "Bitte im Fenster die Prüfung lösen und dann „Im Fenster ausfüllen“ klicken."}.get(
            lage["hindernis"], "Im Fenster war kein Formular zu finden. Klick dich zum Formular und dann „Im Fenster ausfüllen“.")
        return formular.ohne_formular(bid, m.get("formular_stand") or {},
                                      {**basis, "status": lage["hindernis"] or "kein_formular", "hinweis": hinweis})
    m, vorhanden = formular.mit_anschreiben(bid, m, lage["felder"], vorhanden, fp)
    werte, antwort = formular._zuordnen(bid, m, lage, vorhanden, True, fp)
    fp("Felder werden ausgefüllt …")
    ergebnis = _im_browser(formular._fuellen, bid, werte, vorhanden, _FENSTER["seiten"])
    _im_browser(_vorne, bid)
    hinweise = [str(antwort.get("hinweis") or ""),
                "Vor dem Absenden fragt die Seite nach einer Prüfung (CAPTCHA), die löst du im Fenster." if lage["hindernis"] == "captcha" else ""]
    return formular._stand_speichern(bid, {**basis, **ergebnis, "status": "bereit", "hinweis": " ".join(h for h in hinweise if h),
                                           "claude_hinweis": str(antwort.get("hinweis") or ""), "werte": formular._merken(werte),
                                           "gelernt": sum(1 for w in werte if w.get("gelernt"))})


def lernen(bid: str) -> int:
    """Beim Markieren als abgeschickt: was zuletzt im Fenster stand, gilt künftig als geprüfte Antwort. Nur wenn im
    Fenster gearbeitet wurde, sonst wären es ungeprüfte Vorschläge."""
    m = pipeline.meta(bid)
    felder = list((_FENSTER["seiten"].get(bid) or {}).get("endstand") or []) or (m.get("formular_stand") or {}).get("endstand") or []
    return formular_gedaechtnis.lernen(felder, str(m.get("firma") or ""), formular.gebiet(bid)) if felder else 0
