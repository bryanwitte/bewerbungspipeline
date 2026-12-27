"""Kaltmail an eine Person: erst eine Recherche zum Kontakt (belegte Fakten mit Link, eigene Worte, Aufhänger), dann
eine kurze Mail ohne Anhang. Zwei Arten: zu einer Stelle (Hiring Manager, Teamlead) oder Coffee Chat ohne Jobfrage.
Ohne tragfähigen Aufhänger wird nur auf ausdrücklichen Wunsch geschrieben. Der Entwurf landet als .eml in
suche/kaltmails/ und öffnet sich in Apple Mail; abgeschickt wird nur von Hand. Daten stehen am Kontakt
(suche/kontakte.json) unter „person“ und „kaltmail“."""
from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import (db, firmenprofile, interview, kontakte, kontaktsprache, llm, mailentwurf, prompts, prompts_kaltmail, sperrliste,
               suchprofil, treffer)

Fortschritt = Callable[[str], None]

ARTEN = {"stelle": "zu einer Stelle", "initiativ": "Initiativ (ohne Ausschreibung)", "coffee": "Coffee Chat"}
MAX_WOERTER = 90
MAX_WOERTER_NACHFASSEN = 60
MAX_FAKTEN = 4
URL = re.compile(r"^https?://[^\s]+$")


def max_woerter() -> int:
    """Wortgrenze der Kaltmail (config suche.kaltmail_max_woerter), Anrede und Gruß mitgezählt."""
    return max(40, int(treffer._cfg().get("kaltmail_max_woerter", MAX_WOERTER)))


def _humanizer_an() -> bool:
    return bool((db.config().get("humanizer") or {}).get("kontakte", True))


def woerter(text: str) -> int:
    return len((text or "").split())


def _firma(fid: str) -> Dict[str, Any]:
    firma = kontakte.laden().get(fid)
    if not firma:
        raise KeyError(fid)
    return firma


def _stellen(firma: Dict[str, Any]) -> List[Dict[str, Any]]:
    ids = firma.get("treffer_ids") or []
    return [t for t in treffer.liste() if t["id"] in ids]


# ------------------------------------------------------------------ Recherche zur Person

def _person_aufbereiten(roh: Dict[str, Any]) -> Dict[str, Any]:
    """Nur Fakten mit echter Quelle behalten. Ohne belegten Fakt trägt keine Mail."""
    fakten = []
    for f in roh.get("fakten") or []:
        fakt, url = str(f.get("fakt") or "").strip(), str(f.get("url") or "").strip()
        if fakt and URL.match(url):
            fakten.append({"fakt": fakt, "url": url})
    fakten = fakten[:MAX_FAKTEN]
    grund = str(roh.get("grund") or "").strip()
    if not fakten:
        grund = "Die Recherche hat keinen belegten Fakt mit Quelle gefunden."
    return {
        **kontaktsprache.beleg(roh),
        "taetigkeit": str(roh.get("taetigkeit") or "").strip(), "fakten": fakten,
        "eigene_worte": [str(w).strip() for w in roh.get("eigene_worte") or [] if str(w).strip()][:4],
        "aufhaenger": str(roh.get("aufhaenger") or "").strip(), "offen": str(roh.get("offen") or "").strip(),
        "tragfaehig": bool(roh.get("tragfaehig")) and bool(fakten), "grund": grund,
    }


