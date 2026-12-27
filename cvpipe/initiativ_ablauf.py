"""Initiativbewerbung aus der Warteschlange: aus Firmenname und Website eine fertige Bewerbung mit Mail-Entwurf.

1. Firma als Initiativ-Treffer anlegen, Steckbrief aus dem Text der Website (ein kleiner Claude-Aufruf, nur wenn keiner da ist).
2. Bewerbungsweg: Hat das Bewerbungssystem der Firma eine allgemeine Bewerbung („General Application“), ist das
   Formular der Weg. Dann gibt es keinen Mail-Entwurf, nur Lebenslauf und Anschreiben zum Hochladen.
3. Sonst Ansprechpartner über die Kontakt-Recherche (vorhandene Kontakte werden wiederverwendet); für eine Bewerbung
   zählen Talent/People und Teamleads vor Werkstudenten und der Geschäftsführung.
4. Bewerbung wie in der Warteschlange (Lebenslauf übernehmen oder neu), immer mit Anschreiben, Lead „initiativ“.
5. Mail-Entwurf (.eml mit Bewerbungsmappe), den man in Apple Mail prüft und selbst abschickt.
Jeder Schritt ist wiederholbar: Nach einem Limit-Abbruch setzt der nächste Lauf auf dem Vorhandenen auf."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlsplit

from . import (ablauf as firmen_ablauf, db, firmen, firmenprofile, initiativ, kontakte, llm, mailentwurf, pipeline,
               prompts_firmen, quellen, stelle as stelle_mod, suchprofil, treffer)

Fortschritt = Callable[[str], None]
KATEGORIE = "warteschlange"
FORMULAR = re.compile(r"general (application|interest)|open application|initiativ|spontan|talent (pool|community)|"
                      r"don.?t see|not seeing|future opportunit", re.IGNORECASE)
TALENT = re.compile(r"talent|recruit|people|\bhr\b|human resources|personal|hiring|founder.?s? associate|chief of staff",
                    re.IGNORECASE)
EBENE_RANG = {"leitung": 1, "teamlead": 1, "mitarbeiter": 2, "fuehrung": 3, "werkstudent": 4}
KARRIERE_PFADE = ("", "/careers", "/jobs", "/karriere")


def name_aus_url(url: str) -> str:
    """https://www.muster-robotik.de → „Muster Robotik“ (Ersatz, wenn die Zeile keinen Namen nennt)."""
    host = urlsplit(url if "//" in url else "https://" + url).netloc.lower().removeprefix("www.")
    return " ".join(w.capitalize() for w in re.split(r"[-_]", host.split(".")[0]) if w) or "Firma"


def formular_aus_stellen(stellen: List[Dict[str, Any]]) -> str:
    return next((s["url"] for s in stellen if s.get("url") and FORMULAR.search(s.get("titel") or "")), "")


