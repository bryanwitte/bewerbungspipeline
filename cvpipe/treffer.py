"""Treffer der Stellensuche: Suchlauf je Kategorie, Entdoppeln, harte Filter und Ablage in suche/treffer.json.

Alles hier läuft ohne KI. Die Bewertung der Treffer (Phase 3) baut auf dieser Liste auf.
Ein Treffer, den mehrere Quellen liefern (z. B. LinkedIn und Arbeitsagentur), wird zu einem Eintrag mit
mehreren Quellen zusammengeführt. Status und Kategorien bleiben bei neuen Suchläufen erhalten.
"""
from __future__ import annotations

import json
import re
import threading
from datetime import date, datetime
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import db, firmen, quellen, suchprofil

Fortschritt = Callable[[str], None]
SPERRE = threading.Lock()

STATUS = ("neu", "gemerkt", "ausgeblendet")
URTEILE = ("top", "like", "dislike", "")  # top = sehr interessant: gemerkt und beim Lernen stärker gewichtet
MAX_LAEUFE = 30
STANDARD = {"quellen": ["arbeitsagentur", "arbeitnow", "firmen"], "max_alter_tage": 45,
            "paket_groesse": 25, "max_treffer_pro_lauf": 100}
GRUENDE = {
    "begriff": "Titel passt zu keinem Suchbegriff", "ausschluss": "enthält ein Ausschlusswort",
    "alter": "zu alt", "art": "falsche Art (z. B. Werkstudent statt Praktikum)", "erfahrung": "Senior- oder Leitungsrolle",
    "umfang": "falscher Umfang", "ort": "Ort passt nicht", "eintritt": "Start zu spät",
}
ORT_ALIASE = {
    "münchen": ["munich", "muenchen"], "köln": ["cologne", "koeln"], "nürnberg": ["nuremberg", "nuernberg"],
    "düsseldorf": ["duesseldorf", "dusseldorf"], "deutschland": ["germany"], "wien": ["vienna"],
    "zürich": ["zurich", "zuerich"], "remote": ["remote"],
}
SENIOR = re.compile(r"\b(senior|sr\.?|lead|head of|principal|director|vp|vice president|leiter|leiterin|leitung|teamlead)\b",
                    re.IGNORECASE)
GENDER = re.compile(r"\((?:[^)]*\b(?:m|w|f|d|x|gn|mwd|all genders?|alle geschlechter|div)\b[^)]*)\)|\bm/w/d\b|\bw/m/d\b",
                    re.IGNORECASE)
RECHTSFORM = re.compile(r"\b(gmbh|ag|se|kg|co|inc|ltd|ug|gbr|kgaa|mbh|haftungsbeschränkt|llc|bv|sas)\b")


def _cfg() -> Dict[str, Any]:
    return {**STANDARD, **(db.config().get("suche") or {})}


def _heute() -> date:
    return date.today()


def _pfad():
    return suchprofil.SUCHE / "treffer.json"


# ------------------------------------------------------------------ Vergleichen

def normal(text: str) -> str:
    t = GENDER.sub(" ", (text or "").lower()).replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9äöüß]+", " ", t).strip()


def schluessel(titel: str, firma: str) -> str:
    firma_kurz = re.sub(r"\s+", " ", RECHTSFORM.sub(" ", normal(firma))).strip()
    return f"{normal(titel)}|{firma_kurz}"


def _gleich(a: str, b: str) -> bool:
    """Wort gleich bis auf ein Plural-s (founder/founders)."""
    return a == b or a.rstrip("s") == b.rstrip("s")


def passt_begriff(titel: str, begriffe: List[str]) -> bool:
    """Alle Wörter eines Suchbegriffs kommen im Titel vor (Reihenfolge egal)."""
    woerter = normal(titel).split()
    for b in begriffe:
        teile = normal(b).split()
        if teile and all(any(_gleich(t, w) for w in woerter) for t in teile):
            return True
    return False


# ------------------------------------------------------------------ Harte Filter

def _ort_passt(t: Dict[str, Any], h: Dict[str, Any]) -> bool:
    ort = (t.get("ort") or "").lower()
    remote_ok = t.get("remote") is True or "remote" in ort
    if h["remote"] == "nur":
        return remote_ok
    if not h["orte"] or not ort or (remote_ok and h["remote"] != "nein"):
        return True
    for o in h["orte"]:
        o = o.lower()
        if o == "deutschland" and t.get("quelle") == "arbeitsagentur":
            return True
        if any(n in ort for n in [o, *ORT_ALIASE.get(o, [])]):
            return True
    return False


