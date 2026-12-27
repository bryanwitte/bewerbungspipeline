"""Warteschlange für Stellenlinks: einfügen (Oberfläche oder Datei), parallel abarbeiten.

Je Link legt die Pipeline eine Bewerbung an. Passt ein schon fertiger Lebenslauf aus einer früheren Bewerbung,
wird er übernommen (Abgleich mit dem günstigen Modell), sonst entsteht ein neuer. Ein Anschreiben nur, wenn die
Anzeige eins verlangt. Abgeschickt wird hier nichts.

Links können auch von außen kommen: Jede Zeile in warteschlange.txt im Projektordner mit einer URL wird beim nächsten
Laden übernommen (danach ist die Datei leer). So kann z. B. ein Chat mit Claude eine Longlist direkt einreihen.
Format je Zeile: URL, optional dahinter „# Notiz“. Steht in der Notiz „verfügbar ab Februar 2027 für 6 Monate“,
nennt das Anschreiben dieser Bewerbung genau diesen Zeitraum statt dem aus dem Suchprofil.
Initiativbewerbungen: „initiativ: Firmenname https://website # Notiz“. Dann läuft initiativ_ablauf (Steckbrief,
Formular oder Ansprechpartner, Bewerbung mit Anschreiben, Mail-Entwurf mit Mappe)."""
from __future__ import annotations

import json
import re
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from typing import Any, Callable, Dict, List
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from . import ablauf, ablauf_lauf, db, initiativ_ablauf, llm, pipeline, suchprofil, vorbereitung_pause

SPERRE = threading.Lock()
LAEUFT = threading.Event()
STATUS = ("wartet", "laeuft", "fertig", "fehler")
URL_RE = re.compile(r"https?://[^\s<>\"']+")
INITIATIV = re.compile(r"^\s*initiativ\b\s*:?\s*(.*?)\s*$", re.IGNORECASE)
VERFUEGBAR = re.compile(r"verfügbar\s+(ab\s[^;|#]+|(?:Winter|Frühjahr|Frühling|Sommer|Herbst)\s+20\d{2})", re.IGNORECASE)
TRACKING = re.compile(r"^(utm_|ref$|refid$|trk|source$|src$|gh_src$|lever-origin$|fbclid$|gclid$)", re.IGNORECASE)


def verfuegbarkeit_aus_notiz(notiz: str) -> str:
    """„…, verfügbar ab Juni 2027 für 3 Monate; …“ → „ab Juni 2027 für 3 Monate“ (sonst leer)."""
    m = VERFUEGBAR.search(notiz or "")
    return m.group(1).strip().rstrip(".,") if m else ""


def _pfad():
    return suchprofil.SUCHE / "warteschlange.json"


def eingang():
    return db.ROOT / "warteschlange.txt"


def normal(url: str) -> str:
    """Für den Doppelt-Check: ohne Tracking-Parameter, ohne Schrägstrich am Ende, Host klein."""
    t = urlsplit(url.strip().rstrip(").,;"))
    q = urlencode([(k, v) for k, v in parse_qsl(t.query) if not TRACKING.match(k)])
    return urlunsplit((t.scheme.lower(), t.netloc.lower().removeprefix("www."), t.path.rstrip("/"), q, ""))


def _lesen() -> Dict[str, Any]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {"eintraege": []}


