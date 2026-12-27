"""Vorbereiten: führt die automatischen Schritte des Ablaufs je Firma aus (Ansprechpartner finden, Person
recherchieren, LinkedIn-Notiz entwerfen, Bewerbung erstellen), bis bei jeder Firma
nur noch Handgriffe übrig sind (abschicken, Antwort bearbeiten). Abgeschickt wird hier nichts.
Die Warteschlange bereitet jede Firma direkt nach ihrer Stelle vor (firma_vorbereiten). Was danach offen bleibt
(Limit, abgelaufene Frist), holt automatisch_starten nach, sobald die Übersicht geladen wird.
Sind beide Kontingente erschöpft, starten keine weiteren Schritte; ein Fehler bei einer Firma betrifft nur diese Firma."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import ablauf, bewertung, db, initiativ_ablauf, kaltmail, kontakte, llm, mailweg, pipeline, topfirmen, treffer, vorbereitung_pause

Fortschritt = Callable[[str], None]
LAEUFT = threading.Event()
MAX_SCHRITTE_JE_FIRMA = 12
_SPERRE = threading.Lock()
_DOKUMENTE = threading.Lock()
_AKTIV: Dict[str, Dict[str, str]] = {}
PAUSE_NACH_LIMIT = 20 * 60  # so lange startet nach einem Limit nichts von selbst
_ANGEHALTEN_BIS: Dict[str, Any] = {"zeit": 0.0, "grund": ""}
OHNE_KI = {"email_finden", "ersatz_finden"}  # laufen auch, wenn Claude an der Grenze oder am Limit ist


def aktiv() -> List[Dict[str, str]]:
    with _SPERRE:
        return list(_AKTIV.values())


def _kontaktiert(firma: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [k for k in firma.get("kontakte") or [] if k.get("status") in ablauf.KONTAKTIERT]


def _website(e: Dict[str, Any], firma: Dict[str, Any]) -> str:
    if e.get("treffer_id"):
        try:
            return treffer.finden(e["treffer_id"]).get("url") or ""
        except KeyError:
            pass
    return firma.get("website") or ""


def _bewerbung(e: Dict[str, Any], fp: Fortschritt) -> str:
    firma = kontakte.laden().get(e["id"]) or {}
    if e["weg"] == "initiativ":
        website = _website(e, firma)
        if not website:
            raise ValueError("Für die Initiativbewerbung fehlt die Website der Firma.")
        ausser = tuple(k["id"] for k in _kontaktiert(firma))  # wer schon kontaktiert wurde, bekommt nicht auch die Bewerbung
        bid, hinweis = initiativ_ablauf.ablauf(e["name"], website, fp, verfuegbarkeit=e.get("verfuegbarkeit", ""), ausser=ausser)
        fp(hinweis)
        return bid
    if not e.get("treffer_id"):
        raise ValueError("Für die Bewerbung fehlt die Stelle. Bitte über die Stellensuche oder die Warteschlange anlegen.")
    paar = next(((e["id"], k["id"]) for k in _kontaktiert(firma)), None)
    return bewertung.bewerbung_erstellen(e["treffer_id"], fp, kontakt=paar)


def ausfuehren(e: Dict[str, Any], s: Dict[str, Any], fp: Fortschritt) -> None:
    fid, kid, art = e["id"], s.get("kontakt", ""), s["art"]
    if art in ("kontakte_finden", "kontakte_ergaenzen"):
        kontakte.recherchieren(e["name"], fp, treffer_id=e.get("treffer_id") or None)
    elif art == "person_recherchieren":
        kaltmail.recherchieren(fid, kid, fp)
    elif art == "linkedin_entwerfen":
        kontakte.nachrichten(fid, kid, fp)
    elif art == "nachfassen_entwerfen":
        kaltmail.nachfassen_entwerfen(fid, kid, fp)
    elif art == "email_finden":
        mailweg.email_finden(fid, kid, fp)
    elif art == "ersatz_finden":
        mailweg.ersatz_finden(fid, fp)
    elif art == "kaltmail_entwerfen":
        mailweg.kaltmail_schreiben(e, kid, fp)
    elif art == "bewerbung_erstellen":
        bid = _bewerbung(e, fp)
        ablauf._aendern(fid, lambda x: {**x, "bewerbung_id": bid})
    else:
        raise ValueError(f"Schritt „{art}“ geht nicht automatisch.")


def _naechster(fid: str) -> Optional[Tuple[Dict[str, Any], Dict[str, Any]]]:
    e = ablauf.laden()["firmen"].get(fid)
    if not e:
        return None
    r = ablauf.bewerten(e, kontakte.laden(), ablauf.cfg(), datetime.now())
    s = next((s for s in r["schritte"] if s["auto"]), None) if r["zustand"] == "aktiv" else None
    return (e, s) if s else None


def _halbe_bewerbung_wegraeumen(ex: llm.LimitErreicht, fp: Fortschritt) -> None:
    """Limit mitten im Lebenslauf: die halbe Bewerbung kommt in den Papierkorb, der Schritt läuft beim nächsten Mal
    von vorn. Ist der Lebenslauf fertig, bleibt sie (nur das Anschreiben fehlt)."""
    if not ex.bewerbung or ex.cv_fertig:
        return
    try:
        pipeline.loeschen(ex.bewerbung)
        fp(f"Halbe Bewerbung {ex.bewerbung} in den Papierkorb, kommt beim nächsten Mal neu.")
    except (FileNotFoundError, OSError):
        pass  # schon weg


def _ueber_grenze() -> str:
    """Hat das Claude-Abo die eingestellte Grenze (ablauf.ki_grenze, Prozent) erreicht? Dann bleibt der Rest des
    Kontingents für die Arbeit am Tool. Pausiert bis zum Reset des Fensters. Gibt den Grund zurück, sonst leer."""
    grenze = int(db.einstellung("ablauf.ki_grenze")) / 100
    a = llm.auslastung()
    for fenster, name in (("five_hour", "5-Stunden-Fenster"), ("seven_day", "Wochenlimit")):
        if grenze < 1 and a.get(fenster, 0) >= grenze and a.get(f"{fenster}_reset", 0) > time.time():
            _ANGEHALTEN_BIS["zeit"] = max(_ANGEHALTEN_BIS["zeit"], a[f"{fenster}_reset"])
            _ANGEHALTEN_BIS["grund"] = f"Claude bei {round(a[fenster] * 100)} % ({name}), Grenze {round(grenze * 100)} %"
            return _ANGEHALTEN_BIS["grund"]
    return ""


def _ki_gesperrt() -> str:
    """Grund, warum gerade keine KI-Schritte laufen (Grenze oder Limit mit Pause), sonst leer."""
    if time.time() < _ANGEHALTEN_BIS["zeit"]:
        return _ANGEHALTEN_BIS["grund"] or "KI-Limit erreicht"
    return _ueber_grenze()


def status() -> Dict[str, Any]:
    """Für Heute: ob die KI-Schritte gerade pausieren und bis wann, und ob der Bewerber die Vorbereitung pausiert hat."""
    grund = _ki_gesperrt()
    bis = datetime.fromtimestamp(_ANGEHALTEN_BIS["zeit"]).isoformat(timespec="minutes") if grund else None
    pause = vorbereitung_pause.stand()
    return {"laeuft": LAEUFT.is_set(), "ki_pause": grund, "ki_bis": bis,
            "pausiert": pause["pause"], "pausiert_seit": pause["seit"]}


def _reservieren(fid: str) -> bool:
    """Jede Firma bereitet nur ein Arbeiter zur selben Zeit vor (Warteschlange und Nachholen laufen nebeneinander)."""
    name = (ablauf.laden()["firmen"].get(fid) or {}).get("name", fid)
    with _SPERRE:
        if fid in _AKTIV:
            return False
        _AKTIV[fid] = {"id": fid, "name": name, "text": "Startet …"}
        return True


def firma_vorbereiten(fid: str, fp: Fortschritt, stopp: threading.Event) -> Dict[str, Any]:
    """Alle automatischen Schritte einer Firma nacheinander. Bei einem Limit wird stopp gesetzt."""
    if not _reservieren(fid):
        return {"erledigt": 0, "fehler": 0, "angehalten": ""}
    return _firma_vorbereiten(fid, fp, stopp)


def _firma_vorbereiten(fid: str, fp: Fortschritt, stopp: threading.Event) -> Dict[str, Any]:
    ergebnis = {"erledigt": 0, "fehler": 0, "angehalten": ""}

    def melden(text: str) -> None:
        with _SPERRE:
            _AKTIV[fid] = {"id": fid, "name": e["name"], "text": text.strip()}
        fp(f"{e['name']}: {text.strip()}")

    try:
        for _ in range(MAX_SCHRITTE_JE_FIRMA):
            if stopp.is_set():
                break
            paar = _naechster(fid)
            if not paar:
                break
            e, s = paar
            grund = "" if s["art"] in OHNE_KI else _ki_gesperrt()
            if grund:  # nur diese Firma ruht; Schritte ohne KI bei anderen Firmen laufen weiter
                ergebnis["angehalten"] = grund
                break
            try:
                # Dokumenterstellung nutzt u. a. die gemeinsame lokale Word-Instanz.
                dokument = s["art"] == "bewerbung_erstellen"
                if dokument and _DOKUMENTE.locked():
                    melden("Wartet auf Dokumenterstellung …")
                with _DOKUMENTE if dokument else nullcontext():
                    if stopp.is_set():
                        break
                    if dokument and _naechster(fid) != paar:
                        # Während der Wartezeit kann die Firma pausiert oder erledigt worden sein.
                        continue
                    melden(s["text"])
                    ausfuehren(e, s, melden)
            except llm.LimitErreicht as ex:
                _halbe_bewerbung_wegraeumen(ex, fp)
                _ANGEHALTEN_BIS["zeit"] = time.time() + PAUSE_NACH_LIMIT
                _ANGEHALTEN_BIS["grund"] = str(ex)
                stopp.set()
                ergebnis["angehalten"] = str(ex)
                break
            except Exception as ex:  # noqa: BLE001 – andere Firmen laufen weiter
                ablauf._aendern(fid, lambda x: {**x, "fehler": f"{s['text']}: {str(ex)[:240]}"})
                ergebnis["fehler"] += 1
                melden(f"Fehler: {str(ex)[:160]}")
                break
            ablauf._aendern(fid, lambda x: {**x, "fehler": ""})
            ergebnis["erledigt"] += 1
    finally:
        with _SPERRE:
            _AKTIV.pop(fid, None)
    return ergebnis


def vorbereiten(fp: Fortschritt = lambda _: None, nur: Optional[str] = None, ohne_fehler: bool = False) -> Dict[str, Any]:
    """Bereitet bis zu `ablauf.parallel_firmen` Firmen gleichzeitig vor, je Firma Schritt für Schritt.
    ohne_fehler: Firmen mit einem Fehler bleiben liegen (beim Nachholen, damit nichts endlos wiederholt wird)."""
    with _SPERRE:
        if LAEUFT.is_set():
            raise ValueError("Es wird schon vorbereitet.")
        LAEUFT.set()
    zaehler: Dict[str, Any] = {"erledigt": 0, "fehler": 0, "angehalten": ""}
    stopp = threading.Event()
    try:
        firmen = ablauf.laden()["firmen"]
        ids = [nur] if nur else [fid for fid, e in firmen.items() if not (ohne_fehler and e.get("fehler"))]
        zuerst, top = set(mailweg.nur() or []), topfirmen.alle_schluessel()  # Testfirmen des Mail-Wegs, dann Topfirmen
        ids.sort(key=lambda fid: (fid not in zuerst, topfirmen.schluessel(firmen[fid]["name"]) not in top))
        parallel_firmen = int((db.config().get("ablauf") or {}).get("parallel_firmen", 2))
        with vorbereitung_pause.beobachtet(stopp), ThreadPoolExecutor(max_workers=max(1, parallel_firmen)) as pool:
            for r in pool.map(lambda fid: firma_vorbereiten(fid, fp, stopp), ids):
                zaehler["erledigt"] += r["erledigt"]
                zaehler["fehler"] += r["fehler"]
                zaehler["angehalten"] = zaehler["angehalten"] or r["angehalten"]
    finally:
        LAEUFT.clear()
    if not zaehler["angehalten"] and vorbereitung_pause.hat_angehalten(stopp):
        zaehler["angehalten"] = vorbereitung_pause.GRUND
        fp(f"Vorbereitung pausiert: {zaehler['erledigt']} Schritte erledigt. Geht weiter, sobald du die Pause ausschaltest.")
    elif zaehler["angehalten"]:
        fp(f"Angehalten: {zaehler['angehalten']}. Geht von selbst weiter, sobald die KI wieder verfügbar ist.")
    else:
        fp(f"Fertig: {zaehler['erledigt']} Schritte erledigt, {zaehler['fehler']} Fehler.")
    return zaehler


def automatisch_starten(starten: Callable[[Callable[[Fortschritt], Any], str], str], ohne_ki_offen: bool = False) -> bool:
    """Startet das Nachholen im Hintergrund, wenn nichts läuft. Pausiert die KI, nur wenn Schritte ohne KI offen sind
    (Hunter-Suche); die KI-Schritte bleiben dann bis zum Reset liegen. Bei pausierter Vorbereitung startet nichts."""
    if vorbereitung_pause.pausiert():
        return False
    with _SPERRE:
        if LAEUFT.is_set():
            return False
    if _ki_gesperrt() and not ohne_ki_offen:
        return False
    try:
        starten(lambda fp: vorbereiten(fp, ohne_fehler=True), "vorbereiten")
    except ValueError:
        return False  # gerade eben von anderer Stelle gestartet
    return True