def empfaenger_waehlen(liste: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Wer bekommt die Bewerbung: nur mit Adresse; Talent/People zuerst, dann Leitung, Team, Führung, Werkstudenten."""
    mit_adresse = [k for k in liste if (k.get("email") or "").strip()]
    if not mit_adresse:
        return None
    def rang(k: Dict[str, Any]) -> Tuple[int, int, int]:
        ebene = 0 if TALENT.search(k.get("rolle") or "") else EBENE_RANG.get(k.get("ebene") or "", 2)
        return ebene, int(k.get("email_quelle") != "oeffentlich"), int(k.get("prioritaet") or 2)
    return min(mit_adresse, key=rang)


# ------------------------------------------------------------------ Schritte

def _steckbrief(name: str, website: str, fp: Fortschritt) -> Dict[str, Any]:
    vorhanden = firmenprofile.finden(name)
    if vorhanden and vorhanden.get("kurz"):
        return vorhanden
    fp(f"Steckbrief für {name} wird aus der Website erstellt …")
    try:
        text = stelle_mod.laden(website)["text"][:4000]
    except (stelle_mod.StellenFehler, KeyError):
        text = ""
    paket = [{"name": name, "text": f"Text der Website {website}:\n{text}" if text else f"Website: {website}"}]
    r = llm.aufrufen(prompts_firmen.ergaenzen(paket), prompts_firmen.ERGAENZEN_SCHEMA, prompts_firmen.ERGAENZEN_SYSTEM,
                     db.modell("suche"), schritt="suche_firmeninfo", effort=db.effort("suche"))
    f = next((x for x in r.get("firmen") or [] if str(x.get("nr")) == "1"), {})
    return firmenprofile.setzen(name, {**f, "website": website}, "website" if text else "modellwissen") or {}


def _treffer(name: str, website: str, profil: Dict[str, Any]) -> Dict[str, Any]:
    schl = firmenprofile.schluessel(name)
    def finden() -> Optional[Dict[str, Any]]:
        return next((t for t in treffer.liste() if t.get("typ") == "firma" and firmenprofile.schluessel(t.get("firma", "")) == schl), None)
    t = finden()
    if t:
        return t
    neu = {**quellen.neu_treffer(quelle="initiativ", extern_id=schl, titel=initiativ.TITEL, firma=name, url=website,
                                 ort=profil.get("ort", ""), kurztext=profil.get("kurz", "")), "typ": "firma"}
    treffer.aufnehmen([neu], KATEGORIE)
    return finden() or neu


def _karriere(name: str, website: str, fp: Fortschritt) -> Dict[str, Any]:
    """Firma auf der Merkliste (mit Bewerbungssystem, wenn es sich finden lässt)."""
    fid = suchprofil._slug(name)
    vorhanden = next((f for f in firmen.liste() if f["id"] == fid), None)
    if vorhanden:
        return vorhanden
    fp(f"Karriereseite von {name} wird gesucht …")
    basis = website.rstrip("/")
    url = next((basis + p for p in KARRIERE_PFADE if firmen.erkennen(basis + p)[0]), website)
    try:
        return firmen.hinzufuegen(name, url, quelle="initiativ", website=website, raten=True, kategorie=KATEGORIE)
    except ValueError:
        return {}


def _stellen(merk: Dict[str, Any]) -> List[Dict[str, Any]]:
    adapter = quellen.FIRMEN_ADAPTER.get(merk.get("ats") or "")
    if not adapter or not merk.get("kennung"):
        return []
    try:
        return adapter(merk["kennung"], merk.get("name", ""))
    except quellen.QuellenFehler:
        return []


def _kontakt(name: str, tid: str, fp: Fortschritt, ausser: Tuple[str, ...] = ()) -> Tuple[str, Optional[Dict[str, Any]]]:
    """ausser: Kontakt-IDs, die nicht Empfänger sein sollen (z. B. schon per Kaltmail ohne Antwort angeschrieben)."""
    fid = suchprofil._slug(name)
    def waehlen(f: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return empfaenger_waehlen([k for k in f.get("kontakte") or [] if k.get("id") not in ausser])
    firma = kontakte.laden().get(fid)
    if not firma or not waehlen(firma):
        firma = kontakte.recherchieren(name, fp, treffer_id=tid)
    return firma.get("id", fid), waehlen(firma)


def _empfaenger_text(k: Optional[Dict[str, Any]]) -> str:
    if not k:
        return "Mail-Entwurf ohne Empfänger: keine Adresse gefunden, bitte selbst eintragen."
    vermutet = " (Adresse vermutet aus dem Firmenmuster, bitte prüfen)" if k.get("email_quelle") != "oeffentlich" else ""
    rolle = f", {k['rolle']}" if k.get("rolle") else ""
    return f"Mail-Entwurf an {k['name']}{rolle}{vermutet} liegt bereit."


# ------------------------------------------------------------------ Ablauf

def ablauf(name: str, website: str, fp: Fortschritt = lambda _: None, verfuegbarkeit: str = "",
           ausser: Tuple[str, ...] = ()) -> Tuple[str, str]:
    """Gibt (Bewerbungs-ID, Hinweis für die Warteschlange) zurück. llm.LimitErreicht geht nach außen (Warteschlange)."""
    name = (name or "").strip() or name_aus_url(website)
    profil = _steckbrief(name, website, fp)
    t = _treffer(name, website, profil)
    formular = formular_aus_stellen(_stellen(_karriere(name, website, fp)))
    fid, kontakt = ("", None) if formular else _kontakt(name, t["id"], fp, tuple(ausser))
    lead = {"art": "initiativ", "details": kontakte.lead_text(fid, kontakt["id"]) if kontakt else ""}
    bid = pipeline.bewerbung_aus_vorlage(url=website, text=initiativ.bewerbungstext(t, verfuegbarkeit=verfuegbarkeit), fp=fp,
                                         anschreiben="immer", verfuegbarkeit=verfuegbarkeit, lead=lead,
                                         sprache=initiativ.sprache(t))
    treffer.bewerbung_setzen(t["id"], bid)
    if formular:
        m = pipeline.meta(bid)
        pipeline._meta_speichern(pipeline.ordner(bid), {**m, "formular": formular})
        return bid, f"Bewerbung über das Formular der Firma: {formular}"
    an = {"name": kontakt["name"], "email": kontakt["email"], "quelle": kontakt.get("email_quelle", ""),
          "rolle": kontakt.get("rolle", "")} if kontakt else None
    try:
        mailentwurf.erstellen(bid, fp, an=an)
    except ValueError as e:  # z. B. kein PDF möglich: Bewerbung steht, Entwurf lässt sich in der Bewerbung neu bauen
        return bid, f"Mail-Entwurf fehlt ({e})"
    return bid, _empfaenger_text(kontakt)


def in_ablauf(name: str, website: str, fp: Fortschritt = lambda _: None, verfuegbarkeit: str = "") -> Tuple[str, str]:
    """Initiativ nach dem Ablauf je Firma: nur Steckbrief, Treffer und Karriereseite jetzt, dann Ablauf „initiativ“
    (erst LinkedIn-Anfrage, Bewerbung nach Frist über `ablauf`). Gibt (Firmenname, Hinweis) zurück."""
    name = (name or "").strip() or name_aus_url(website)
    profil = _steckbrief(name, website, fp)
    t = _treffer(name, website, profil)
    _karriere(name, website, fp)
    firmen_ablauf.starten(name, treffer_id=t["id"], weg="initiativ", verfuegbarkeit=verfuegbarkeit)
    tage = firmen_ablauf.cfg()["initiativ_tage"]
    return name, f"Im Ablauf (Reiter Heute): erst LinkedIn-Anfrage, Initiativbewerbung nach {tage} Tagen ohne Antwort."