def filtern(t: Dict[str, Any], profil: Dict[str, Any], heute: date, max_alter: int) -> Optional[str]:
    """Grund, warum der Treffer rausfällt, oder None. Unbekannte Angaben lassen den Treffer durch."""
    h = profil["hart"]
    text = f"{t.get('titel', '')} {t.get('firma', '')}".lower()
    if any(w.lower() in text for w in h["ausschluss"]):
        return "ausschluss"
    if t.get("veroeffentlicht") and t.get("quelle") not in quellen.FIRMEN_ADAPTER:  # Karriereseiten zeigen nur offene Stellen
        try:
            if (heute - date.fromisoformat(t["veroeffentlicht"])).days > max_alter:
                return "alter"
        except ValueError:
            pass
    if h["arten"] and t.get("art") and t["art"] not in h["arten"]:
        return "art"
    if h["arten"] and "festanstellung" not in h["arten"] and SENIOR.search(t.get("titel", "")):
        return "erfahrung"
    if h["umfang"] != "egal" and t.get("umfang") and t["umfang"] != h["umfang"]:
        return "umfang"
    if not _ort_passt(t, h):
        return "ort"
    if h["start_spaetestens"] and t.get("eintritt") and t["eintritt"] > h["start_spaetestens"]:
        return "eintritt"
    return None


# ------------------------------------------------------------------ Ablage

def laden() -> Dict[str, Any]:
    try:
        d = json.loads(_pfad().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"treffer": {}, "laeufe": []}
    except json.JSONDecodeError as e:
        raise ValueError(f"suche/treffer.json ist beschädigt: {e}")
    return {"treffer": d.get("treffer") or {}, "laeufe": d.get("laeufe") or []}


def _schreiben(d: Dict[str, Any]) -> None:
    p = _pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(p)


def liste(kategorie: Optional[str] = None, status: Optional[str] = None) -> List[Dict[str, Any]]:
    out = [t for t in laden()["treffer"].values()
           if (not kategorie or kategorie in t.get("kategorien", [])) and (not status or t.get("status") == status)]
    return sorted(out, key=lambda t: (t.get("veroeffentlicht") or "", t.get("gefunden") or ""), reverse=True)


def _aendern(tid: str, aenderung: Callable[[Dict[str, Any]], Dict[str, Any]]) -> Dict[str, Any]:
    """Ändert einen Treffer (über seine id) unter der Sperre und gibt die neue Fassung zurück."""
    with SPERRE:
        d = laden()
        key = next((k for k, t in d["treffer"].items() if t["id"] == tid), None)
        if key is None:
            raise KeyError(tid)
        neu = aenderung(d["treffer"][key])
        _schreiben({**d, "treffer": {**d["treffer"], key: neu}})
    return neu


def finden(tid: str) -> Dict[str, Any]:
    t = next((t for t in laden()["treffer"].values() if t["id"] == tid), None)
    if t is None:
        raise KeyError(tid)
    return t


def status_setzen(tid: str, status: str) -> Dict[str, Any]:
    if status not in STATUS:
        raise ValueError(f"Unbekannter Status „{status}“.")
    return _aendern(tid, lambda t: {**t, "status": status})


def urteil_setzen(tid: str, urteil: str, grund: str = "") -> Dict[str, Any]:
    """top und like merken den Treffer (top als besonders interessant), dislike blendet ihn aus, leer nimmt zurück."""
    if urteil not in URTEILE:
        raise ValueError(f"Unbekanntes Urteil „{urteil}“.")
    status = {"top": "gemerkt", "like": "gemerkt", "dislike": "ausgeblendet", "": "neu"}[urteil]
    jetzt = datetime.now().isoformat(timespec="seconds")
    return _aendern(tid, lambda t: {**t, "urteil": urteil or None, "urteil_grund": grund.strip() if urteil else "",
                                    "urteil_zeit": jetzt if urteil else None, "status": status})


def bewertungen_setzen(bewertungen: Dict[str, Dict[str, Any]]) -> None:
    """Bewertungen mehrerer Treffer auf einmal speichern (id → Bewertung)."""
    with SPERRE:
        d = laden()
        alle = {k: ({**t, "bewertung": bewertungen[t["id"]]} if t["id"] in bewertungen else t) for k, t in d["treffer"].items()}
        _schreiben({**d, "treffer": alle})


def bewerbung_setzen(tid: str, bid: str) -> Dict[str, Any]:
    return _aendern(tid, lambda t: {**t, "bewerbung": bid, "status": "gemerkt" if t.get("status") == "neu" else t.get("status")})