def recherchieren(fid: str, kid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    firma, k = _firma(fid), kontakte._kontakt(fid, kid)
    stelle = kontakte.stelle_im_ablauf(kontakte.aktueller_ablauf(fid))
    stellen = [stelle] if stelle else _stellen(firma)
    cfg = treffer._cfg()
    prompt = prompts_kaltmail.recherche(k, firma, kontakte._anliegen(stellen), interview._kurzuebersicht(),
                                        datetime.now().strftime("%Y-%m-%d"))
    fp(f"Die KI recherchiert zu {k['name']} …")
    roh = llm.aufrufen(prompt, prompts_kaltmail.RECHERCHE_SCHEMA, prompts_kaltmail.RECHERCHE_SYSTEM, db.modell("kontakte"),
                       schritt="kaltmail_recherche", effort=db.effort("kontakte"), web=True,
                       seiten_abrufen=bool(cfg.get("websuche_seiten_abrufen", False)),
                       max_turns=int(cfg.get("websuche_max_runden", 12)))
    person = {**_person_aufbereiten(roh), "zeit": kontakte._jetzt()}
    fp(f"Fertig: {len(person['fakten'])} belegte Fakten" + ("" if person["tragfaehig"] else ", kein tragfähiger Aufhänger") + ".")
    return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "person": person})


# ------------------------------------------------------------------ Mail entwerfen

def _humanisieren(betreff: str, text: str, maximal: int, fp: Fortschritt) -> Dict[str, str]:
    """Zweiter Durchgang mit dem Humanizer-Skill (abschaltbar über humanizer.kontakte). Bei Fehlern bleibt der Entwurf."""
    if not _humanizer_an():
        return {"betreff": betreff, "text": text}
    fp("Kaltmail wird mit dem Humanizer überarbeitet …")
    try:
        h = llm.aufrufen(prompts_kaltmail.humanisieren(betreff, text, maximal), prompts_kaltmail.HUMANIZER_SCHEMA,
                         prompts.humanizer_system(), db.modell("humanizer"), schritt="kaltmail_humanizer")
    except llm.LLMFehler as e:
        fp(f"Humanizer übersprungen ({e}).")
        return {"betreff": betreff, "text": text}
    return {"betreff": str(h.get("betreff") or "").strip() or betreff, "text": str(h.get("text") or "").strip() or text}


def _kuerzen(text: str, maximal: int, fp: Fortschritt, sprache: str) -> str:
    if woerter(text) <= maximal:
        return text
    fp("Kaltmail ist zu lang, wird gekürzt …")
    try:
        r = llm.aufrufen(prompts_kaltmail.kuerzen(text, maximal - 5), prompts_kaltmail.KUERZEN_SCHEMA,
                         prompts_kaltmail.ENTWURF_SYSTEM, db.modell("kontakte"), schritt="kaltmail_kuerzen", effort="low")
    except llm.LLMFehler as e:
        fp(f"Kürzen übersprungen ({e}).")
        return text
    kurz = str(r.get("text") or "").strip()
    return kurz if kurz and woerter(kurz) < woerter(text) and kontaktsprache.passt(r, sprache) else text


def _nicht_gesperrt(firma: Dict[str, Any]) -> None:
    g = sperrliste.grund(firma.get("name", ""))
    if g:
        raise ValueError(f"{firma.get('name')} ist gesperrt ({g}).")


