"""Stellensuche Phase 5: Kontakte je Firma, E-Mail-Adressen, Nachrichtenentwürfe und Status.

Alles halbautomatisch: Claude recherchiert Personen über öffentliche Quellen (Websuche, nur auf Klick) und
schreibt Entwürfe. Vernetzen, Schreiben und Abschicken machst du selbst; die Pipeline merkt sich den Stand und
zeigt, wann Nachfassen dran ist. Auf LinkedIn greift sie nicht zu, sie baut nur Such-Links.
Ablage: suche/kontakte.json, je Firma (ID wie in der Firmen-Merkliste).
"""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import quote

from . import (db, emaildienst, firmen, firmenprofile, interview, kontaktsprache, llm, pipeline, prompts, prompts_kontakte, suchprofil,
               topfirmen, treffer)

Fortschritt = Callable[[str], None]
SPERRE = threading.Lock()

STATUS = ("vorgeschlagen", "angefragt", "vernetzt", "gemailt", "geschrieben", "geantwortet", "gespraech", "abgelegt")
NACHFASSEN = ("vernetzt", "gemailt")
NOTIZ_MAX = 300  # Standard für die Vernetzungsnachricht (LinkedIn erlaubt je nach Konto 200 oder 300 Zeichen)
LINKEDIN_PERSONEN = "https://www.linkedin.com/search/results/people/?keywords="


def _pfad():
    return suchprofil.SUCHE / "kontakte.json"


def _jetzt() -> str:
    return datetime.now().isoformat(timespec="seconds")


def laden() -> Dict[str, Dict[str, Any]]:
    try:
        return json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/kontakte.json ist beschädigt: {e}")