def _schreiben(d: Dict[str, Any]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _bekannt(d: Dict[str, Any]) -> Dict[str, str]:
    """Normalisierte URL → wo sie schon vorkommt (Bewerbung oder Warteschlange)."""
    out = {normal(e["url"]): "warteschlange" for e in d["eintraege"]}
    if db.BEWERBUNGEN.exists():
        for o in db.BEWERBUNGEN.iterdir():
            mp = o / "meta.json"
            if not o.name.startswith("_") and mp.exists():
                try:
                    q = json.loads(mp.read_text(encoding="utf-8")).get("quelle")
                except ValueError:
                    continue
                if q:
                    out[normal(q)] = o.name
    return out


def _einfuegen(d: Dict[str, Any], text: str, quelle: str) -> Dict[str, Any]:
    bekannt = _bekannt(d)
    neu, doppelt = 0, []
    for zeile in text.splitlines():
        url = URL_RE.search(zeile)
        if not url:
            continue
        u = url.group(0).rstrip(").,;")
        notiz = zeile.split("#", 1)[1].strip() if "#" in zeile[url.end():] else ""
        initiativ = INITIATIV.match(zeile[:url.start()])
        firma = (initiativ.group(1).strip() or initiativ_ablauf.name_aus_url(u)) if initiativ else ""
        n = normal(u)
        if n in bekannt:
            doppelt.append({"url": u, "wo": bekannt[n]})
            continue
        bekannt[n] = "warteschlange"
        jetzt = datetime.now()
        d["eintraege"].append({"id": f"w{jetzt:%m%d%H%M%S}{len(d['eintraege']):03d}", "url": u, "notiz": notiz[:200],
                               "quelle": quelle, "hinzugefuegt": jetzt.isoformat(timespec="seconds"), "status": "wartet",
                               "bewerbung": None, "cv_von": None, "fehler": "", "hinweis": "",
                               "art": "initiativ" if initiativ else "stelle", **({"firma": firma} if firma else {})})
        neu += 1
    return {"neu": neu, "doppelt": doppelt}


def _einzeln_einfuegen(d: Dict[str, Any], url: str, text: str, details: Dict[str, Any]) -> Dict[str, Any]:
    url = url.strip().rstrip(").,;")
    if url and normal(url) in (bekannt := _bekannt(d)):
        return {"neu": 0, "doppelt": [{"url": url, "wo": bekannt[normal(url)]}]}
    jetzt = datetime.now()
    d["eintraege"].append({"id": f"w{jetzt:%m%d%H%M%S}{len(d['eintraege']):03d}", "url": url, "notiz": details.get("notiz", "")[:200],
                           "quelle": "dialog", "hinzugefuegt": jetzt.isoformat(timespec="seconds"), "status": "wartet",
                           "bewerbung": None, "cv_von": None, "fehler": "", "hinweis": "", "art": "stelle",
                           **({"text": text} if text.strip() else {}),
                           **{k: v for k, v in details.items() if k != "notiz" and v}})
    return {"neu": 1, "doppelt": []}


def _eingang_uebernehmen(d: Dict[str, Any]) -> bool:
    p = eingang()
    if not p.exists():
        return False
    text = p.read_text(encoding="utf-8")
    if not text.strip():
        return False
    _einfuegen(d, text, "datei")
    p.write_text("", encoding="utf-8")
    return True


def laden() -> Dict[str, Any]:
    with SPERRE:
        d = _lesen()
        geaendert = _eingang_uebernehmen(d)
        if not LAEUFT.is_set():  # nach einem Neustart mitten im Lauf: hängende Einträge wieder einreihen
            for e in d["eintraege"]:
                if e["status"] == "laeuft":
                    e["status"], geaendert = "wartet", True
        if geaendert:
            _schreiben(d)
    return {**d, "laeuft": LAEUFT.is_set()}


def hinzufuegen(text: str, quelle: str = "oberflaeche") -> Dict[str, Any]:
    with SPERRE:
        d = _lesen()
        _eingang_uebernehmen(d)
        r = _einfuegen(d, text, quelle)
        _schreiben(d)
    return r


def einzeln(url: str = "", text: str = "", lead: Dict[str, Any] | None = None, hinweise: str = "",
            sprache: str = "auto", anschreiben: str = "", verfuegbarkeit: str = "") -> Dict[str, Any]:
    """Eine Stelle aus dem Dialog „Neue Bewerbung“ einreihen, mit Anzeigentext, Kontakt und Hinweisen. Ohne KI,
    geht also auch, wenn die Limits gerade aufgebraucht sind."""
    if not url.strip() and len(text.strip()) < 100:
        raise ValueError("Bitte einen Link oder den Text der Stellenanzeige angeben.")
    if url.strip() and not URL_RE.fullmatch(url.strip()):
        raise ValueError("Der Link muss mit http:// oder https:// beginnen.")
    if anschreiben not in ("", "auto", "immer", "nie"):
        raise ValueError("Anschreiben muss auto, immer oder nie sein.")
    lead = {"art": (lead or {}).get("art") or "portal", "details": str((lead or {}).get("details") or "").strip()}
    details = {"lead": lead if lead != {"art": "portal", "details": ""} else None, "hinweise": hinweise.strip(),
               "sprache": sprache if sprache in ("de", "en") else "", "anschreiben": anschreiben,
               "notiz": f"verfügbar {verfuegbarkeit.strip()}" if verfuegbarkeit.strip() else ""}
    with SPERRE:
        d = _lesen()
        _eingang_uebernehmen(d)
        r = _einzeln_einfuegen(d, url, text, details)
        _schreiben(d)
    return r


def _extras(eintrag: Dict[str, Any]) -> Dict[str, Any]:
    """Zusatzangaben aus dem Dialog für bewerbung_aus_vorlage (nur was gesetzt ist)."""
    return {k: eintrag[k] for k in ("text", "lead", "hinweise", "sprache") if eintrag.get(k)}


def _aendern(eid: str, **felder: Any) -> None:
    with SPERRE:
        d = _lesen()
        for e in d["eintraege"]:
            if e["id"] == eid:
                e.update(felder)
        _schreiben(d)


def entfernen(eid: str) -> None:
    with SPERRE:
        d = _lesen()
        d["eintraege"] = [e for e in d["eintraege"] if e["id"] != eid or e["status"] == "laeuft"]
        _schreiben(d)


def erneut(eid: str) -> None:
    with SPERRE:
        d = _lesen()
        for e in d["eintraege"]:
            if e["id"] == eid and e["status"] == "fehler":
                e.update(status="wartet", fehler="", hinweis="")
                _schreiben(d)
                break


def alle_erneut() -> int:
    """Setzt alle Links mit Fehler zurück auf „wartet“. Gibt zurück, wie viele es waren."""
    with SPERRE:
        d = _lesen()
        anzahl = sum(1 for e in d["eintraege"] if e["status"] == "fehler")
        d["eintraege"] = [{**e, "status": "wartet", "fehler": "", "hinweis": ""} if e["status"] == "fehler" else e
                          for e in d["eintraege"]]
        _schreiben(d)
    return anzahl


def _fertig(eid: str, bid: str, hinweis: str = "") -> None:
    m = pipeline.meta(bid)
    _aendern(eid, status="fertig", bewerbung=bid, cv_von=(m.get("cv_von") or {}).get("bewerbung"),
             firma=m.get("firma"), rolle=m.get("rolle"), hinweis=hinweis)


def _im_ablauf(eid: str, firma: str, hinweis: str) -> None:
    _aendern(eid, status="fertig", bewerbung="", firma=firma, hinweis=hinweis)


def _ablauf_starten(bid: str, verfuegbarkeit: str, fp: Callable[[str], None]) -> str:
    """Fertige Bewerbung aus der Warteschlange bekommt einen Ablauf (Kaltmail, Zeitpunkt zum Abschicken).
    Gibt die Firmen-ID im Ablauf zurück (leer, wenn keiner entstand)."""
    try:
        e = ablauf.starten(pipeline.meta(bid).get("firma") or "", bewerbung_id=bid, verfuegbarkeit=verfuegbarkeit)
        fp(f"  Im Ablauf: {ablauf.WEGE[e['weg']]}")
        return e["id"]
    except ValueError as e:  # z. B. gesperrte Firma: Bewerbung bleibt, nur ohne Ablauf
        fp(f"  Kein Ablauf: {e}")
        return ""


def _firma_vorbereiten(fid: str, fp: Callable[[str], None], stopp: threading.Event) -> str:
    """Direkt nach der Stelle: Kontakte, Recherche und LinkedIn-Notiz derselben Firma. Gibt den Limit-Text zurück."""
    if not fid:
        return ""
    r = ablauf_lauf.firma_vorbereiten(fid, fp, stopp)
    return r["angehalten"]


def _limit_behandeln(eintrag: Dict[str, Any], e: "llm.LimitErreicht") -> bool:
    """Limit mitten in einem Link: fertiger Lebenslauf bleibt (nur das Anschreiben fehlt), eine halbe Bewerbung
    wandert in den Papierkorb und der Link wartet auf den nächsten Lauf. Gibt zurück, ob der Link fertig ist."""
    grund = e.grund
    if e.bewerbung and e.cv_fertig:
        _fertig(eintrag["id"], e.bewerbung, f"Anschreiben fehlt ({grund})")
        return True
    if e.bewerbung:
        try:
            pipeline.loeschen(e.bewerbung)
        except (FileNotFoundError, OSError):
            pass  # schon weg, beim nächsten Lauf entsteht sie neu
    _aendern(eintrag["id"], status="wartet", hinweis=f"{grund}, kommt beim nächsten Lauf dran")
    return False


def _naechster_link(stopp: threading.Event) -> tuple[Dict[str, Any] | None, int]:
    with SPERRE:
        if stopp.is_set():
            return None, 0
        d = _lesen()
        eingang = _eingang_uebernehmen(d)
        offen = next((e for e in d["eintraege"] if e["status"] == "wartet"), None)
        if offen:
            offen["status"] = "laeuft"
        if offen or eingang:
            _schreiben(d)
        return offen, sum(1 for e in d["eintraege"] if e["status"] == "wartet")


def _links_abarbeiten(fp: Callable[[str], None], anschreiben: str, stopp: threading.Event) -> Dict[str, Any]:
    """Ein Worker bearbeitet jeweils einen atomar reservierten Link."""
    zaehler: Dict[str, Any] = {"fertig": 0, "fehler": 0, "angehalten": ""}
    while True:
        offen, rest = _naechster_link(stopp)
        if not offen:
            break
        url = offen["url"]
        fp(f"{url or offen.get('text', '')[:60]} ({rest} warten noch)")
        try:
            verfuegbar = verfuegbarkeit_aus_notiz(offen.get("notiz", ""))
            mit_ablauf = ablauf.ablauf_aus_warteschlange()
            fid = ""
            if offen.get("art") == "initiativ" and mit_ablauf:
                name, hinweis = initiativ_ablauf.in_ablauf(offen.get("firma") or "", url, fp, verfuegbarkeit=verfuegbar)
                _im_ablauf(offen["id"], name, hinweis)
                fid = suchprofil._slug(name)
            elif offen.get("art") == "initiativ":
                bid, hinweis = initiativ_ablauf.ablauf(offen.get("firma") or "", url, fp, verfuegbarkeit=verfuegbar)
                _fertig(offen["id"], bid, hinweis)
            else:
                bid = pipeline.bewerbung_aus_vorlage(url, fp=fp, anschreiben=offen.get("anschreiben") or anschreiben,
                                                     verfuegbarkeit=verfuegbar, **_extras(offen))
                _fertig(offen["id"], bid)
                if mit_ablauf:
                    fid = _ablauf_starten(bid, verfuegbar, fp)
            zaehler["fertig"] += 1
            angehalten = _firma_vorbereiten(fid, fp, stopp)
            if angehalten:
                with SPERRE:
                    stopp.set()
                zaehler["angehalten"] = angehalten
                break
        except llm.LimitErreicht as e:
            with SPERRE:
                stopp.set()
            zaehler["fertig"] += int(_limit_behandeln(offen, e))
            zaehler["angehalten"] = str(e)
            break
        except Exception as e:  # noqa: BLE001 – nächster Link geht trotzdem weiter
            _aendern(offen["id"], status="fehler", fehler=str(e)[:300])
            zaehler["fehler"] += 1
            fp(f"Fehler: {str(e)[:160]}")
    return zaehler


def abarbeiten(fp: Callable[[str], None] = lambda _: None, anschreiben: str = "auto") -> Dict[str, Any]:
    """Startet einen Warteschlangenlauf mit bis zu `warteschlange.parallel_links` Workern."""
    with SPERRE:
        if LAEUFT.is_set():
            raise ValueError("Die Warteschlange wird schon abgearbeitet.")
        LAEUFT.set()
    zaehler: Dict[str, Any] = {"fertig": 0, "fehler": 0, "angehalten": ""}
    stopp = threading.Event()
    try:
        parallel_links = max(1, int((db.config().get("warteschlange") or {}).get("parallel_links", 1)))
        with vorbereitung_pause.beobachtet(stopp), ThreadPoolExecutor(max_workers=parallel_links) as pool:
            workers = [pool.submit(_links_abarbeiten, fp, anschreiben, stopp) for _ in range(parallel_links)]
            for worker in workers:
                r = worker.result()
                zaehler["fertig"] += r["fertig"]
                zaehler["fehler"] += r["fehler"]
                zaehler["angehalten"] = zaehler["angehalten"] or r["angehalten"]
    finally:
        LAEUFT.clear()
    if not zaehler["angehalten"] and vorbereitung_pause.hat_angehalten(stopp):
        zaehler["angehalten"] = vorbereitung_pause.GRUND
    if zaehler["angehalten"] == vorbereitung_pause.GRUND:
        wartet = sum(1 for e in _lesen()["eintraege"] if e["status"] == "wartet")
        fp(f"Vorbereitung pausiert: {zaehler['fertig']} Bewerbungen angelegt, {wartet} Links warten.")
    elif zaehler["angehalten"]:
        wartet = sum(1 for e in _lesen()["eintraege"] if e["status"] == "wartet")
        fp(f"Angehalten, {zaehler['angehalten']}. {zaehler['fertig']} Bewerbungen angelegt, {wartet} Links warten. "
           "Starte die Warteschlange neu, sobald die KI wieder verfügbar ist.")
    else:
        fp(f"Fertig: {zaehler['fertig']} Bewerbungen angelegt, {zaehler['fehler']} Fehler.")
    return zaehler