def vorlieben(anzahl: int = 10, ausser: Tuple[str, ...] = ()) -> Dict[str, List[Dict[str, str]]]:
    """Die letzten Likes und Dislikes, kurz gefasst für den Bewertungs-Prompt (ohne die Treffer in „ausser“)."""
    mit_urteil = sorted((t for t in laden()["treffer"].values() if t.get("urteil") and t["id"] not in ausser),
                        key=lambda t: t.get("urteil_zeit") or "", reverse=True)

    def kurz(arten: Tuple[str, ...]) -> List[Dict[str, Any]]:
        return [{"titel": t["titel"], "firma": t["firma"], "grund": t.get("urteil_grund") or "", "top": t["urteil"] == "top"}
                for t in mit_urteil if t["urteil"] in arten][:anzahl]
    return {"gefallen": kurz(("top", "like")), "nicht_gefallen": kurz(("dislike",))}


def laeufe() -> List[Dict[str, Any]]:
    return laden()["laeufe"]


# ------------------------------------------------------------------ Suchlauf

def _je_begriff(name: str, begriffe: List[str], fn: Callable[[str], List[Dict[str, Any]]],
                fp: Fortschritt) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    fehler: List[str] = []
    for b in begriffe:
        fp(f"{name}: „{b}“ …")
        try:
            out += fn(b)
        except quellen.QuelleGesperrt as e:
            fehler.append(str(e))
            break  # gesperrt: restliche Begriffe gar nicht erst versuchen
        except quellen.QuellenFehler as e:
            fehler.append(f"{b}: {e}")
    return out, {"roh": len(out), "fehler": "; ".join(fehler) or None}


def _firmen(fp: Fortschritt) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    fehler: List[str] = []
    for f in firmen.liste():
        adapter = quellen.FIRMEN_ADAPTER.get(f.get("ats") or "")
        if not adapter:
            continue
        fp(f"Karriereseite {f['name']} …")
        try:
            out += [{**t, "_firma_quelle": True} for t in adapter(f["kennung"], f["name"])]
        except quellen.QuellenFehler as e:
            fehler.append(f"{f['name']}: {e}")
    return out, {"roh": len(out), "fehler": "; ".join(fehler) or None}