def entwerfen(fid: str, kid: str, art: str, fp: Fortschritt = lambda _: None, erzwingen: bool = False,
              stelle: Optional[Dict[str, Any]] = None, zeitraum: str = "", lebenslauf: bool = False) -> Dict[str, Any]:
    """stelle: worum es geht, wenn die Kontakt-Recherche ohne diese Stelle lief (z. B. aus der Warteschlange).
    zeitraum: Verfügbarkeit nur für diese Firma, hat Vorrang vor dem Suchprofil.
    lebenslauf: der Lebenslauf hängt als PDF an (Mail-Weg bei LinkedIn-Pause), die Mail sagt das in einem Halbsatz."""
    if art not in ARTEN:
        raise ValueError(f"Unbekannte Art „{art}“. Möglich: {', '.join(ARTEN)}.")
    firma, k = _firma(fid), kontakte._kontakt(fid, kid)
    _nicht_gesperrt(firma)
    alt = k.get("kaltmail") or {}
    lebenslauf = lebenslauf or bool(alt.get("lebenslauf"))  # neu geschrieben behält den Anhang
    person = k.get("person")
    if not person:
        raise ValueError(f"Bitte {k['name']} zuerst recherchieren.")
    if not person.get("tragfaehig") and not erzwingen:
        raise ValueError(f"Für {k['name']} gibt es keinen tragfähigen Aufhänger ({person.get('grund') or 'zu wenig Belegtes'}). "
                         "Lieber zurückstellen oder bewusst trotzdem schreiben.")
    if art != "coffee":
        eintrag = kontakte.aktueller_ablauf(fid)
        zeitraum = zeitraum or eintrag.get("verfuegbarkeit", "")
        if art == "stelle" and not stelle:
            stelle = kontakte.stelle_im_ablauf(eintrag)
    stellen = [stelle] if stelle else _stellen(firma)
    profil = firmenprofile.finden(firma["name"]) or {}
    maximal = max_woerter()
    fp(f"Die KI schreibt die Kaltmail an {k['name']} …")
    anliegen = kontakte._anliegen(stellen) + (f" Zeitraum für diese Firma (gilt statt der Angaben oben): verfügbar {zeitraum.strip()}."
                                               if zeitraum.strip() else "")
    if lebenslauf:
        anliegen += (" Der Lebenslauf hängt als PDF an. Sag das in einem kurzen Halbsatz, ohne ihn nachzuerzählen; "
                     "die Bitte bleibt eine kleine Frage.")
    prompt = prompts_kaltmail.entwurf(art, k, person, firma, profil.get("kurz", ""), stellen, anliegen,
                                      db.person(), interview._kurzuebersicht(), maximal)
    sprache = kontaktsprache.waehlen(k, stellen)
    r = kontaktsprache.schreiben(prompt, prompts_kaltmail.ENTWURF_SCHEMA, prompts_kaltmail.ENTWURF_SYSTEM,
                                  "kaltmail_entwurf", sprache)
    h = _humanisieren(str(r.get("betreff") or "").strip(), str(r.get("text") or "").strip(), maximal, fp)
    if not kontaktsprache.passt(h, sprache):
        h = r
    text = _kuerzen(h["text"], maximal, fp, sprache)
    if not text:
        raise ValueError("Die KI hat keinen Text geliefert. Bitte noch einmal versuchen.")
    mail = {"art": art, "sprache": sprache, "anrede": r.get("anrede", "du"), "betreff": h["betreff"],
            "text": text, "woerter": woerter(text), "max_woerter": maximal, "ohne_aufhaenger": not person.get("tragfaehig"),
            "zeit": kontakte._jetzt(), **({"lebenslauf": alt["lebenslauf"]} if alt.get("lebenslauf") else {})}
    k = kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "kaltmail": mail})
    return mail_entwurf(fid, kid, "erst") if alt.get("datei") and k.get("email") else k  # Entwurf bleibt bereit


def nachfassen_entwerfen(fid: str, kid: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    """Kurze Nachfass-Mail zur Kaltmail: ein neuer Punkt (anderer belegter Fakt oder schärfere Frage), kein „wollte nur
    nachhaken“. Höchstens MAX_WOERTER_NACHFASSEN Wörter, gleicher Betreff mit „Re:“."""
    firma, k = _firma(fid), kontakte._kontakt(fid, kid)
    _nicht_gesperrt(firma)
    m = k.get("kaltmail") or {}
    if not str(m.get("text") or "").strip():
        raise ValueError(f"An {k['name']} ging noch keine Kaltmail. Erst die Kaltmail, dann nachfassen.")
    fp(f"Die KI schreibt die Nachfass-Mail an {k['name']} …")
    sprache = kontaktsprache.textsprache(m["text"]) or m.get("sprache") or kontaktsprache.waehlen(k, _stellen(firma))
    prompt = prompts_kaltmail.nachfassen(m, k.get("person") or {}, db.person(), MAX_WOERTER_NACHFASSEN)
    r = kontaktsprache.schreiben(prompt, prompts_kaltmail.KUERZEN_SCHEMA, prompts_kaltmail.ENTWURF_SYSTEM,
                                  "kaltmail_nachfassen", sprache)
    text = _kuerzen(str(r.get("text") or "").strip(), MAX_WOERTER_NACHFASSEN, fp, sprache)
    if not text:
        raise ValueError("Die KI hat keinen Text geliefert. Bitte noch einmal versuchen.")
    betreff = m.get("betreff", "")
    neu = {"betreff": betreff if betreff.lower().startswith("re:") else f"Re: {betreff}", "text": text,
           "woerter": woerter(text), "zeit": kontakte._jetzt()}
    return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "kaltmail": {**m, "nachfassen": neu}})