def _schreiben(d: Dict[str, Dict[str, Any]]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _kontakt_aendern(fid: str, kid: str, aenderung: Callable[[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    with SPERRE:
        d = laden()
        firma = d.get(fid)
        if not firma or not any(k["id"] == kid for k in firma["kontakte"]):
            raise KeyError(f"{fid}/{kid}")
        neu = [aenderung(k) if k["id"] == kid else k for k in firma["kontakte"]]
        _schreiben({**d, fid: {**firma, "kontakte": neu}})
    return next(k for k in neu if k["id"] == kid)


def _kontakt(fid: str, kid: str) -> Dict[str, Any]:
    firma = laden().get(fid) or {}
    k = next((k for k in firma.get("kontakte", []) if k["id"] == kid), None)
    if not k:
        raise KeyError(f"{fid}/{kid}")
    return k


# ------------------------------------------------------------------ Hilfen für Prompts

def _profil_kurz() -> str:
    p = suchprofil.profil() or {}
    kats = ", ".join(k["name"] for k in p.get("kategorien", []))
    return f"{p.get('zusammenfassung', '')} Suchrichtungen: {kats}".strip()


def _stellen(firma_name: str, treffer_id: Optional[str]) -> List[Dict[str, Any]]:
    schluessel = treffer.normal(firma_name)
    alle = [t for t in treffer.liste() if treffer.normal(t.get("firma", "")) == schluessel and t.get("status") != "ausgeblendet"]
    if treffer_id:
        alle = [treffer.finden(treffer_id)] + [t for t in alle if t["id"] != treffer_id]
    return alle[:5]


def stelle_im_ablauf(e: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Worum es beim Kontakt geht, falls die Kontakt-Recherche ohne diese Stelle lief."""
    stelle = {}
    if e.get("treffer_id"):
        try:
            stelle = dict(treffer.finden(e["treffer_id"]))
            if stelle.get("typ") == "firma":
                return None
        except KeyError:
            pass
    if e.get("bewerbung_id"):
        try:
            meta = pipeline.meta(e["bewerbung_id"])
            rolle = meta.get("rolle")
            if rolle:
                stelle = {**stelle, "titel": rolle, "typ": "stelle", "sprache": stelle.get("sprache") or meta.get("sprache")}
            info = pipeline._json(pipeline.ordner(e["bewerbung_id"]) / "stelle.json")
            stelle.update({k: info[k] for k in ("ort", "rahmen", "sprache", "region") if info.get(k)})
        except (OSError, KeyError, ValueError):
            pass
    if stelle.get("titel"):
        return stelle
    return None


def aktueller_ablauf(fid: str) -> Dict[str, Any]:
    from . import ablauf
    e = ablauf.laden()["firmen"].get(fid) or {}
    return {} if e.get("beendet") else e


def _domain(website: str) -> str:
    m = re.match(r"^(?:https?://)?(?:www\.)?([^/:]+)", website or "")
    return m.group(1).lower() if m and "." in m.group(1) and not firmen.ist_jobboerse(website) else ""


UNI = re.compile(r"universit|hochschule|rwth|\btu\b|\bkit\b|\beth\b|college|school of", re.IGNORECASE)


def _unis() -> List[str]:
    """Hochschulen aus den Ausbildungs-Stationen (für Alumni-Suchen), z. B. „RWTH Aachen“."""
    namen = []
    for s in db.stationen().values():
        if s.get("kategorie") != "ausbildung":
            continue
        text = str(s.get("organisation") or render_txt(s.get("untertitel")))
        kurz = re.split(r"\s*[|,]\s*", text)[0].strip()
        if kurz and UNI.search(kurz) and kurz not in namen:
            namen.append(kurz)
    return namen[:2]


def render_txt(feld: Any) -> str:
    return str(feld.get("de") or feld.get("en") or "") if isinstance(feld, dict) else str(feld or "")


def _linkedin_suchen(firma: str, stellen: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    bereich = next(((t.get("bewertung") or {}).get("bereich") for t in stellen if (t.get("bewertung") or {}).get("bereich")), "")
    suchen = [(f"Alumni {uni}", f"{firma} {uni}") for uni in _unis()]
    suchen += [("Founders Associate", f"{firma} Founders Associate"), ("Chief of Staff", f"{firma} Chief of Staff"),
               ("Operations", f"{firma} Operations"), ("Business Development", f"{firma} Business Development"),
               ("Werkstudenten", f"{firma} Werkstudent")]
    if bereich and bereich.lower() not in {t.lower() for t, _ in suchen}:
        suchen.insert(1, (bereich, f"{firma} {bereich}"))
    return [{"titel": f"{firma}: {titel}", "url": LINKEDIN_PERSONEN + quote(text)} for titel, text in suchen]


# ------------------------------------------------------------------ Recherche

def _linkedin_profil(roh: Dict[str, Any]) -> str:
    """Profil-Link; ist die Quelle selbst ein LinkedIn-Profil, gilt sie als Profil."""
    for feld in ("linkedin_url", "quelle_url"):
        url = str(roh.get(feld) or "").strip()
        if re.match(r"^https?://([a-z]{2,3}\.)?(www\.)?linkedin\.com/in/", url):
            return url
    return ""


EBENE_PRIO = {"fuehrung": 3, "leitung": 2, "teamlead": 1, "mitarbeiter": 1, "werkstudent": 2}


def prioritaet(ebene: str, antwortchance: str, alt: Any = None) -> int:
    """1 = zuerst anschreiben, 3 = Reserve. Die zweite Reihe kommt nach vorn, Führung höchstens als Reserve."""
    if ebene not in EBENE_PRIO:  # ältere Antworten ohne Ebene: Claudes Priorität übernehmen
        try:
            return max(1, min(3, int(alt or 2)))
        except (TypeError, ValueError):
            return 2
    if ebene == "fuehrung":
        return 3
    if ebene == "leitung":  # Head of, VP, Director: antworten selten, also nie vor Teamleads und Leuten im Team
        return 3 if antwortchance == "niedrig" else 2
    schub = {"hoch": -1, "niedrig": 1}.get(antwortchance, 0)
    return max(1, min(3, EBENE_PRIO[ebene] + schub))


def _neuer_kontakt(roh: Dict[str, Any], firma: str, domain: str, muster: str) -> Optional[Dict[str, Any]]:
    name = str(roh.get("name") or "").strip()
    if not name:
        return None
    oeffentlich = str(roh.get("email") or "").strip()
    gebaut = emaildienst.email_bauen(muster, name, domain) if not oeffentlich else ""
    ebene = str(roh.get("ebene") or "").strip()
    chance = str(roh.get("antwortchance") or "").strip()
    prio = prioritaet(ebene, chance, roh.get("prioritaet"))
    return {
        **kontaktsprache.beleg(roh),
        "id": suchprofil._slug(name), "name": name, "rolle": str(roh.get("rolle") or "").strip(),
        "warum": str(roh.get("warum") or "").strip(), "prioritaet": prio, "ebene": ebene, "antwortchance": chance,
        "kann_empfehlen": str(roh.get("kann_empfehlen") or "").strip(),
        "aufhaenger": str(roh.get("aufhaenger") or "").strip(), "linkedin_url": _linkedin_profil(roh),
        "quelle_url": str(roh.get("quelle_url") or "").strip(),
        "linkedin_suche": LINKEDIN_PERSONEN + quote(f"{name} {firma}"),
        "email": oeffentlich or gebaut, "email_quelle": "oeffentlich" if oeffentlich else ("muster" if gebaut else ""),
        "email_status": "", "status": "vorgeschlagen", "verlauf": [{"status": "vorgeschlagen", "zeit": _jetzt(), "notiz": ""}],
    }


def _zusammenfuehren(alt: List[Dict[str, Any]], neu: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Neue Rechercheergebnisse übernehmen, aber Status, Verlauf, Entwürfe, Personenrecherche und geprüfte Adressen behalten."""
    alte = {k["id"]: k for k in alt}
    behalten = ("status", "verlauf", "nachrichten", "notiz", "person", "kaltmail")
    out = []
    for k in neu:
        a = alte.pop(k["id"], None)
        if a:
            k = {**k, **{x: a[x] for x in behalten if x in a}}
            if a.get("email_quelle", "").startswith("dienst") or a.get("email_quelle") == "manuell":
                k = {**k, **{x: a[x] for x in ("email", "email_quelle", "email_status", "email_score") if x in a}}
        out.append(k)
    return out + list(alte.values())


def recherchieren(firma_name: str, fp: Fortschritt = lambda _: None, treffer_id: Optional[str] = None) -> Dict[str, Any]:
    firma_name = (firma_name or "").strip()
    if not firma_name:
        raise ValueError("Bitte eine Firma angeben.")
    fid = suchprofil._slug(firma_name)
    merk = next((f for f in firmen.liste() if f["id"] == fid), {})
    website = merk.get("website") or ("" if firmen.ist_jobboerse(merk.get("karriere_url", "")) else merk.get("karriere_url", ""))
    stellen = _stellen(firma_name, treffer_id)
    eintrag = aktueller_ablauf(fid)
    stelle = stelle_im_ablauf(eintrag) if not treffer_id or treffer_id == eintrag.get("treffer_id") else None
    alt = laden().get(fid) or {}
    cfg = treffer._cfg()
    top = topfirmen.ist_top(firma_name)
    prompt = prompts_kontakte.kontakte(
        firma_name, website, [stelle] if stelle else stellen, _profil_kurz(), interview._kurzuebersicht(),
        [k["name"] for k in alt.get("kontakte", [])], datetime.now().strftime("%Y-%m-%d"), top=top)
    fp(f"Die KI sucht öffentlich nach Ansprechpartnern bei {firma_name} …")
    r = llm.aufrufen(prompt, prompts_kontakte.KONTAKTE_SCHEMA, prompts_kontakte.KONTAKTE_SYSTEM, db.modell("kontakte"),
                     schritt="kontakte_recherche", effort=db.effort("kontakte"), web=True,
                     seiten_abrufen=bool(cfg.get("websuche_seiten_abrufen", False)),
                     max_turns=int(cfg.get("websuche_max_runden", 12)))
    domain = str(r.get("domain") or "").strip().lower() or _domain(website) or alt.get("domain", "")
    muster, muster_quelle = emaildienst.muster_aus_text(str(r.get("email_muster") or "")), "recherche"
    if not muster:
        beispiele = [(k.get("email"), k.get("name")) for k in r.get("kontakte") or [] if k.get("email")]
        muster = next((m for m in (emaildienst.muster_ableiten(e, n) for e, n in beispiele) if m), "")
        muster_quelle = "oeffentliche_adresse"
    if not muster and alt.get("muster"):
        muster, muster_quelle = alt["muster"], alt.get("muster_quelle", "")
    neu = [k for k in (_neuer_kontakt(x, firma_name, domain, muster) for x in r.get("kontakte") or []) if k]
    neu = list({k["id"]: k for k in neu}.values())[:prompts_kontakte.ANZAHL_TOP if top else 4]
    firma = {
        "id": fid, "name": firma_name, "website": website, "domain": domain, "muster": muster,
        "muster_quelle": muster_quelle if muster else "", "hinweise": str(r.get("hinweise") or "").strip() or alt.get("hinweise", ""),
        "recherche": _jetzt(), "treffer_ids": [t["id"] for t in stellen],
        "linkedin_suchen": _linkedin_suchen(firma_name, stellen),
        **({"recherche_top": _jetzt()} if top else {}),  # die breitere Suche läuft je Topfirma nur einmal von selbst
        **({"hunter_ersatz": alt["hunter_ersatz"]} if top and alt.get("hunter_ersatz") else {}),
    }
    with SPERRE:
        aktuell = laden()
        bisher = aktuell.get(fid, {}).get("kontakte", [])
        firma["kontakte"] = sorted(_zusammenfuehren(bisher, neu), key=lambda k: k.get("prioritaet", 2))
        _schreiben({**aktuell, fid: firma})
    fp(f"Fertig: {len(neu)} Kontakte gefunden.")
    return firma


# ------------------------------------------------------------------ Status

STATUS_TEXT = {"vorgeschlagen": "vorgeschlagen", "angefragt": "Vernetzung angefragt", "vernetzt": "vernetzt",
               "gemailt": "Kaltmail geschickt",
               "geschrieben": "nachgefasst", "geantwortet": "hat geantwortet", "gespraech": "Gespräch vereinbart",
               "abgelegt": "abgelegt"}


def status_setzen(fid: str, kid: str, status: str, notiz: str = "") -> Dict[str, Any]:
    if status not in STATUS:
        raise ValueError(f"Unbekannter Status „{status}“.")
    eintrag = {"status": status, "zeit": _jetzt(), "notiz": notiz.strip()}
    k = _kontakt_aendern(fid, kid, lambda k: {**k, "status": status, "verlauf": [*k.get("verlauf", []), eintrag]})
    _in_bewerbungen_eintragen(fid, k, status, notiz)
    return k


def _bewerbungen_der_firma(name: str) -> List[str]:
    """IDs aller Bewerbungen zu dieser Firma: aus der Stellensuche erstellte und von Hand angelegte."""
    key = firmenprofile.schluessel(name)
    ids = [t["bewerbung"] for t in treffer.liste() if t.get("bewerbung") and firmenprofile.schluessel(t.get("firma", "")) == key]
    ids += [b["id"] for b in pipeline.liste() if firmenprofile.schluessel(b.get("firma") or "") == key]
    return list(dict.fromkeys(ids))


def _in_bewerbungen_eintragen(fid: str, k: Dict[str, Any], status: str, notiz: str) -> None:
    """Kontaktschritte erscheinen im Verlauf der Bewerbungen dieser Firma; deren Status bleibt unverändert."""
    firma = laden().get(fid) or {}
    text = f"Kontakt {k['name']}: {STATUS_TEXT.get(status, status)}" + (f" ({notiz.strip()})" if notiz.strip() else "")
    for bid in _bewerbungen_der_firma(firma.get("name", "")):
        try:
            pipeline.verlauf_notiz(bid, text)
        except (FileNotFoundError, ValueError, KeyError):
            continue  # Bewerbung inzwischen gelöscht


def fuer_bewerbung(bid: str) -> Dict[str, Any]:
    """Alles aus der Stellensuche zu einer Bewerbung: Stelle, Firmenprofil, Kontakte samt Verlauf."""
    m = pipeline.meta(bid)
    alle = treffer.liste()
    eigene = [t for t in alle if t.get("bewerbung") == bid]
    name = eigene[0]["firma"] if eigene else (m.get("firma") or "")
    key = firmenprofile.schluessel(name)
    stellen = eigene or [t for t in alle if firmenprofile.schluessel(t.get("firma", "")) == key and t.get("status") != "ausgeblendet"]
    firma = next((f for f in laden().values() if firmenprofile.schluessel(f.get("name", "")) in (key, firmenprofile.schluessel(m.get("firma") or ""))), None)
    return {"firma": name, "stellen": stellen[:3], "firmenprofil": firmenprofile.finden(name), "kontakte": firma,
            "status_text": STATUS_TEXT}


def notiz_setzen(fid: str, kid: str, notiz: str) -> Dict[str, Any]:
    return _kontakt_aendern(fid, kid, lambda k: {**k, "notiz": notiz.strip()})


def nachfassen_faellig(k: Dict[str, Any], jetzt: datetime) -> bool:
    if k.get("status") not in NACHFASSEN or not k.get("verlauf"):
        return False
    tage = int(treffer._cfg().get("nachfassen_tage", 7))
    try:
        return jetzt - datetime.fromisoformat(k["verlauf"][-1]["zeit"]) >= timedelta(days=tage)
    except (KeyError, ValueError):
        return False


# ------------------------------------------------------------------ Nachrichten

VERWORFEN_MAX = 5  # so viele abgelehnte Notizen bekommt Claude als „nicht so“ mit

def notiz_max() -> int:
    """Zeichengrenze der Vernetzungsnachricht (config suche.notiz_max_zeichen; kostenlose Konten haben oft nur 200)."""
    return min(300, max(100, int(treffer._cfg().get("notiz_max_zeichen", NOTIZ_MAX))))


def _anliegen(stellen: List[Dict[str, Any]]) -> str:
    """Was der Absender will, mit Eckdaten aus dem Suchprofil (Zeitraum, Art, Umfang) und der Stelle."""
    p = suchprofil.profil() or {"hart": {}, "kategorien": []}
    h = p["hart"]
    eck = [f"Frühester Start {h['start_fruehestens']}" if h.get("start_fruehestens") else "",
           f"{h['dauer_monate']} Monate" if h.get("dauer_monate") else "",
           h.get("umfang") if h.get("umfang") not in (None, "", "egal") else "",
           ", ".join(h.get("arten") or [])]
    rollen = ", ".join(k["name"] for k in p.get("kategorien", []) if k.get("aktiv", True))
    worum = ("Initiativbewerbung, keine ausgeschriebene Stelle" if stellen and stellen[0].get("typ") == "firma"
             else f"Stelle „{stellen[0]['titel']}“" if stellen else "Kontakt ohne konkrete Stelle")
    return f"Sucht: {', '.join(x for x in eck if x)}. Wunschrollen: {rollen}. {p.get('zusammenfassung', '')} Worum es geht: {worum}. Bei festem Zeitraum gilt die Ausschreibung, sonst nur die zum Arbeitsort passende Angabe."


def _humanisieren(r: Dict[str, Any], maximal: int, fp: Fortschritt) -> Dict[str, Any]:
    """Zweiter Durchgang mit dem Humanizer-Skill (wie beim Anschreiben, abschaltbar: humanizer.kontakte).
    Übernimmt nur nicht leere Texte; bei einem Fehler bleibt der Entwurf."""
    if not (db.config().get("humanizer") or {}).get("kontakte", True):
        return r
    fp("Nachrichten werden mit dem Humanizer überarbeitet …")
    try:
        h = llm.aufrufen(prompts_kontakte.humanisieren(r, maximal), prompts_kontakte.HUMANIZER_SCHEMA,
                         prompts.humanizer_system(), db.modell("humanizer"), schritt="kontakte_humanizer")
    except llm.LLMFehler as e:
        fp(f"Humanizer übersprungen ({e}).")
        return r
    if not kontaktsprache.passt(h, r["sprache"]):
        return r
    return {**r, **{k: str(h[k]).strip() for k in ("notiz", "nachfassen") if str(h.get(k) or "").strip()}}


def zeichen(text: str) -> int:
    """Wie String.length im Browser, auch bei Zeichen außerhalb der BMP."""
    return len(text.encode("utf-16-le")) // 2


def _kurz(text: str, maximal: int, sprache: str, fp: Fortschritt) -> str:
    if zeichen(text) <= maximal:
        return text
    fp("LinkedIn-Text wird gekürzt …")
    prompt = kontaktsprache.vorgabe(sprache) + "\n" + prompts_kontakte.kuerzen(text, maximal - 15)
    kurz = llm.aufrufen(prompt, prompts_kontakte.KUERZEN_SCHEMA, prompts_kontakte.NACHRICHTEN_SYSTEM,
                        db.modell("kontakte"), schritt="kontakte_kuerzen", effort="low")
    notiz = str(kurz.get("notiz") or "").strip()
    if not notiz or zeichen(notiz) > maximal or not kontaktsprache.passt(kurz, sprache):
        raise ValueError(f"Keine passende Notiz mit höchstens {maximal} Zeichen erhalten. Bitte erneut vorbereiten.")
    return notiz


def nachrichten(fid: str, kid: str, fp: Fortschritt = lambda _: None, anders: bool = False) -> Dict[str, Any]:
    """anders=True: die bisherige Vernetzungsnotiz gefällt nicht, die neue braucht einen ganz anderen Aufhänger."""
    from . import sperrliste

    k = _kontakt(fid, kid)
    firma = laden()[fid]
    if sperrliste.grund(firma["name"]):
        raise ValueError(f"{firma['name']} ist gesperrt.")
    eintrag = aktueller_ablauf(fid)
    stelle = stelle_im_ablauf(eintrag)
    stellen = [stelle] if stelle else [t for t in treffer.liste() if t["id"] in (firma.get("treffer_ids") or [])]
    profil = firmenprofile.finden(firma["name"]) or {}
    maximal = notiz_max()
    sprache = kontaktsprache.waehlen(k, stellen)
    anliegen = _anliegen(stellen)
    if eintrag.get("verfuegbarkeit"):
        anliegen += f" Für diese Firma vorgemerkt: {eintrag['verfuegbarkeit']}. Konkreter Zeitraum der Stelle hat Vorrang."
    bisher = k.get("nachrichten") or {}
    if k.get("status") == "vernetzt" and bisher.get("notiz"):
        sprache = kontaktsprache.textsprache(bisher["notiz"]) or bisher.get("sprache") or sprache
        fp(f"LinkedIn-Nachricht für {k['name']} schreiben ({sprache.upper()}) …")
        prompt = prompts_kontakte.nachfassen(k, firma["name"], anliegen)
        r = kontaktsprache.schreiben(prompt, prompts_kontakte.KUERZEN_SCHEMA, prompts_kontakte.NACHRICHTEN_SYSTEM,
                                      "kontakte_nachricht", sprache)
        text = _kurz(str(r.get("notiz") or "").strip(), 300, sprache, fp)
        if not text:
            raise ValueError("Keine Nachricht erhalten. Bitte erneut vorbereiten.")
        return _kontakt_aendern(fid, kid, lambda x: {**x, "nachrichten": {**x["nachrichten"], "nachfassen": text}})
    fp(f"LinkedIn-Notiz für {k['name']} schreiben ({sprache.upper()}) …")
    verworfen = list(bisher.get("verworfen") or [])
    if anders and bisher.get("notiz"):
        verworfen = [*verworfen, bisher["notiz"]][-VERWORFEN_MAX:]
    prompt = prompts_kontakte.nachrichten(k, firma, profil.get("kurz", ""), stellen, anliegen, db.person(),
                                          interview._kurzuebersicht(), maximal, verworfen)
    r = kontaktsprache.schreiben(prompt, prompts_kontakte.nachrichten_schema(maximal),
                                  prompts_kontakte.NACHRICHTEN_SYSTEM, "kontakte_nachricht", sprache)
    r = _humanisieren({**r, "sprache": sprache}, maximal, fp)
    notiz = _kurz(str(r.get("notiz") or "").strip(), maximal, sprache, fp)
    if not notiz:
        raise ValueError("Keine Vernetzungsnotiz erhalten. Bitte erneut vorbereiten.")
    nachfassen = _kurz(str(r.get("nachfassen") or r.get("nachricht") or "").strip(), 300, sprache, fp)
    entwurf = {"sprache": sprache, "anrede": r.get("anrede", "du"), "notiz": notiz,
               "nachfassen": nachfassen, "zeit": _jetzt(), "regeln": prompts_kontakte.NOTIZ_REGELN,
               **({"verworfen": verworfen} if verworfen else {})}
    return _kontakt_aendern(fid, kid, lambda x: {**x, "nachrichten": {**(x.get("nachrichten") or {}), **entwurf}})


# ------------------------------------------------------------------ E-Mail über den Dienst

def adresse_setzen(fid: str, kid: str, email: str) -> Dict[str, Any]:
    adresse = email.strip()
    if not re.fullmatch(r"[^@\s,;<>]+@[^@\s,;<>]+\.[^@\s,;<>]+", adresse):
        raise ValueError("Bitte eine gültige E-Mail-Adresse eingeben.")
    return _kontakt_aendern(fid, kid, lambda k: {**k, "email": adresse, "email_quelle": "manuell",
                                                 "email_status": "", "email_score": None})


def email_suchen(fid: str, kid: str) -> Dict[str, Any]:
    firma, k = laden().get(fid) or {}, _kontakt(fid, kid)
    if not firma.get("domain"):
        raise ValueError("Für diese Firma ist keine E-Mail-Domain bekannt.")
    r = emaildienst.finden(firma["domain"], k["name"])
    if not r.get("email"):
        raise ValueError(f"Hunter hat für {k['name']} keine Adresse gefunden.")
    return _kontakt_aendern(fid, kid, lambda x: {**x, "email": r["email"], "email_quelle": "dienst",
                                                 "email_score": r.get("score"), "email_status": ""})


def email_pruefen(fid: str, kid: str) -> Dict[str, Any]:
    k = _kontakt(fid, kid)
    r = emaildienst.pruefen(k.get("email", ""))
    quelle = "dienst_geprueft" if r["status"] == "valid" else k.get("email_quelle", "")
    return _kontakt_aendern(fid, kid, lambda x: {**x, "email_status": r["status"], "email_quelle": quelle,
                                                 "email_score": r.get("score")})


# ------------------------------------------------------------------ Lead für die Bewerbung

def lead_text(fid: str, kid: str) -> str:
    k = _kontakt(fid, kid)
    letzte = next((v["notiz"] for v in reversed(k.get("verlauf", [])) if v.get("notiz")), "")
    teile = [f"Kontakt: {k['name']}" + (f" ({k['rolle']})" if k.get("rolle") else ""),
             f"Stand: {k.get('status')}", letzte, k.get("notiz", "")]
    return ". ".join(t for t in teile if t)
