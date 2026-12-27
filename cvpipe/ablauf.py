"""Ablauf je Firma: in welcher Reihenfolge LinkedIn-Anfrage und Bewerbung laufen, und was heute dran ist.

Drei Wege:
- parallel: Startup, Mittelstand, Forschung, unklar. Bewerbung und LinkedIn-Anfrage sofort, nichts wartet aufeinander.
- kontakt_zuerst: Scale-up, Konzern, Big Tech, Beratung. Erst die LinkedIn-Anfrage (Empfehlung zählt dort oft nur vor der
  Bewerbung), nach höchstens `kontakt_zuerst_tage` wird trotzdem beworben.
- initiativ: keine Ausschreibung. Erst LinkedIn-Anfrage, nach Annahme nachfassen, nach `initiativ_tage` ab der ersten LinkedIn-Anfrage die
  Initiativbewerbung über Formular oder Karriere-Adresse (initiativ_ablauf).
Personen werden nacheinander angeschrieben: die nächste erst, nach der ersten Kontaktfrist oder dem Nachfassen, höchstens
`max_kontakte` je Firma. Bei Topfirmen (topfirmen) sind es `max_kontakte_top`, davon `gleichzeitig_top` zur selben Zeit,
auch noch nach der Bewerbung, und Head-of-Leute oder Führung erst, wenn sonst niemand übrig ist. Eine Antwort (Kontakt
oder Firma) pausiert die Firma. Gespeichert wird nur Weg, Start und Verknüpfungen (suche/ablauf.json); was zu tun ist, rechnet `schritte` jedes Mal aus Kontakt- und Bewerbungsstatus.
Ausführen der automatischen Schritte: ablauf_lauf.vorbereiten.
LinkedIn-Wochenlimit (linkedin_limit): Solange pausiert ist, keine neuen Einladungen oder Personenrecherchen, und die
Bewerbung wartet auf keinen Kontakt mehr. Nachfassen bei schon kontaktierten Personen läuft weiter."""
from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import db, kontakte, linkedin_limit, mailweg, pipeline, sperrliste, suchprofil, topfirmen, treffer

SPERRE = threading.Lock()
WEGE = {"parallel": "Bewerbung und LinkedIn-Anfrage gleichzeitig", "kontakt_zuerst": "erst LinkedIn-Anfrage, dann Bewerbung",
        "initiativ": "erst LinkedIn-Anfrage, dann Initiativbewerbung"}
KONTAKT_ZUERST = {"scaleup", "konzern", "big_tech", "beratung"}
KONTAKTIERT = {"angefragt", "vernetzt", "gemailt", "geschrieben"}
ANTWORT = {"geantwortet", "gespraech"}
FIRMA_ANTWORTET = {"rueckmeldung", "gespraech"}
ENDE = {"abgelehnt": "Absage", "angebot": "Angebot", "zurueckgezogen": "zurückgezogen"}
STANDARD = {"kontakt_zuerst_tage": 4, "initiativ_tage": 14, "max_kontakte": 2,
            "max_kontakte_top": 4, "gleichzeitig_top": 2}


# ------------------------------------------------------------------ Einstellungen und Ablage

def cfg() -> Dict[str, Any]:
    a = {**STANDARD, **(db.config().get("ablauf") or {})}
    return {**{k: int(a[k]) for k in STANDARD}, "nachfassen_tage": int(treffer._cfg().get("nachfassen_tage", 7))}


def _pfad():
    return suchprofil.SUCHE / "ablauf.json"


def laden() -> Dict[str, Any]:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"firmen": {}}
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/ablauf.json ist beschädigt: {e}")
    return {"firmen": d.get("firmen") or {}}