# ------------------------------------------------------------------ Entwurf für Apple Mail

def _sicher(teil: str) -> str:
    s = re.sub(r"[^a-z0-9/.\-]", "", (teil or "").lower())
    return re.sub(r"-+", "-", re.sub(r"[/.]+", "-", s)).strip("-")


def _dateiname(fid: str, kid: str, welche: str = "erst") -> str:
    return f"Kaltmail_{_sicher(fid)}_{_sicher(kid)}{'_nachfassen' if welche == 'nachfassen' else ''}.eml"


def _ordner() -> Path:
    return suchprofil.SUCHE / "kaltmails"


def _anhang(bid: str) -> Optional[Path]:
    from . import mailweg
    return mailweg.lebenslauf_pdf(bid)


def mail_entwurf(fid: str, kid: str, welche: str = "erst", lebenslauf: Optional[str] = None) -> Dict[str, Any]:
    """Schreibt die Kaltmail (oder ihre Nachfass-Mail) als .eml nach suche/kaltmails/. lebenslauf: Bewerbung, deren
    Lebenslauf-PDF an die erste Mail kommt; None behält die bisherige Wahl, die Nachfass-Mail bleibt ohne Anhang."""
    k = kontakte._kontakt(fid, kid)
    m = k.get("kaltmail") or {}
    teil = m if welche == "erst" else (m.get("nachfassen") or {})
    if not str(teil.get("text") or "").strip():
        raise ValueError("Es gibt noch keine Kaltmail. Bitte zuerst entwerfen." if welche == "erst"
                         else "Es gibt noch keine Nachfass-Mail. Bitte zuerst entwerfen.")
    if not k.get("email"):
        raise ValueError(f"Für {k['name']} ist keine E-Mail-Adresse bekannt. Bitte über Hunter suchen oder eintragen.")
    ordner = _ordner()
    ordner.mkdir(parents=True, exist_ok=True)
    datei = _dateiname(fid, kid, welche)
    bid = (m.get("lebenslauf", "") if lebenslauf is None else lebenslauf) if welche == "erst" else ""
    (ordner / datei).write_bytes(mailentwurf.eml_bauen({"name": k["name"], "email": k["email"]}, teil.get("betreff", ""),
                                                       teil["text"], _anhang(bid)))
    teil = {**teil, "datei": datei, "an": k["email"], "erstellt": kontakte._jetzt(),
            **({"lebenslauf": bid} if welche == "erst" else {})}
    neu = teil if welche == "erst" else {**m, "nachfassen": teil}
    return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "kaltmail": neu})


def oeffnen(fid: str, kid: str, welche: str = "erst") -> Dict[str, Any]:
    """Baut den Entwurf neu (falls Adresse oder Text sich geändert haben) und öffnet ihn im Mailprogramm."""
    if welche not in ("erst", "nachfassen"):
        raise ValueError(f"Unbekannter Entwurf „{welche}“.")
    k = mail_entwurf(fid, kid, welche)
    m = k["kaltmail"]
    mailentwurf.datei_oeffnen(_ordner() / (m if welche == "erst" else m["nachfassen"])["datei"])
    return k