def _sammeln(begriffe: List[str], arten: List[str], cfg: Dict[str, Any],
             fp: Fortschritt) -> Tuple[List[Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    roh: List[Dict[str, Any]] = []
    bericht: Dict[str, Dict[str, Any]] = {}
    aktiv = cfg.get("quellen") or []
    if "arbeitsagentur" in aktiv:
        r, bericht["arbeitsagentur"] = _je_begriff("Arbeitsagentur", begriffe, lambda b: quellen.arbeitsagentur(b, arten, cfg), fp)
        roh += r
    if "arbeitnow" in aktiv:
        fp("Arbeitnow …")
        try:
            r = quellen.arbeitnow(cfg)
            bericht["arbeitnow"] = {"roh": len(r), "fehler": None}
            roh += r
        except quellen.QuellenFehler as e:
            bericht["arbeitnow"] = {"roh": 0, "fehler": str(e)}
    if "linkedin" in aktiv:
        r, bericht["linkedin"] = _je_begriff("LinkedIn", begriffe, lambda b: quellen.linkedin(b, cfg), fp)
        roh += r
    if "firmen" in aktiv:
        r, bericht["firmen"] = _firmen(fp)
        roh += r
    eindeutig = list({t["id"]: t for t in roh}.values())  # gleiche Stelle aus mehreren Suchbegriffen
    return eindeutig, bericht


def _zusammenfuehren(alt: Optional[Dict[str, Any]], t: Dict[str, Any], kategorie: str, jetzt: str) -> Dict[str, Any]:
    quelle = {"quelle": t["quelle"], "id": t["id"], "url": t["url"]}
    if alt is None:
        basis = {k: v for k, v in t.items() if not k.startswith("_")}
        return {**basis, "quellen": [quelle], "kategorien": [kategorie], "status": "neu", "gefunden": jetzt, "gesehen": jetzt}
    quellen_alt = alt.get("quellen") or []
    ergaenzt = {k: alt.get(k) or t.get(k) for k in ("ort", "art", "umfang", "eintritt", "veroeffentlicht", "kurztext")}
    return {**alt, **ergaenzt, "remote": alt.get("remote") if alt.get("remote") is not None else t.get("remote"),
            "quellen": quellen_alt + ([quelle] if all(q["id"] != t["id"] for q in quellen_alt) else []),
            "kategorien": alt.get("kategorien", []) + ([kategorie] if kategorie not in alt.get("kategorien", []) else []),
            "gesehen": jetzt}


def _quell_ids(t: Dict[str, Any]) -> set:
    return {q["id"] for q in t.get("quellen") or []} | {t["id"]}


def _verschmelzen(a: Dict[str, Any], b: Dict[str, Any]) -> Dict[str, Any]:
    """Zwei Einträge derselben Anzeige zu einem. Urteil, Status und Bewerbung kommen vom bearbeiteten Eintrag,
    Titel und Firma vom zuletzt gefundenen (z. B. „Stealth Startup“ → echter Firmenname)."""
    rang = lambda t: (bool(t.get("bewerbung")), bool(t.get("urteil")), t.get("urteil_zeit") or "", t.get("status") != "neu")
    basis, rest = (a, b) if rang(a) >= rang(b) else (b, a)
    neuer = max(a, b, key=lambda t: t.get("gefunden") or "")
    quellen_alle = list({q["id"]: q for q in (rest.get("quellen") or []) + (basis.get("quellen") or [])}.values())
    return {**rest, **basis, "titel": neuer["titel"], "firma": neuer["firma"], "quellen": quellen_alle,
            "kategorien": list(dict.fromkeys((basis.get("kategorien") or []) + (rest.get("kategorien") or []))),
            "bewertung": basis.get("bewertung") or rest.get("bewertung"),
            "gesehen": max(a.get("gesehen") or "", b.get("gesehen") or "")}


def entdoppeln(alle: Dict[str, Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Einträge mit gleicher Quell-ID (gleiche Anzeige, aber neuer Titel oder Firmenname) zusammenführen.
    Sonst trifft ein Urteil nur einen der beiden und der andere taucht beim Sichten immer wieder auf."""
    erg: Dict[str, Dict[str, Any]] = {}
    nach_id: Dict[str, str] = {}
    for k, t in alle.items():
        treffer_key = next((nach_id[i] for i in _quell_ids(t) if i in nach_id), None)
        if treffer_key is None:
            erg[k] = t
        else:
            neu = _verschmelzen(erg.pop(treffer_key), t)
            k = schluessel(neu["titel"], neu["firma"])
            k = k if k not in erg else treffer_key
            erg[k] = neu
        for i in _quell_ids(erg[k]):
            nach_id[i] = k
    return erg


def _key_fuer(alle: Dict[str, Dict[str, Any]], t: Dict[str, Any]) -> str:
    """Bekannte Anzeige (gleiche Quell-ID) behält ihren Eintrag, auch wenn sich Titel oder Firma geändert haben."""
    return next((k for k, alt in alle.items() if t["id"] in _quell_ids(alt)), None) or schluessel(t["titel"], t["firma"])


def _firma_aktualisieren(alle: Dict[str, Dict[str, Any]], key: str, t: Dict[str, Any]) -> str:
    """Gleiche Anzeige unter neuem Titel/Firmennamen: neuen Namen übernehmen und den Eintrag umschlüsseln."""
    alt = alle.get(key)
    if alt is None or (alt["titel"], alt["firma"]) == (t["titel"], t["firma"]) or t["id"] not in _quell_ids(alt):
        return key
    if t["id"] != alt["id"] and schluessel(alt["titel"], alt["firma"]) == schluessel(t["titel"], t["firma"]):
        return key
    neu_key = schluessel(t["titel"], t["firma"])
    if neu_key != key and neu_key in alle:
        return key
    alle[neu_key] = {**alle.pop(key), "titel": t["titel"], "firma": t["firma"]}
    return neu_key


def aufnehmen(eintraege: List[Dict[str, Any]], kategorie: str,
              bewertungen: Optional[Dict[str, Dict[str, Any]]] = None) -> int:
    """Fertige Treffer direkt aufnehmen (z. B. Firmen aus der Firmensuche), samt Bewertung. Gibt die Zahl neuer zurück."""
    jetzt = datetime.now().isoformat(timespec="seconds")
    bewertungen = bewertungen or {}
    with SPERRE:
        d = laden()
        alle = entdoppeln(dict(d["treffer"]))
        neu = 0
        for t in eintraege:
            key = _firma_aktualisieren(alle, _key_fuer(alle, t), t)
            neu += key not in alle
            eintrag = _zusammenfuehren(alle.get(key), t, kategorie, jetzt)
            if t["id"] in bewertungen and not eintrag.get("bewertung"):
                eintrag = {**eintrag, "bewertung": bewertungen[t["id"]]}
            alle[key] = eintrag
        _schreiben({**d, "treffer": alle})
    return neu


ORT_TRENNER = re.compile(r"\s*(?:[;/|·]|\s(?:und|oder|and|or)\s)\s*", re.IGNORECASE)
ORT_FUELLWORTE = re.compile(r"\b(?:hybrid|office|metropolregion|region|greater|area|standort|vor ort|on-?site)\b", re.IGNORECASE)


def _ein_standort(teil: str) -> Optional[str]:
    if "remote" in teil.lower():
        return "Remote"
    klein = teil.split(",")[0].lower()  # „Berlin, Deutschland“ ist Berlin, nicht Deutschland
    for name, aliase in ORT_ALIASE.items():  # auch „Garching bei München“ oder „Munich Office“
        if any(n in klein for n in [name, *aliase]):
            return name.capitalize()
    stadt = " ".join(ORT_FUELLWORTE.sub(" ", teil.split(",")[0]).split())
    return stadt or None


def standorte(ort: str) -> List[str]:
    """Einheitliche Standorte für den Filter: „Munich Office“ → München, „Berlin, Deutschland“ → Berlin.
    Mehrere Orte („Berlin / Hamburg“) ergeben mehrere Einträge. Der Text des Treffers selbst bleibt unverändert."""
    teile = [_ein_standort(teil) for teil in ORT_TRENNER.split(ort or "") if teil.strip()]
    return list(dict.fromkeys(s for s in teile if s))


def ort_passt_zu(orte_firma: List[str], orte: List[str]) -> bool:
    """Liegt einer der Orte einer Firma (Sitz, Standorte) in den gewünschten Orten? Mit Aliasen (München/Munich)."""
    text = " ".join(orte_firma).lower()
    return any(n in text for o in orte for n in [o.lower(), *ORT_ALIASE.get(o.lower(), [])])


def suchlauf(kategorie_id: str, fp: Fortschritt = lambda _: None, orte: Optional[List[str]] = None) -> Dict[str, Any]:
    """orte: nur für diesen Lauf statt der Orte aus dem Suchprofil (z. B. „nur Aachen“)."""
    profil = suchprofil.profil()
    if not profil:
        raise ValueError("Bitte zuerst ein Suchprofil anlegen (Interview oder YAML).")
    orte = [o.strip() for o in (orte or []) if o.strip()]
    if orte:
        profil = {**profil, "hart": {**profil["hart"], "orte": orte}}
    kat = next((k for k in profil["kategorien"] if k["id"] == kategorie_id), None)
    if not kat:
        raise ValueError(f"Die Kategorie „{kategorie_id}“ gibt es im Suchprofil nicht.")
    if not kat["suchbegriffe"]:
        raise ValueError(f"Die Kategorie „{kat['name']}“ hat keine Suchbegriffe.")
    cfg, heute = _cfg(), _heute()
    if len(orte) == 1:
        cfg = {**cfg, "linkedin_ort": orte[0]}  # LinkedIn gleich am richtigen Ort suchen lassen
    roh, bericht = _sammeln(kat["suchbegriffe"], profil["hart"]["arten"], cfg, fp)

    fp(f"{len(roh)} Treffer werden gefiltert und entdoppelt …")
    gefiltert: Dict[str, int] = {}
    behalten: List[Dict[str, Any]] = []
    for t in roh:
        art_passt = t.get("_firma_quelle") and t.get("art") and t["art"] in profil["hart"]["arten"]
        grund = None if passt_begriff(t["titel"], kat["suchbegriffe"]) or art_passt else "begriff"
        grund = grund or filtern(t, profil, heute, int(cfg.get("max_alter_tage", 45)))
        if grund:
            gefiltert[grund] = gefiltert.get(grund, 0) + 1
        else:
            behalten.append(t)

    jetzt = datetime.now().isoformat(timespec="seconds")
    with SPERRE:
        d = laden()
        alle = entdoppeln(dict(d["treffer"]))
        neu = 0
        for t in behalten:
            key = _firma_aktualisieren(alle, _key_fuer(alle, t), t)
            neu += key not in alle
            alle[key] = _zusammenfuehren(alle.get(key), t, kat["id"], jetzt)
        lauf = {"kategorie": kat["id"], "zeit": jetzt, "roh": len(roh), "behalten": len(behalten), "neu": neu,
                "gefiltert": gefiltert, "quellen": bericht, **({"orte": orte} if orte else {})}
        _schreiben({"treffer": alle, "laeufe": [lauf, *d["laeufe"]][:MAX_LAEUFE]})
    fp(f"Fertig: {neu} neue Treffer.")
    return lauf