def _schreiben(d: Dict[str, Any]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def _aendern(fid: str, aenderung: Callable[[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    with SPERRE:
        d = laden()
        if fid not in d["firmen"]:
            raise KeyError(fid)
        neu = aenderung(d["firmen"][fid])
        _schreiben({"firmen": {**d["firmen"], fid: neu}})
    return neu


def _jetzt() -> str:
    return datetime.now().isoformat(timespec="seconds")


# ------------------------------------------------------------------ Weg und Start

def weg_waehlen(firmentyp: str, initiativ: bool) -> Tuple[str, str]:
    if initiativ:
        return "initiativ", "keine Ausschreibung: erst eine Person fragen, dann Initiativbewerbung"
    if firmentyp in KONTAKT_ZUERST:
        return "kontakt_zuerst", "größere Firma: eine Empfehlung zählt oft nur vor der Bewerbung"
    return "parallel", "kleinere Firma: Bewerbung und LinkedIn-Anfrage am selben Tag, beides liest oft dieselbe Person"


def _typ_aus_bewerbung(bid: str) -> str:
    try:
        return str(json.loads((pipeline.ordner(bid) / "stelle.json").read_text(encoding="utf-8")).get("unternehmenstyp") or "")
    except (FileNotFoundError, ValueError, OSError):
        return ""


def ablauf_aus_warteschlange() -> bool:
    return bool({**STANDARD, "aus_warteschlange": True, **(db.config().get("ablauf") or {})}["aus_warteschlange"])


def starten(name: str, treffer_id: Optional[str] = None, bewerbung_id: Optional[str] = None,
            weg: Optional[str] = None, verfuegbarkeit: str = "") -> Dict[str, Any]:
    """Legt den Ablauf an oder ergänzt Stelle/Bewerbung an einem bestehenden. Gesperrte Firmen gehen nicht.
    Ein beendeter Ablauf fängt neu an, die alte Stelle und Bewerbung zählen dann nicht mehr.
    verfuegbarkeit: Zeitraum nur für diese Firma (z. B. aus der Warteschlange), geht in LinkedIn-Anfrage und Bewerbung."""
    name = (name or "").strip()
    if not name:
        raise ValueError("Bitte eine Firma angeben.")
    gesperrt = sperrliste.grund(name)
    if gesperrt:
        raise ValueError(f"{name} ist gesperrt ({gesperrt}).")
    if weg and weg not in WEGE:
        raise ValueError(f"Unbekannter Weg „{weg}“.")
    try:
        t = treffer.finden(treffer_id) if treffer_id else None
    except KeyError:
        raise ValueError("Die Stelle gibt es nicht mehr.")
    fid = suchprofil._slug(name)
    with SPERRE:
        d = laden()
        alt = d["firmen"].get(fid)
        if alt and not alt.get("beendet"):
            neu = {**alt, "treffer_id": alt.get("treffer_id") or treffer_id or "",
                   "bewerbung_id": bewerbung_id or alt.get("bewerbung_id", ""),
                   "verfuegbarkeit": verfuegbarkeit.strip() or alt.get("verfuegbarkeit", "")}
            neu = {**neu, "weg": weg, "weg_grund": "von Hand gewählt"} if weg else neu
        else:
            typ = ((t or {}).get("bewertung") or {}).get("firmentyp") or (_typ_aus_bewerbung(bewerbung_id) if bewerbung_id else "")
            gewaehlt, grund = weg_waehlen(typ, bool(t and t.get("typ") == "firma"))
            neu = {"id": fid, "name": name, "weg": weg or gewaehlt, "weg_grund": "von Hand gewählt" if weg else grund,
                   "firmentyp": typ, "treffer_id": treffer_id or "", "bewerbung_id": bewerbung_id or "",
                   "verfuegbarkeit": verfuegbarkeit.strip(), "gestartet": _jetzt(), "beendet": "", "fehler": ""}
        _schreiben({"firmen": {**d["firmen"], fid: neu}})
    return neu


def weg_setzen(fid: str, weg: str) -> Dict[str, Any]:
    if weg not in WEGE:
        raise ValueError(f"Unbekannter Weg „{weg}“.")
    return _aendern(fid, lambda e: {**e, "weg": weg, "weg_grund": "von Hand gewählt"})


def beenden(fid: str, grund: str = "") -> Dict[str, Any]:
    return _aendern(fid, lambda e: {**e, "beendet": grund.strip() or "von Hand beendet"})


def fortsetzen(fid: str) -> Dict[str, Any]:
    return _aendern(fid, lambda e: {**e, "beendet": ""})


# ------------------------------------------------------------------ Was ist dran?

def _zeit(iso: str) -> datetime:
    return datetime.fromisoformat(iso) if iso else datetime.now()


def _seit(k: Dict[str, Any]) -> datetime:
    return _zeit((k.get("verlauf") or [{}])[-1].get("zeit", ""))


def _erstkontakt(k: Dict[str, Any]) -> Optional[datetime]:
    return next((_zeit(v["zeit"]) for v in k.get("verlauf") or [] if v.get("status") in KONTAKTIERT and v.get("zeit")), None)


def person_zustand(k: Dict[str, Any], jetzt: datetime, tage: int) -> str:
    """frei, laeuft, nachfassen, nachgefasst, ohne_antwort, antwort oder abgelegt."""
    s = k.get("status")
    if s in ANTWORT or s in ("vorgeschlagen", "abgelegt"):
        return {"vorgeschlagen": "frei", "abgelegt": "abgelegt"}.get(s, "antwort")
    um = jetzt - _seit(k) >= timedelta(days=tage)
    if s == "angefragt" and um:
        return "ohne_antwort"  # Ohne Annahme keine LinkedIn-Nachricht senden.
    if s == "geschrieben":
        return "ohne_antwort" if um else "nachgefasst"
    return "nachfassen" if um else "laeuft"


def _s(art: str, text: str, auto: bool, **extra: Any) -> Dict[str, Any]:
    return {"art": art, "text": text, "auto": auto, **extra}


def _nachfassen(k: Dict[str, Any]) -> Dict[str, Any]:
    m = k.get("kaltmail") or {}
    if k.get("status") != "gemailt" or not m:
        n = k.get("nachrichten") or {}
        if k.get("status") == "vernetzt" and n.get("notiz") and not (n.get("nachfassen") or n.get("nachricht")):
            return _s("linkedin_entwerfen", f"LinkedIn-Nachricht für {k['name']} entwerfen", True, kontakt=k["id"])
        return _s("linkedin_nachfassen", f"{k['name']} auf LinkedIn nachfassen", False, kontakt=k["id"])
    if (m.get("nachfassen") or {}).get("text"):
        return _s("nachfassen_schicken", f"Nachfass-Mail an {k['name']} prüfen und abschicken", False, kontakt=k["id"])
    return _s("nachfassen_entwerfen", f"Nachfass-Mail an {k['name']} entwerfen", True, kontakt=k["id"])


def _notiz_bereit(k: Dict[str, Any]) -> bool:
    notiz = str((k.get("nachrichten") or {}).get("notiz") or "").strip()
    return bool(notiz) and kontakte.zeichen(notiz) <= 300


def _kette(k: Dict[str, Any]) -> Dict[str, Any]:
    kid, name = k["id"], k["name"]
    if _notiz_bereit(k):
        return _s("linkedin_vernetzen", f"{name} mit persönlicher Notiz auf LinkedIn einladen", False, kontakt=kid)
    if not k.get("person"):
        return _s("person_recherchieren", f"Persönlichen Aufhänger für {name} recherchieren", True, kontakt=kid)
    return _s("linkedin_entwerfen", f"LinkedIn-Notiz für {name} entwerfen", True, kontakt=kid)


def _mail_schritte(e: Dict[str, Any], firma: Dict[str, Any], personen: List[Dict[str, Any]], zustand: Dict[str, str],
                   c: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Mail-Weg bei LinkedIn-Pause (mailweg): eine Kaltmail je Firma mit Lebenslauf. Nicht bei Initiativbewerbungen,
    die schon selbst als Mail an eine Person gehen, und nicht, wenn schon jemand kontaktiert ist."""
    erlaubt = c.get("mail_nur")
    if (e["weg"] == "initiativ" or any(k.get("status") in KONTAKTIERT for k in personen)
            or (erlaubt is not None and e["id"] not in erlaubt)):
        return []
    frei = [k for k in personen if zustand[k["id"]] == "frei"]
    fertig = next((k for k in frei if (k.get("kaltmail") or {}).get("datei")), None)
    if fertig:
        return [_s("kaltmail_schicken", f"Kaltmail an {fertig['name']} prüfen und abschicken", False, kontakt=fertig["id"])]
    hunter = bool(c.get("hunter"))
    k = next((k for k in frei if mailweg.nutzbar(k, hunter)), None)
    if k is None:
        return ([_s("ersatz_finden", f"Ansprechperson bei {e['name']} über Hunter suchen", True)]
                if hunter and not firma.get("hunter_ersatz") and firma.get("domain") else [])
    if hunter and not mailweg.adresse_sicher(k) and firma.get("domain"):
        return [_s("email_finden", f"Adresse von {k['name']} über Hunter suchen", True, kontakt=k["id"])]
    if not k.get("email"):
        return []
    if not k.get("person"):
        return [_s("person_recherchieren", f"Persönlichen Aufhänger für {k['name']} recherchieren", True, kontakt=k["id"])]
    if not e.get("bewerbung_id"):
        return []  # die Kaltmail kommt mit dem Lebenslauf, also nach der Bewerbung
    return [_s("kaltmail_entwerfen", f"Kaltmail an {k['name']} mit Lebenslauf entwerfen", True, kontakt=k["id"])]


def _kontakt_schritte(e: Dict[str, Any], firma: Optional[Dict[str, Any]], beworben: bool, jetzt: datetime,
                      c: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[datetime], bool]:
    """Schritte rund um Personen, offene Fristen und ob der Kontaktweg zu ist (dann gleich bewerben)."""
    if firma is None:
        if c.get("linkedin_pause"):  # Ansprechpartner trotzdem suchen, für die Kaltmail statt LinkedIn
            return ([] if e["weg"] == "initiativ" else
                    [_s("kontakte_finden", f"Ansprechpartner bei {e['name']} finden", True)]), [], True
        return ([] if beworben and e["weg"] != "parallel" else
                [_s("kontakte_finden", f"Ansprechpartner bei {e['name']} finden", True)]), [], False
    personen = sorted(firma.get("kontakte") or [], key=lambda k: int(k.get("prioritaet") or 2))
    zustand = {k["id"]: person_zustand(k, jetzt, c["nachfassen_tage"]) for k in personen}
    schritte = [_nachfassen(k) for k in personen if zustand[k["id"]] == "nachfassen"]
    fristen = [_seit(k) + timedelta(days=c["nachfassen_tage"]) for k in personen if zustand[k["id"]] in ("laeuft", "nachgefasst")]
    if c.get("linkedin_pause"):  # Wochenlimit: niemanden neu einladen, Kaltmail statt Einladung, Bewerbung wartet nicht
        return [*_mail_schritte(e, firma, personen, zustand, c), *schritte], fristen, True
    top = bool(c.get("top"))
    hoechstens = c["max_kontakte_top"] if top else c["max_kontakte"]
    versucht = [k for k in personen if zustand[k["id"]] in ("laeuft", "nachfassen", "nachgefasst", "ohne_antwort")]
    plaetze = (c["gleichzeitig_top"] if top else 1) - sum(zustand[k["id"]] in ("laeuft", "nachfassen") for k in personen)
    # Adresse und Kaltmail haben schon Credits gekostet: die fertige Mail geht vor einer neuen LinkedIn-Einladung.
    fertig = next((k for k in personen if zustand[k["id"]] == "frei" and k.get("email")
                   and (k.get("kaltmail") or {}).get("datei")), None)
    if fertig and e["weg"] != "initiativ" and plaetze > 0 and len(versucht) < hoechstens:
        return [_s("kaltmail_schicken", f"Kaltmail an {fertig['name']} prüfen und abschicken", False,
                   kontakt=fertig["id"]), *schritte], fristen, False
    if plaetze <= 0 or len(versucht) >= hoechstens or (beworben and e["weg"] != "parallel" and not top):
        return schritte, fristen, False
    # Ohne belegten Aufhänger schreibt der Ablauf selbst keine Notiz; eine schon vorhandene Notiz ist eine bewusste Entscheidung.
    nutzbar = [k for k in personen if zustand[k["id"]] == "frei"
               and ((k.get("person") or {"tragfaehig": True}).get("tragfaehig") or _notiz_bereit(k))]
    if top:
        zweite_reihe = [k for k in nutzbar if k.get("ebene") not in topfirmen.RESERVE]
        if not firma.get("recherche_top") and len(versucht) + len(zweite_reihe) < hoechstens:
            schritte.append(_s("kontakte_ergaenzen", f"Weitere Ansprechpartner bei {e['name']} finden", True))
            nutzbar = zweite_reihe  # Head-of-Leute erst, wenn die weitere Suche niemand anderen bringt
            if not nutzbar:
                return schritte, fristen, False
    if not nutzbar:
        # Ohne belegten Bezug direkt zur Bewerbung. Keine Entscheidung über eine unbelegte Notiz nötig.
        return schritte, fristen, not versucht
    # Vorhandene Notizen zuerst. Der zweite Entwurf wartet bis zum Ende der ersten Kontaktfrist.
    nutzbar.sort(key=lambda k: (top and k.get("ebene") in topfirmen.RESERVE, not _notiz_bereit(k), not bool(k.get("person")),
                                not bool(k.get("linkedin_url")), int(k.get("prioritaet") or 2)))
    offen = hoechstens - len(versucht)
    jetzt_dran = [_kette(k) for k in nutzbar[:min(plaetze, offen)]]
    danach = [_kette(k) for k in nutzbar[plaetze:min(plaetze + 1, offen)]]
    if any(s["auto"] for s in jetzt_dran):
        danach = []
    return [*jetzt_dran, *schritte, *(s for s in danach if s["auto"])], fristen, False


def _formular_fertig(bew: Optional[Dict[str, Any]]) -> bool:
    """Ein echtes Bewerbungsformular ist ausgefüllt: Unterlagen hochgeladen oder eine Freitextfrage beantwortet.
    Nur Kontaktdaten reichen nicht, das ist oft eine Anmeldung oder ein Newsletter vor der eigentlichen Bewerbung."""
    stand = (bew or {}).get("formular_stand") or {}
    return stand.get("status") == "bereit" and any(
        w.get("datei") or (w.get("art") == "langtext" and w.get("wert")) for w in stand.get("werte") or [])


def _bewerbung_schritt(e: Dict[str, Any], bew: Optional[Dict[str, Any]], firma: Optional[Dict[str, Any]], zu: bool,
                       jetzt: datetime, c: Dict[str, Any]) -> Tuple[List[Dict[str, Any]], List[datetime]]:
    if e.get("bewerbung_id") and (bew or {}).get("status", "entwurf") != "entwurf":
        return [], []
    start = _zeit(e.get("gestartet", ""))
    if e["weg"] == "kontakt_zuerst":
        ab = start + timedelta(days=c["kontakt_zuerst_tage"])
    elif e["weg"] == "initiativ":
        erste = [t for t in (_erstkontakt(k) for k in (firma or {}).get("kontakte") or []) if t]
        ab = (min(erste) if erste else start) + timedelta(days=c["initiativ_tage"])
    else:
        ab = start
    if not (e["weg"] == "parallel" or zu or jetzt >= ab):
        return [], [ab]
    if ((bew or {}).get("formular_stand") or {}).get("in_arbeit"):  # Formular wird gerade neu ausgefüllt: erst danach zeigen
        return [], []
    if e.get("bewerbung_id"):  # z. B. aus der Warteschlange schon fertig: abschicken erst jetzt
        return [_s("bewerbung_abschicken", "Bewerbung prüfen und abschicken", False, bewerbung=e["bewerbung_id"],
                   formular=(bew or {}).get("formular", ""), quelle=(bew or {}).get("quelle", ""),
                   mail=bool((bew or {}).get("mail")), formular_fertig=_formular_fertig(bew))], []
    text = "Initiativbewerbung erstellen" if e["weg"] == "initiativ" else "Bewerbung erstellen"
    return [_s("bewerbung_erstellen", text, True)], []


def schritte(e: Dict[str, Any], firma: Optional[Dict[str, Any]], bew: Optional[Dict[str, Any]], jetzt: datetime,
             c: Dict[str, Any]) -> Dict[str, Any]:
    """Zustand (aktiv, pausiert, fertig, gesperrt), die jetzt fälligen Schritte und die nächste Frist (Datum)."""
    def ergebnis(zustand: str, liste: List[Dict[str, Any]], hinweis: str, fristen: List[datetime] = ()) -> Dict[str, Any]:
        return {"zustand": zustand, "schritte": liste, "hinweis": hinweis,
                "frist": min(fristen).date().isoformat() if fristen else None}
    if c.get("gesperrt"):
        return ergebnis("gesperrt", [], f"Gesperrt: {c['gesperrt']}")
    if e.get("beendet"):
        return ergebnis("fertig", [], f"Beendet: {e['beendet']}")
    status = (bew or {}).get("status", "entwurf") if e.get("bewerbung_id") else ""
    if status in ENDE:
        return ergebnis("fertig", [], f"Bewerbung: {ENDE[status]}")
    antwort = [k for k in (firma or {}).get("kontakte") or [] if k.get("status") in ANTWORT]
    if antwort or status in FIRMA_ANTWORTET:
        wer = antwort[0]["name"] if antwort else "Die Firma"
        return ergebnis("pausiert", [_s("antwort", f"{wer} hat geantwortet. Antwort selbst bearbeiten, der Ablauf pausiert",
                                        False, kontakt=antwort[0]["id"] if antwort else "", bewerbung=e.get("bewerbung_id", ""))],
                        "Pausiert wegen Antwort")
    k_schritte, fristen, zu = _kontakt_schritte(e, firma, status == "abgeschickt", jetzt, c)
    b_schritte, b_fristen = _bewerbung_schritt(e, bew, firma, zu, jetzt, c)
    alle, fristen = k_schritte + b_schritte, fristen + b_fristen
    if alle:
        hinweis = ""
    elif fristen:
        hinweis = f"Nächster Schritt am {min(fristen).strftime('%d.%m.')}"
    else:
        hinweis = "Alles erledigt, jetzt auf eine Antwort warten"
    return ergebnis("aktiv", alle, hinweis, fristen)


# ------------------------------------------------------------------ Übersicht

def _bewerbung_meta(bid: str) -> Optional[Dict[str, Any]]:
    if not bid:
        return None
    try:
        return pipeline.meta(bid)
    except (FileNotFoundError, KeyError, ValueError):
        return {"status": "zurueckgezogen"}  # gelöscht: nicht mehr verfolgen


RANG = {"aktiv": 0, "pausiert": 1, "gesperrt": 2, "fertig": 3}


def bewerten(e: Dict[str, Any], kont: Dict[str, Any], c: Dict[str, Any], jetzt: datetime) -> Dict[str, Any]:
    pause = c["linkedin_pause"] if "linkedin_pause" in c else linkedin_limit.pausiert(jetzt)
    hunter = c["hunter"] if "hunter" in c else pause and mailweg.bereit(jetzt)
    mail_nur = c["mail_nur"] if "mail_nur" in c else mailweg.nur()
    top = topfirmen.ist_top(e["name"])
    r = schritte(e, kont.get(e["id"]), _bewerbung_meta(e.get("bewerbung_id", "")), jetzt,
                 {**c, "gesperrt": sperrliste.grund(e["name"]), "linkedin_pause": pause, "hunter": hunter,
                  "mail_nur": mail_nur, "top": top})
    return {**e, **r, "top": top}


def uebersicht(jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    jetzt = jetzt or datetime.now()
    c, kont = cfg(), kontakte.laden()
    linkedin = linkedin_limit.stand(jetzt)
    c = {**c, "linkedin_pause": linkedin["pause"], "hunter": linkedin["pause"] and mailweg.bereit(jetzt),
         "mail_nur": mailweg.nur()}
    firmen = [bewerten(e, kont, c, jetzt) for e in laden()["firmen"].values()]
    test = set(c["mail_nur"] or [])  # Testfirmen des Mail-Wegs oben, damit die Ergebnisse gleich zu sehen sind
    firmen.sort(key=lambda f: (f["id"] not in test, RANG[f["zustand"]], not f["schritte"], all(s["auto"] for s in f["schritte"]),
                               not f["top"], f["frist"] or "9999", f["name"].lower()))
    return {"firmen": firmen, "wege": WEGE, "gesperrt": sperrliste.liste(), "fristen": {k: c[k] for k in STANDARD},
            "linkedin": linkedin,
            "heute": sum(1 for f in firmen if f["zustand"] == "aktiv" for s in f["schritte"] if not s["auto"]),
            "vorbereitbar": sum(1 for f in firmen if any(s["auto"] for s in f["schritte"]))}
