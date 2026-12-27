"""Die eigentliche Pipeline. Jede Funktion ist auch einzeln nutzbar (z. B. später für Anschreiben)."""
from __future__ import annotations

import json
import re
import shutil
import unicodedata
from datetime import datetime
from itertools import count
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, Callable, Dict, List, Optional, Tuple

from . import db, llm, pdf, prompts, render, stelle as stelle_mod

Fortschritt = Callable[[str], None]


def _nichts(_: str) -> None:
    pass


# ---------------------------------------------------------------- Bewerbungsordner

def _slug(t: str, n: int = 40) -> str:
    t = t.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = t.replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")
    t = re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-")
    return t[:n].strip("-") or "Stelle"


RECHTSFORMEN = re.compile(r"\b(?:gmbh|mbh|ag|se|ug|kg|ohg|gbr|e\.\s?v|inc|ltd|llc|plc|corp|bv|haftungsbeschränkt)\b\.?", re.I)


def _ascii(t: str) -> str:
    t = t.replace("ä", "ae").replace("ö", "oe").replace("ü", "ue").replace("ß", "ss")
    t = t.replace("Ä", "Ae").replace("Ö", "Oe").replace("Ü", "Ue")
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()


def _camel(t: str) -> str:
    return "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", _ascii(t)))


def firma_kurz(firma: str, n: int = 30) -> str:
    """Kurzer Firmenname für Dateinamen: „acme (Anstellung über die Uni)“ → „Acme“."""
    t = re.sub(r"\([^)]*\)", " ", firma or "")
    t = re.split(r"\s[-–|/·]\s|[,:;]", t)[0]
    return _camel(RECHTSFORMEN.sub(" ", t))[:n] or "Firma"


def name_kurz(name: str) -> str:
    """Vor- und Nachname ohne Leerzeichen: „Max Erik Mustermann“ → „MaxMustermann“."""
    teile = (name or "").split()
    return _camel(" ".join(teile[:1] + teile[-1:] if len(teile) > 1 else teile)) or "Bewerbung"


class BewerbungFehlt(FileNotFoundError):
    """Zu dieser Kennung gibt es keinen Ordner unter bewerbungen/."""


def ordner(bid: str) -> Path:
    p = (db.BEWERBUNGEN / bid).resolve()
    if db.BEWERBUNGEN.resolve() not in p.parents or not p.is_dir():
        raise BewerbungFehlt(bid)
    return p


def meta(bid: str) -> Dict[str, Any]:
    return json.loads((ordner(bid) / "meta.json").read_text(encoding="utf-8"))


def _meta_speichern(o: Path, m: Dict[str, Any]) -> None:
    with NamedTemporaryFile(mode="w", dir=o, prefix=".meta-", encoding="utf-8", delete=False) as datei:
        temp = Path(datei.name)
        try:
            json.dump(m, datei, ensure_ascii=False, indent=2)
            datei.close()
            temp.replace(o / "meta.json")
        finally:
            temp.unlink(missing_ok=True)


def _json(p: Path) -> Any:
    return json.loads(p.read_text(encoding="utf-8"))


def _json_schreiben(p: Path, d: Any) -> None:
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


STATUS = {
    "entwurf": "Entwurf", "abgeschickt": "Abgeschickt", "rueckmeldung": "In Prüfung",
    "gespraech": "Vorstellungsgespräch", "angebot": "Angebot", "abgelehnt": "Abgelehnt", "zurueckgezogen": "Zurückgezogen",
}


def liste() -> List[Dict[str, Any]]:
    out = []
    for o in sorted(db.BEWERBUNGEN.iterdir(), reverse=True) if db.BEWERBUNGEN.exists() else []:
        if o.name.startswith("_") or not (o / "meta.json").exists():
            continue
        m = _json(o / "meta.json")
        z = {k: m.get(k) for k in ("id", "firma", "rolle", "sprache", "erstellt", "version", "seiten")}
        z["status"] = m.get("status", "entwurf")
        z["status_seit"] = (m.get("status_verlauf") or [{}])[-1].get("zeit", m.get("erstellt"))
        z["passung"] = (m.get("passung") or {}).get("score")
        z["empfehlung"] = (m.get("passung") or {}).get("empfehlung")
        out.append(z)
    return out


def status_setzen(bid: str, status: str, notiz: str = "") -> Dict[str, Any]:
    if status not in STATUS:
        raise ValueError(f"Unbekannter Status '{status}'.")
    o = ordner(bid)
    m = meta(bid)
    m["status"] = status
    m.setdefault("status_verlauf", []).append(
        {"status": status, "zeit": datetime.now().isoformat(timespec="seconds"), "notiz": notiz.strip()})
    _meta_speichern(o, m)
    return m


def verlauf_notiz(bid: str, notiz: str) -> Dict[str, Any]:
    """Ereignis im Verlauf einer Bewerbung festhalten, ohne ihren Status zu ändern (z. B. Kontaktschritte)."""
    o = ordner(bid)
    m = meta(bid)
    status = m.get("status", "entwurf")
    m.setdefault("status_verlauf", []).append(
        {"status": status, "zeit": datetime.now().isoformat(timespec="seconds"), "notiz": notiz.strip(), "quelle": "kontakt"})
    _meta_speichern(o, m)
    return m


def loeschen(bid: str) -> None:
    """Nicht endgültig: Die Bewerbung wandert nach bewerbungen/_papierkorb/."""
    o = ordner(bid)
    ziel = db.BEWERBUNGEN / "_papierkorb"
    ziel.mkdir(exist_ok=True)
    shutil.move(str(o), str(ziel / o.name))


# ---------------------------------------------------------------- Anmerkungen (aus der PDF-Vorschau)

def anmerkungen(bid: str) -> List[Dict[str, Any]]:
    p = ordner(bid) / "anmerkungen.json"
    return _json(p) if p.exists() else []


def anmerkungen_speichern(bid: str, liste_: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    sauber = []
    for a in liste_:
        if not str(a.get("text", "")).strip():
            continue
        sauber.append({
            "id": a.get("id") or f"a{datetime.now():%H%M%S%f}"[:12],
            "dok": a.get("dok", "cv") if a.get("dok") in ("cv", "anschreiben", "email") else "cv",
            "seite": int(a.get("seite", 0) or 0), "x": float(a.get("x", 0) or 0), "y": float(a.get("y", 0) or 0),
            "bezug": str(a.get("bezug", ""))[:600], "ziel": str(a.get("ziel", "")), "text": str(a["text"]).strip(),
            "version": a.get("version"), "erledigt": bool(a.get("erledigt")),
        })
    _json_schreiben(ordner(bid) / "anmerkungen.json", sauber)
    return sauber


def aenderungen_anwenden(bid: str, allgemein: Dict[str, str], fp: Fortschritt = _nichts) -> Dict[str, Any]:
    """Alle offenen Anmerkungen + allgemeine Änderungswünsche umsetzen – Lebenslauf und Anschreiben/E-Mail getrennt."""
    from . import anschreiben as ans
    offen = [a for a in anmerkungen(bid) if not a.get("erledigt")]
    def ziel(a: Dict[str, Any]) -> str:
        if a.get("ziel"):
            return a["ziel"]
        if a["dok"] == "email":
            return "email"
        return f"frei:{a.get('bezug', '')}" if a.get("bezug") else "allgemein"
    cv_kom = [{"ziel": ziel(a), "text": a["text"]} for a in offen if a["dok"] == "cv"]
    an_kom = [{"ziel": ziel(a), "text": a["text"]} for a in offen if a["dok"] in ("anschreiben", "email")]
    if (allgemein.get("cv") or "").strip():
        cv_kom.append({"ziel": "allgemein", "text": allgemein["cv"]})
    if (allgemein.get("anschreiben") or "").strip():
        an_kom.append({"ziel": "allgemein", "text": allgemein["anschreiben"]})
    if (allgemein.get("email") or "").strip():
        an_kom.append({"ziel": "email", "text": allgemein["email"]})
    if not cv_kom and not an_kom:
        raise ValueError("Keine Änderungen eingetragen.")
    ergebnis: Dict[str, Any] = {}
    if cv_kom:
        fp("Lebenslauf wird überarbeitet …")
        ergebnis["cv"] = feedback_anwenden(bid, cv_kom, fp)
    if an_kom:
        if not meta(bid).get("anschreiben_version"):
            fp("Anschreiben wird erstellt …")
            ans.erstellen(bid, "auto", fp)
        fp("Anschreiben/E-Mail werden überarbeitet …")
        ergebnis["anschreiben"] = ans.feedback(bid, an_kom, fp)["feedback"]
    ids = {a["id"] for a in offen}
    alle = anmerkungen(bid)
    for a in alle:
        if a["id"] in ids:
            a["erledigt"] = True
    anmerkungen_speichern(bid, alle)
    fp("Fertig.")
    return ergebnis


# ---------------------------------------------------------------- Validierung

_STIL_MUSTER = [
    (re.compile(r"[—–]|\s--\s"), "Gedankenstrich – Komma, Punkt oder „bis“ verwenden"),
    (re.compile(r"\bnicht nur\b.*\bsondern\b|\bnot (?:only|just|merely)\b.*\bbut\b", re.I), "„nicht nur … sondern“-Floskel"),
]


def _stilfehler(text: str) -> str:
    return "; ".join(grund for muster, grund in _STIL_MUSTER if muster.search(text or ""))


def validieren(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], sprache: str,
               lesart: Optional[Dict[str, Any]] = None) -> Tuple[List[str], List[str]]:
    fehler, warnungen = [], []
    lesart = lesart or {}
    unklar_gemeldet = set()
    kommentar = str(lesart.get("kommentare", "")).lower()  # was der Bewerber ausdrücklich wollte, ist erlaubt
    kommentar_zahlen = set(re.findall(r"\d+(?:[.,]\d+)?", kommentar))
    ids = db.fakt_ids(st)
    gesehen = set()
    if cv.get("sprache") != sprache:
        fehler.append(f"Sprache muss '{sprache}' sein, ist '{cv.get('sprache')}'.")
    gruppen = db.gruppen()
    umfang = db.umfang()
    for a in cv.get("abschnitte", []):
        for e in a.get("eintraege", []):
            sid = e.get("station")
            if str(sid).startswith("gruppe:"):
                g = gruppen.get(str(sid).split(":", 1)[1])
                if not g:
                    fehler.append(f"Unbekannte Gruppe '{sid}'.")
                    continue
                mitglieder = [m for m in g.get("stationen", []) if m in st]
                if not mitglieder:
                    fehler.append(f"Gruppe '{sid}' hat keine aktiven Stationen.")
                    continue
                doppelt = [m for m in mitglieder if m in gesehen]
                if doppelt or sid in gesehen:
                    fehler.append(f"Gruppe '{sid}' und ihre Station(en) {doppelt} gleichzeitig verwendet – nur eins davon.")
                gesehen.add(sid)
                gesehen.update(mitglieder)
            elif sid not in st:
                fehler.append(f"Unbekannte oder inaktive Station '{sid}' – nur gelieferte Stationen verwenden.")
                continue
            else:
                if sid in gesehen:
                    fehler.append(f"Station '{sid}' kommt doppelt vor (evtl. schon in einer Gruppe enthalten).")
                gesehen.add(sid)
            for p in e.get("punkte", []):
                woerter = len(p.get("text", "").split())
                if woerter > umfang["woerter_pro_punkt"] + (8 if kommentar else 4):
                    fehler.append(f"Stichpunkt in '{sid}' hat {woerter} Wörter (max. {umfang['woerter_pro_punkt']}) – kürzen: „{p.get('text', '')[:70]}…“")
                stil = _stilfehler(p.get("text", ""))
                if stil:
                    fehler.append(f"Stichpunkt in '{sid}' verletzt den Schreibstil ({stil}): „{p.get('text', '')[:70]}…“")
                ungefaehr = prompts.ungefaehre_zahl(p.get("text", ""))
                if ungefaehr and set(re.findall(r"\d+(?:[.,]\d+)?", ungefaehr)) & kommentar_zahlen:
                    ungefaehr = ""
                if lesart.get("zahlen") == "sparsam" and ungefaehr:
                    fehler.append(f"Stichpunkt in '{sid}' nennt eine ungefähre Zahl ({prompts.ungefaehre_zahl(p.get('text', ''))}) – "
                                  f"für diese Stelle Zahlen nur, wenn sie exakt sind; sonst ohne Zahl formulieren: „{p.get('text', '')[:70]}…“")
                for begriff in prompts.unklare_begriffe(p.get("text", ""), lesart):
                    if begriff not in unklar_gemeldet and begriff.lower() not in kommentar:
                        unklar_gemeldet.add(begriff)
                        warnungen.append(f"„{begriff}“ ist für Leser dieser Stelle evtl. unklar (Stichpunkt in {sid}) – "
                                         "ausschreiben oder einfacher sagen, z. B. per Anmerkung.")
                q = p.get("quellen") or []
                if not q:
                    fehler.append(f"Stichpunkt ohne Quelle in '{sid}': „{p.get('text', '')[:80]}“")
                for qq in q:
                    if qq not in ids and not qq.endswith(".neu"):
                        fehler.append(f"Unbekannte Quelle '{qq}' in '{sid}' (gültig z. B. {sid}.<fakt-id>).")
                pass
    # Ausbildung vollständig?
    for sid, s in st.items():
        if s.get("kategorie") == "ausbildung" and sid not in gesehen:
            warnungen.append(f"Ausbildungsstation '{sid}' fehlt.")
    # Kenntnisse gegen Inventar prüfen (nur Warnung)
    person = db.person()
    bekannt = set()
    for k in person.get("kenntnisse", []):
        bekannt.add(str(k.get("name", "")).lower())
        bekannt.update(str(a).lower() for a in k.get("alias", []) or [])
    for s in person.get("sprachen", []):
        bekannt.update(str(s.get(x, "")).lower() for x in ("de", "en"))
    for zeile in cv.get("kenntnisse", []):
        for item in re.split(r"[,|;]", re.sub(r"\([^)]*\)", "", zeile.get("wert", ""))):
            item = item.strip().lower()
            if item and not any(item in b or b in item for b in bekannt if b):
                warnungen.append(f"Kenntnis „{item}“ steht nicht im Inventar (person.yaml).")
    return fehler, warnungen




def _llm(schritt: str, prompt: str, schema: Dict[str, Any], rolle: str, o: Optional[Path] = None,
         system: Optional[str] = None) -> Dict[str, Any]:
    """LLM-Aufruf mit Modell je Aufgabe (config.yaml → modelle) und Protokoll im Bewerbungsordner (llm/NN_schritt.json)."""
    modell = db.modell(rolle)
    herkunft = {"anbieter": "claude", "modell": modell}
    ergebnis = llm.aufrufen(prompt, schema, system or prompts.SYSTEM, modell, schritt=schritt, effort=db.effort(rolle),
                            herkunft=herkunft)
    if o is not None:
        d = o / "llm"
        d.mkdir(exist_ok=True)
        n = len(list(d.glob("*.json"))) + 1
        _json_schreiben(d / f"{n:02d}_{schritt}.json", {**herkunft, "prompt": prompt, "antwort": ergebnis})
    return ergebnis


META_FELDER = ("begruendung", "abdeckung", "passung")


def _ohne_meta(cv: Dict[str, Any]) -> Dict[str, Any]:
    return {k: v for k, v in cv.items() if k not in META_FELDER}


def _behalte_meta(alt: Dict[str, Any], neu: Dict[str, Any]) -> Dict[str, Any]:
    """Kürzen/Reparieren liefern nur den Inhalt – Einschätzung und Begründung vom Original übernehmen."""
    return {**neu, **{k: alt[k] for k in META_FELDER if k in alt}}


def _station_kappen(cv: Dict[str, Any], log: Optional[Dict[str, str]] = None) -> None:
    """Wortlimit pro Station deterministisch einhalten: überzählige Stichpunkte (niedrigste Priorität zuerst) streichen.
    Wichtigste Einträge (prio 1) haben ein größeres Budget. Stichpunkte mit prio 1 fallen nur weg, wenn es zu viele
    Stichpunkte sind, nicht wegen der Wortzahl (dafür sorgt später das Einpassen auf die Seite)."""
    u = db.umfang()
    for a in cv.get("abschnitte", []):
        for e in a.get("eintraege", []):
            punkte = e.get("punkte", [])
            top = int(e.get("prio", 2)) == 1
            max_p = u["punkte_pro_station_prio1"] if top else u["punkte_pro_station"]
            max_w = u["woerter_pro_station_prio1"] if top else u["woerter_pro_station"]
            while punkte:
                zu_viele = len(punkte) > max_p
                zu_lang = sum(len(p.get("text", "").split()) for p in punkte) > max_w
                if not (zu_viele or zu_lang):
                    break
                # schwächsten Punkt entfernen: höchste prio-Zahl, bei Gleichstand der letzte
                idx = max(range(len(punkte)), key=lambda i: (int(punkte[i].get("prio", 2)), i))
                if not zu_viele and int(punkte[idx].get("prio", 2)) == 1:
                    break
                weg = punkte.pop(idx)
                if log is not None:
                    log[weg.get("text", "")] = f"Wortbudget der Station ({max_w} Wörter / {max_p} Stichpunkte)"


def _system_mit_daten(st: Dict[str, Dict[str, Any]]) -> str:
    """Fester Systemteil mit allen Stationen (wird gecacht, siehe prompts.system_mit_daten)."""
    return prompts.system_mit_daten(db.person(), db.fuer_prompt(st), db.regeln())


def _erstellen_mit_pruefung(prompt: str, schema: Dict[str, Any], st: Dict[str, Dict[str, Any]], sprache: str,
                            rolle: str, fp: Fortschritt, o: Optional[Path] = None, schritt: str = "erstellen",
                            zusatz: str = "", lesart: Optional[Dict[str, Any]] = None) -> Tuple[Dict[str, Any], List[str], Any]:
    """Ruft das LLM auf, prüft das Ergebnis und repariert einmal bei Fehlern (Reparatur mit dem günstigen Modell).
    Die Stationen stehen im festen Systemteil, damit sie zwischen Aufrufen aus dem Cache kommen."""
    roh = _llm(schritt, prompt, schema, rolle, o, system=_system_mit_daten(st))
    cv = roh["cv"] if "cv" in roh else roh
    fehler, warnungen = validieren(cv, st, sprache, lesart)
    if fehler:
        fp(f"Prüfung: {len(fehler)} Problem(e) gefunden, wird korrigiert …")
        cv = _behalte_meta(cv, _llm("reparieren", prompts.reparieren(_ohne_meta(cv), fehler, zusatz),
                                    prompts.CV_SCHEMA_KURZ, "kleinkram", o))
        fehler, warnungen = validieren(cv, st, sprache, lesart)
        warnungen = [f"Nicht behoben: {f}" for f in fehler] + warnungen
    return cv, warnungen, roh


# ---------------------------------------------------------------- Rendern + Seiten-Fit

def _dateiname(m: Dict[str, Any]) -> str:
    vorlage = db.config().get("dateiname", {}).get(m["sprache"], "CV_{name}_{firma}")
    return vorlage.format(firma=firma_kurz(m.get("firma", "")), name=name_kurz(db.person().get("name", "")))


def _render_pdf(docx: Path, cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], fp: Fortschritt,
                foto: Optional[bool] = None) -> Optional[int]:
    render.rendern(cv, st, docx, foto=foto)
    fp("PDF wird erzeugt …")
    try:
        if pdf.erzeugen(docx, docx.with_suffix(".pdf")):
            return pdf.seiten(docx.with_suffix(".pdf"))
    except Exception as e:  # noqa: BLE001
        fp(f"PDF fehlgeschlagen: {e}")
    return None


def _zeilen(text: str) -> int:
    return max(1, -(-len(text) // 95))


def _geschaetzte_zeilen(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]]) -> int:
    """Grobe Zeilenschätzung für den Fall, dass kein PDF erzeugt werden kann (kalibriert an der Vorlage)."""
    n = 0.0
    for b in render.aufloesen(cv, st):
        n += 2.2
        for k in b["kenntnisse"]:
            n += -(-len(k.get("wert", "")) // 80) + 0.2
        for e in b["eintraege"]:
            n += 1.5 + (1 if e["untertitel"] else 0)
            n += sum(-(-len(p.get("text", "")) // 92) for p in e["punkte"])
    return int(round(n))


def _kuerzen_nach_prio(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], zeilen_weg: int, notfall: bool = False,
                       log: Optional[Dict[str, str]] = None) -> int:
    """Streicht deterministisch nach Priorität, bis ca. `zeilen_weg` Zeilen frei werden. Gibt freigewordene Zeilen zurück.
    Reihenfolge: Stichpunkte prio 3 → Einträge prio 3 → Stichpunkte prio 2. Prio 1 und Ausbildung bleiben.
    notfall=True (nur wenn sonst nichts mehr hilft): zusätzlich Einträge prio 2 und weitere Stichpunkte (mind. einer bleibt)."""
    frei = 0

    def eintraege():
        for ai, a in enumerate(cv.get("abschnitte", [])):
            for ei, e in enumerate(a.get("eintraege", [])):
                yield ai, ei, a, e

    phasen = ("punkt3", "eintrag3", "punkt2") + (("eintrag2", "punkt1") if notfall else ())
    for phase in phasen:
        kandidaten = []
        for ai, ei, a, e in eintraege():
            ep = int(e.get("prio", 2))
            if phase.startswith("punkt"):
                ziel = int(phase[-1])
                for i, p in enumerate(e.get("punkte", [])):
                    if i == 0 and phase == "punkt1":
                        continue  # jeder Eintrag behält mindestens einen Stichpunkt
                    if int(p.get("prio", 2)) == ziel:
                        # unwichtigere Einträge zuerst; bei gleicher Priorität zuerst aus späteren Abschnitten/Einträgen
                        # (die Reihenfolge im Lebenslauf spiegelt die Wichtigkeit), innerhalb eines Eintrags von hinten
                        kandidaten.append(((-ep, -ai, -ei, -i), ("punkt", e, p)))
            elif ep == int(phase[-1]) and st.get(e.get("station"), {}).get("kategorie") != "ausbildung":
                kandidaten.append(((-ai, -ei), ("eintrag", a, e)))
        kandidaten.sort(key=lambda k: k[0])
        for _, (art, x, y) in kandidaten:
            if frei >= zeilen_weg:
                return frei
            if art == "punkt" and y in x.get("punkte", []):
                x["punkte"].remove(y)
                frei += _zeilen(y.get("text", ""))
                if log is not None:
                    log[y.get("text", "")] = "kein Platz mehr auf der Seite"
            elif art == "eintrag" and y in x.get("eintraege", []):
                x["eintraege"].remove(y)
                if log is not None:
                    log["station:" + str(y.get("station"))] = "kein Platz mehr auf der Seite"
                frei += 2 + sum(_zeilen(p.get("text", "")) for p in y.get("punkte", []))
    return frei


def _gestrichen(voll: Dict[str, Any], final: Dict[str, Any], st: Dict[str, Dict[str, Any]], sprache: str,
                log: Dict[str, str]) -> List[Dict[str, Any]]:
    """Was die KI vorgeschlagen hat, aber nicht im fertigen Lebenslauf steht – mit Grund (für die Oberfläche)."""
    def titel(sid: str) -> str:
        s = render.gruppen_station(sid, st) if str(sid).startswith("gruppe:") else st.get(sid)
        return render._txt((s or {}).get("titel"), sprache) or str(sid)

    drin = {e.get("station"): {p.get("text", "") for p in e.get("punkte", [])}
            for a in final.get("abschnitte", []) for e in a.get("eintraege", [])}
    out = []
    for a in voll.get("abschnitte", []):
        for e in a.get("eintraege", []):
            sid = e.get("station")
            if sid not in drin:
                out.append({"station": sid, "titel": titel(sid), "text": "", "prio": e.get("prio", 2),
                            "grund": log.get("station:" + str(sid), "beim Kürzen entfernt")})
                continue
            for p in e.get("punkte", []):
                if p.get("text", "") not in drin[sid]:
                    out.append({"station": sid, "titel": titel(sid), "text": p.get("text", ""), "prio": p.get("prio", 2),
                                "grund": log.get(p.get("text", ""), "bei der KI-Kürzung entfernt oder umformuliert")})
    return out


def versionen(o: Path, m: Dict[str, Any]) -> List[int]:
    """Alle Lebenslauf-Versionen im Ordner. Die aktuelle (m["version"]) muss nicht die neueste sein."""
    nummern = {int(x.group(1)) for p in o.glob("v*.json") if (x := re.fullmatch(r"v(\d+)\.json", p.name))}
    return sorted(nummern | ({int(m["version"])} if m.get("version") else set()))


def _naechste_version(o: Path, m: Dict[str, Any]) -> int:
    return max(versionen(o, m), default=0) + 1


def _basis_merken(m: Dict[str, Any], neu: int) -> Dict[str, Any]:
    """Vermerkt, aus welcher Version eine neue entstand, wenn es nicht die direkt davor war (v5 aus v2)."""
    alt = int(m.get("version") or 0)
    if not alt or alt == neu - 1:
        return m
    return {**m, "basis": {**(m.get("basis") or {}), str(neu): alt}}


def version_waehlen(bid: str, version: int) -> Dict[str, Any]:
    """Eine ältere Version wieder zur aktuellen machen. Änderungen, Anschreiben und Mappe bauen dann auf ihr auf,
    die nächste Änderung wird als neue Version gespeichert (v5 aus v2), nichts geht verloren."""
    o = ordner(bid)
    m = meta(bid)
    if version not in versionen(o, m):
        raise ValueError(f"Version {version} gibt es in dieser Bewerbung nicht.")
    name = _dateiname(m)
    docx = o / f"v{version}.docx"
    shutil.copy(docx, o / f"{name}.docx")
    if not docx.with_suffix(".pdf").exists():
        try:
            pdf.erzeugen(docx, docx.with_suffix(".pdf"))
        except Exception:  # noqa: BLE001 – Mappe versucht es beim Export noch einmal
            pass
    seiten = None
    if docx.with_suffix(".pdf").exists():
        shutil.copy(docx.with_suffix(".pdf"), o / f"{name}.pdf")
        seiten = pdf.seiten(docx.with_suffix(".pdf"))
    max_seiten = int(db.config().get("max_seiten", 1))
    warnungen = [w for w in m.get("warnungen", []) if not w.startswith("Lebenslauf hat")]
    if seiten and seiten > max_seiten:
        warnungen.append(f"Lebenslauf hat {seiten} Seiten (Ziel {max_seiten}).")
    neu = {**m, "version": version, "seiten": seiten, "datei": name, "warnungen": warnungen}
    _meta_speichern(o, neu)
    return neu


def _rendern_und_einpassen(o: Path, m: Dict[str, Any], cv: Dict[str, Any], st: Dict[str, Dict[str, Any]],
                           fp: Fortschritt) -> Dict[str, Any]:
    """Rendert eine neue Version und passt sie auf die Seitenzahl ein.
    Das LLM liefert bewusst etwas zu viel Inhalt mit Prioritäten – gekürzt wird hier ohne weiteren KI-Aufruf.
    Nur wenn das nicht reicht (oder viel Platz frei bleibt), springt das günstige Modell ein."""
    import copy
    cfg = db.config()
    max_seiten = int(cfg.get("max_seiten", 1))
    version = _naechste_version(o, m)
    docx = o / f"v{version}.docx"
    _json_schreiben(o / f"v{version}_voll.json", cv)
    voll = cv
    cv = copy.deepcopy(cv)
    log: Dict[str, str] = {}
    foto = m.get("foto")
    m["warnungen"] = [w for w in m.get("warnungen", []) if not w.startswith(("Keine PDF", "Lebenslauf hat"))]
    _station_kappen(cv, log)
    seiten = _render_pdf(docx, cv, st, fp, foto)
    if seiten is None:
        # Keine PDF möglich (Word/LibreOffice fehlt oder streikt) → Länge schätzen und nach Priorität kürzen
        kap = int(cfg.get("zeilen_pro_seite", 46)) * max_seiten
        ueber = _geschaetzte_zeilen(cv, st) - kap
        if ueber > 0:
            fp(f"Keine PDF-Prüfung möglich – Länge geschätzt, {ueber} Zeilen zu viel, wird nach Priorität gekürzt …")
            _kuerzen_nach_prio(cv, st, ueber, log=log)
            rest = _geschaetzte_zeilen(cv, st) - kap
            if rest > 0:
                _kuerzen_nach_prio(cv, st, rest, notfall=True, log=log)
            render.rendern(cv, st, docx, foto=foto)

    # zu lang → erst nach Priorität streichen (ohne KI), dann notfalls KI-Kürzung
    runde = 0
    while seiten and seiten > max_seiten and runde < 5:
        runde += 1
        ueber = pdf.ueberhang_zeilen(docx.with_suffix(".pdf"), max_seiten)
        fp(f"{seiten} Seiten – Stichpunkte mit niedriger Priorität werden gestrichen …")
        if _kuerzen_nach_prio(cv, st, ueber + 1, log=log) == 0:
            break
        seiten = _render_pdf(docx, cv, st, fp, foto)
    versuch = 0
    while seiten and seiten > max_seiten and versuch < int(cfg.get("kuerzungs_versuche", 2)):
        versuch += 1
        zeilen = pdf.ueberhang_zeilen(docx.with_suffix(".pdf"), max_seiten)
        fp(f"{seiten} Seiten statt {max_seiten} – wird mit KI gekürzt …")
        try:
            kandidat = _behalte_meta(cv, _llm("kuerzen", prompts.kuerzen(_ohne_meta(cv), seiten, max_seiten, zeilen),
                                              prompts.CV_SCHEMA_KURZ, "kleinkram", o))
        except Exception as e:  # noqa: BLE001 – dann eben deterministisch weiter
            fp(f"KI-Kürzung nicht möglich ({e}) – es wird nach Priorität gekürzt.")
            break
        if validieren(kandidat, st, m["sprache"], prompts.lesart(_json(o / "stelle.json"), m))[0]:
            fp("KI-Kürzung verworfen (Prüfung fehlgeschlagen) – es wird nach Priorität gekürzt.")
            break
        cv = kandidat
        seiten = _render_pdf(docx, cv, st, fp, foto)
    # letzte Sicherung: notfalls auch wichtigere Inhalte streichen – die Seitenzahl wird garantiert eingehalten
    runde = 0
    while seiten and seiten > max_seiten and runde < 8:
        runde += 1
        fp(f"Immer noch {seiten} Seiten – weitere Inhalte werden gestrichen …")
        if _kuerzen_nach_prio(cv, st, pdf.ueberhang_zeilen(docx.with_suffix(".pdf"), max_seiten) + 1, notfall=True,
                              log=log) == 0:
            break
        seiten = _render_pdf(docx, cv, st, fp, foto)

    # deutlich Platz frei → einmal auffüllen (nur übernehmen, wenn es danach noch passt)
    if seiten == max_seiten and cfg.get("auffuellen", True):
        frei = int(pdf.freie_zeilen(docx.with_suffix(".pdf")))
        if frei >= int(cfg.get("auffuellen_ab_zeilen", 6)):
            fp(f"Noch ca. {frei} Zeilen frei – passende Inhalte werden ergänzt …")
            stelle = _json(o / "stelle.json")
            try:
                kandidat = _behalte_meta(cv, _llm("auffuellen", prompts.auffuellen(_ohne_meta(cv), stelle, db.fuer_prompt(st),
                                                                              db.regeln(), frei, prompts.lesart(stelle, m)),
                                                   prompts.CV_SCHEMA_KURZ, "kleinkram", o, system=_system_mit_daten(st)))
                _station_kappen(kandidat)
                fehler, _ = validieren(kandidat, st, m["sprache"], prompts.lesart(stelle, m))
            except Exception as e:  # noqa: BLE001
                fp(f"Auffüllen übersprungen ({e}).")
                fehler = ["llm"]
            if not fehler:
                probe = o / f"_probe_v{version}.docx"
                s2 = _render_pdf(probe, kandidat, st, fp, foto)
                if s2 and s2 <= max_seiten:
                    shutil.move(str(probe), str(docx))
                    shutil.move(str(probe.with_suffix(".pdf")), str(docx.with_suffix(".pdf")))
                    cv, seiten = kandidat, s2
                for f in (probe, probe.with_suffix(".pdf")):
                    f.unlink(missing_ok=True)

    _json_schreiben(o / f"v{version}.json", cv)
    neu_gestrichen = _gestrichen(voll, cv, st, m.get("sprache", "de"), log)
    # Frühere Streichungen bleiben sichtbar, solange der Punkt nicht wieder im Lebenslauf steht
    im_cv = {p.get("text", "") for a in cv.get("abschnitte", []) for e in a.get("eintraege", []) for p in e.get("punkte", [])}
    stationen_im_cv = {e.get("station") for a in cv.get("abschnitte", []) for e in a.get("eintraege", [])}
    bekannt = {(g.get("station"), g.get("text", "")) for g in neu_gestrichen}
    for g in m.get("gestrichen") or []:
        schluessel = (g.get("station"), g.get("text", ""))
        if schluessel in bekannt:
            continue
        if (g.get("text") and g["text"] in im_cv) or (not g.get("text") and g.get("station") in stationen_im_cv):
            continue
        neu_gestrichen.append(g)
        bekannt.add(schluessel)
    m["gestrichen"] = neu_gestrichen
    name = _dateiname(m)
    shutil.copy(docx, o / f"{name}.docx")
    if docx.with_suffix(".pdf").exists():
        shutil.copy(docx.with_suffix(".pdf"), o / f"{name}.pdf")
    if seiten and seiten > max_seiten:
        m.setdefault("warnungen", []).append(f"Lebenslauf hat {seiten} Seiten (Ziel {max_seiten}).")
    m["pdf_fehler"] = pdf.letzter_fehler() if seiten is None else ""
    if seiten is None:
        m.setdefault("warnungen", []).append("Keine PDF-Vorschau – Länge wurde nur geschätzt. Details im Vorschaubereich.")
    m.update({**_basis_merken(m, version), "version": version, "seiten": seiten, "datei": name})
    _meta_speichern(o, m)
    return cv


# ---------------------------------------------------------------- Hauptablauf

def _anlegen(url: str, text: str, sprache: str, fp: Fortschritt, lead: Optional[Dict[str, Any]] = None,
             hinweise: str = "", stil: Optional[Dict[str, str]] = None) -> Tuple[str, Path, Dict[str, Any], Dict[str, Any]]:
    """Anzeige laden und analysieren, Ordner und meta.json anlegen. Gibt (bid, Ordner, Meta, Stellenanalyse) zurück."""
    if url and not text.strip():
        fp("Stellenanzeige wird geladen …")
        geladen = stelle_mod.laden(url)
        text = geladen["text"]
    if len(text.strip()) < 100:
        raise ValueError("Die Stellenbeschreibung ist zu kurz.")

    fp("Stellenanzeige wird analysiert …")
    st_info = _llm("analyse", prompts.stelle_analysieren(text), prompts.STELLE_SCHEMA, "analyse")
    ziel_sprache = sprache if sprache in ("de", "en") else st_info.get("sprache", "de")

    basis = f"{datetime.now():%Y-%m-%d_%H%M}_{_slug(st_info.get('firma', ''), 25)}_{_slug(st_info.get('rolle', ''), 30)}"
    for nummer in count(1):
        bid = basis if nummer == 1 else f"{basis}-{nummer}"
        o = db.BEWERBUNGEN / bid
        try:
            o.mkdir(parents=True)
        except FileExistsError:
            continue
        break
    (o / "stelle.txt").write_text((url + "\n\n" if url else "") + text, encoding="utf-8")
    _json_schreiben(o / "stelle.json", st_info)
    (o / "llm").mkdir(exist_ok=True)
    m = {"id": bid, "firma": st_info.get("firma", ""), "rolle": st_info.get("rolle", ""), "sprache": ziel_sprache,
         "quelle": url, "erstellt": datetime.now().isoformat(timespec="seconds"), "version": 0, "warnungen": [],
         "begruendung": "", "abdeckung": [], "lead": lead or {"art": "portal", "details": ""}, "hinweise": hinweise,
         "stil": stil or {"typ": "auto", "anrede": "auto"},
         "status": "entwurf", "status_verlauf": [{"status": "entwurf", "zeit": datetime.now().isoformat(timespec="seconds"), "notiz": ""}]}
    _meta_speichern(o, m)
    return bid, o, m, st_info


def _cv_erstellen(o: Path, m: Dict[str, Any], st_info: Dict[str, Any], fp: Fortschritt) -> None:
    ziel_sprache = m["sprache"]
    fp(f"Lebenslauf wird zusammengestellt ({ziel_sprache.upper()}) …")
    st = db.stationen(nur_aktiv=True)
    max_seiten = int(db.config().get("max_seiten", 1))
    prompt = prompts.lebenslauf_erstellen(st_info, db.person(), db.fuer_prompt(st), db.regeln(), ziel_sprache, max_seiten,
                                          lesart=prompts.lesart(st_info, m))
    cv, warnungen, _ = _erstellen_mit_pruefung(prompt, prompts.CV_SCHEMA, st, ziel_sprache, "lebenslauf", fp, o,
                                               lesart=prompts.lesart(st_info, m))
    m.update({"warnungen": warnungen, "begruendung": cv.get("begruendung", ""), "abdeckung": cv.get("abdeckung", []),
              "passung": cv.get("passung")})
    fp("Word-Datei wird erstellt …")
    _rendern_und_einpassen(o, m, cv, st, fp)


def neue_bewerbung(url: str = "", text: str = "", sprache: str = "auto", fp: Fortschritt = _nichts,
                   lead: Optional[Dict[str, Any]] = None, hinweise: str = "", anschreiben: bool = True,
                   art: str = "auto", stil: Optional[Dict[str, str]] = None) -> str:
    bid, o, m, st_info = _anlegen(url, text, sprache, fp, lead, hinweise, stil)
    try:
        _cv_erstellen(o, m, st_info, fp)
    except llm.LimitErreicht as e:  # halbe Bewerbung: der Aufrufer kann sie wegräumen
        e.bewerbung = e.bewerbung or bid
        raise
    if anschreiben:
        from . import anschreiben as ans
        try:
            ans.erstellen(bid, art, fp)
        except Exception as e:  # noqa: BLE001 – Lebenslauf ist trotzdem fertig
            m = meta(bid)
            m.setdefault("warnungen", []).append(f"Anschreiben konnte nicht erstellt werden: {e}")
            _meta_speichern(o, m)
    fp("Fertig.")
    return bid


# ---------------------------------------------------------------- Vorhandenen Lebenslauf wiederverwenden (Warteschlange)

def _woerter(*teile: Any) -> set:
    text = " ".join(" ".join(t) if isinstance(t, list) else str(t or "") for t in teile).lower()
    return {w for w in re.findall(r"[a-zäöüß0-9]{3,}", text)}


def vorlagen_kandidaten(st_info: Dict[str, Any], sprache: str, ausser: str = "", n: int = 8) -> List[Dict[str, Any]]:
    """Bisherige Bewerbungen in derselben Sprache, nach Ähnlichkeit der Stellenanalyse vorsortiert (ohne KI)."""
    ziel = _woerter(st_info.get("rolle"), st_info.get("bereich"), st_info.get("art"), st_info.get("keywords"))
    out = []
    for o in sorted(db.BEWERBUNGEN.iterdir()) if db.BEWERBUNGEN.exists() else []:
        if o.name in (ausser,) or o.name.startswith("_") or not (o / "meta.json").exists():
            continue
        m = _json(o / "meta.json")
        if m.get("sprache") != sprache or not m.get("version") or not (o / f"v{m['version']}.json").exists():
            continue
        s = _json(o / "stelle.json") if (o / "stelle.json").exists() else {}
        w = _woerter(s.get("rolle"), s.get("bereich"), s.get("art"), s.get("keywords"))
        aehnlich = len(ziel & w) / max(1, len(ziel | w))
        out.append({"bewerbung": o.name, "firma": m.get("firma"), "rolle": m.get("rolle"), "art": s.get("art"),
                    "bereich": s.get("bereich"), "unternehmenstyp": s.get("unternehmenstyp"),
                    "keywords": (s.get("keywords") or [])[:12], "status": m.get("status"), "versionen": m["version"],
                    "_score": aehnlich})
    out.sort(key=lambda k: -k["_score"])
    return [{k: v for k, v in x.items() if k != "_score"} for x in out[:n]]


def cv_uebernehmen(bid: str, quelle: str, fp: Fortschritt = _nichts, passung: Optional[Dict[str, Any]] = None) -> None:
    """Die aktuelle Lebenslauf-Version einer anderen Bewerbung als Version 1 übernehmen (ohne Erstell-Aufruf)."""
    o, q = ordner(bid), ordner(quelle)
    m, mq = meta(bid), meta(quelle)
    cv = _json(q / f"v{mq['version']}.json")
    m.update({"cv_von": {"bewerbung": quelle, "version": mq["version"]}, "warnungen": [],
              "begruendung": f"Lebenslauf übernommen aus {mq.get('firma', quelle)} ({mq.get('rolle', '')}), Version {mq['version']}.",
              "abdeckung": [], "passung": passung})
    _meta_speichern(o, m)
    fp(f"Lebenslauf wird von {mq.get('firma', quelle)} übernommen …")
    _rendern_und_einpassen(o, m, cv, db.stationen(nur_aktiv=True), fp)


def bewerbung_aus_vorlage(url: str = "", text: str = "", fp: Fortschritt = _nichts, anschreiben: str = "auto",
                          verfuegbarkeit: str = "", lead: Optional[Dict[str, Any]] = None, hinweise: str = "",
                          sprache: str = "auto") -> str:
    """Für die Warteschlange: Anzeige analysieren, einen passenden vorhandenen Lebenslauf wählen (günstiges Modell)
    oder, wenn keiner passt, einen neuen erstellen. Anschreiben nur, wenn die Anzeige eins verlangt (oder anschreiben="immer").
    Kann keiner der KI-Anbieter fortfahren, kommt llm.LimitErreicht mit der schon angelegten Bewerbung heraus, damit die
    Warteschlange anhalten und aufräumen kann. verfuegbarkeit (z. B. „ab Februar 2027 für 6 Monate“) gilt für das
    Anschreiben dieser Bewerbung statt der Angaben aus dem Suchprofil. lead: z. B. Initiativbewerbung mit Kontakt."""
    bid, o, m, st_info = _anlegen(url, text, sprache, fp, lead, hinweise)
    if verfuegbarkeit.strip():
        m["verfuegbarkeit"] = verfuegbarkeit.strip()
        _meta_speichern(o, m)
    try:
        _aus_vorlage_fertigstellen(bid, o, m, st_info, fp, anschreiben)
    except llm.LimitErreicht as e:
        e.bewerbung = e.bewerbung or bid
        raise
    fp("Fertig.")
    return bid


def _aus_vorlage_fertigstellen(bid: str, o: Path, m: Dict[str, Any], st_info: Dict[str, Any], fp: Fortschritt,
                               anschreiben: str) -> None:
    kandidaten = vorlagen_kandidaten(st_info, m["sprache"], ausser=bid)
    wahl: Dict[str, Any] = {}
    if kandidaten:
        fp("Passender Lebenslauf wird gesucht …")
        try:
            wahl = _llm("abgleich", prompts.vorlage_waehlen(st_info, kandidaten), prompts.VORLAGE_SCHEMA, "abgleich", o)
        except llm.LimitErreicht:
            raise  # neu erstellen würde am selben Limit scheitern
        except Exception as e:  # noqa: BLE001 – dann eben neu erstellen
            fp(f"Abgleich fehlgeschlagen ({e}), Lebenslauf wird neu erstellt.")
    if wahl.get("bewerbung") in {k["bewerbung"] for k in kandidaten}:
        passung = {"score": wahl.get("passung"), "fazit": wahl.get("fazit", ""), "empfehlung": wahl.get("empfehlung") or "bewerben",
                   "staerken": [], "luecken": [], "richtungen": [], "grob": True}
        cv_uebernehmen(bid, wahl["bewerbung"], fp, passung if isinstance(wahl.get("passung"), int) else None)
    else:
        _cv_erstellen(o, m, st_info, fp)
    if anschreiben == "immer" or (anschreiben == "auto" and st_info.get("anschreiben_gefordert") == "pflicht"):
        from . import anschreiben as ans
        try:
            ans.erstellen(bid, "auto", fp)
        except Exception as e:  # noqa: BLE001
            m = meta(bid)
            m.setdefault("warnungen", []).append(f"Anschreiben konnte nicht erstellt werden: {e}")
            _meta_speichern(o, m)
            if isinstance(e, llm.LimitErreicht):
                e.bewerbung, e.cv_fertig = bid, True
                raise


def neu_erstellen(bid: str, fp: Fortschritt = _nichts) -> str:
    """Lebenslauf und (falls vorhanden) Anschreiben komplett neu nach den aktuellen Regeln und Daten erstellen,
    als neue Versionen. Die Stellenanalyse, Sprache, Lead und Hinweise der Bewerbung bleiben."""
    o = ordner(bid)
    m = meta(bid)
    st_info = _json(o / "stelle.json")
    sprache = m.get("sprache", "de")
    fp(f"Lebenslauf wird neu zusammengestellt ({sprache.upper()}) …")
    st = db.stationen(nur_aktiv=True)
    lesart = prompts.lesart(st_info, m)
    prompt = prompts.lebenslauf_erstellen(st_info, db.person(), db.fuer_prompt(st), db.regeln(), sprache,
                                          int(db.config().get("max_seiten", 1)), lesart=lesart)
    cv, warnungen, _ = _erstellen_mit_pruefung(prompt, prompts.CV_SCHEMA, st, sprache, "lebenslauf", fp, o, lesart=lesart)
    m.update({"warnungen": warnungen, "begruendung": cv.get("begruendung", ""), "abdeckung": cv.get("abdeckung", []),
              "passung": cv.get("passung") or m.get("passung")})
    fp("Word-Datei wird erstellt …")
    _rendern_und_einpassen(o, m, cv, st, fp)
    av = meta(bid).get("anschreiben_version")
    if av:
        from . import anschreiben as ans
        art = (_json(o / f"anschreiben_v{av}.json") if (o / f"anschreiben_v{av}.json").exists() else {}).get("art") or "auto"
        ans.erstellen(bid, art, fp)
    fp("Fertig.")
    return bid


def lead_aendern(bid: str, lead: Dict[str, Any], hinweise: str, stil: Optional[Dict[str, str]] = None,
                 verfuegbarkeit: Optional[str] = None) -> Dict[str, Any]:
    """verfuegbarkeit: None lässt den Wert, leer heißt wieder das Suchprofil."""
    o = ordner(bid)
    m = meta(bid)
    m["lead"] = lead
    m["hinweise"] = hinweise
    if stil is not None:
        m["stil"] = stil
    if verfuegbarkeit is not None:
        m["verfuegbarkeit"] = verfuegbarkeit.strip()
    _meta_speichern(o, m)
    return m


def details(bid: str, version: Optional[int] = None) -> Dict[str, Any]:
    o = ordner(bid)
    m = meta(bid)
    v = version or m.get("version", 0)
    cv = _json(o / f"v{v}.json") if (o / f"v{v}.json").exists() else None
    st = db.stationen()
    feedbacks = []
    fb_pfad = o / "feedback.jsonl"
    if fb_pfad.exists():
        feedbacks = [json.loads(z) for z in fb_pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
    from . import anschreiben as ans, dokumente
    av = m.get("anschreiben_version")
    gewaehlt = {ans.anlage_teilen(x)[0] for x in m.get("anlagen") or []}
    # Transparenz: was wurde bewusst weggelassen bzw. wegen Platz gestrichen?
    weggelassen, gestrichen = [], 0
    if cv:
        drin = {e.get("station") for x in cv.get("abschnitte", []) for e in x.get("eintraege", [])}
        for g in [d for d in drin if str(d).startswith("gruppe:")]:
            drin.update(db.gruppen().get(g.split(":", 1)[1], {}).get("stationen", []))
        weggelassen = [render._txt(x.get("titel"), "de") for sid, x in db.stationen(nur_aktiv=True).items() if sid not in drin]
        voll = o / f"v{v}_voll.json"
        if voll.exists():
            zaehl = lambda c: sum(len(e.get("punkte", [])) + 0 for x in c.get("abschnitte", []) for e in x.get("eintraege", []))
            gestrichen = max(0, zaehl(_json(voll)) - zaehl(cv))
    return {
        "meta": m,
        "weggelassen": weggelassen,
        "gestrichen": gestrichen,
        "anschreiben": ans.aktuell(bid) if av else None,
        "anschreiben_pdf": bool(av) and (o / f"anschreiben_v{av}.pdf").exists(),
        "dokumente": [{k: d.get(k) for k in ("id", "titel", "art", "datum", "fuer_mappe", "status", "dateiname", "sprachteile")}
                      for d in dokumente.liste() if d.get("status") == "analysiert"],
        "stelle": _json(o / "stelle.json"),
        "foto_standard": render.foto_zeigen(m.get("sprache", "de")),
        "version": v,
        "versionen": versionen(o, m),
        "anschreiben_versionen": sorted(int(x.group(1)) for p in o.glob("anschreiben_v*.json")
                                        if (x := re.fullmatch(r"anschreiben_v(\d+)\.json", p.name))),
        "cv": cv,
        "anzeige": render.aufloesen(cv, st) if cv else [],
        "pdf": (o / f"v{v}.pdf").exists(),
        "feedback": feedbacks,
        "anmerkungen": anmerkungen(bid),
        "status_liste": STATUS,
        "anlagenzeile_standard": ans.anlagenzeile_standard(),
        "pdf_motor": pdf.motor(),
        "mappe_vorschlag": [d["id"] for d in dokumente.liste() if d.get("status") == "analysiert"
                            and (d["id"] in gewaehlt if m.get("anlagen_auswahl_manuell") else d.get("fuer_mappe"))],
        "mappe_sprachen": {did: s for did, s in map(ans.anlage_teilen, m.get("anlagen") or []) if s},
    }


def _bezug_text(ziel: str, cv: Dict[str, Any], st: Dict[str, Dict[str, Any]]) -> str:
    """ziel: 'allgemein' | 'kopf' | 'kenntnisse' | 'e:<station>' | 'p:<station>:<index>'"""
    if ziel.startswith("frei:"):
        return f"Markierte Stelle im Lebenslauf: „{ziel[5:]}“"
    if ziel in ("allgemein", "kopf", "kenntnisse"):
        return {"allgemein": "gesamter Lebenslauf", "kopf": f"Headline „{cv.get('headline')}“",
                "kenntnisse": "Abschnitt Kenntnisse: " + "; ".join(f"{k['label']}: {k['wert']}" for k in cv.get("kenntnisse", []))}[ziel]
    teile = ziel.split(":")
    sid = teile[1] if len(teile) > 1 else ""
    titel = render._txt(st.get(sid, {}).get("titel"), cv.get("sprache", "de"))
    if teile[0] == "e":
        return f"Eintrag „{titel}“ ({sid})"
    if teile[0] == "p" and len(teile) == 3:
        for a in cv.get("abschnitte", []):
            for e in a.get("eintraege", []):
                if e.get("station") == sid:
                    i = int(teile[2])
                    if i < len(e.get("punkte", [])):
                        return f"Stichpunkt in „{titel}“ ({sid}): „{e['punkte'][i]['text']}“"
    return ziel


MAX_NEUE_REGELN = 2
REGEL_ZIELE = {"lebenslauf": ("cv",), "anschreiben": ("anschreiben",), "beide": ("cv", "anschreiben")}


def _regel_schluessel(text: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]+", " ", text.lower()).strip()


AUTO_KOMMENTAR = ("Bitte wieder aufnehmen", "Bitte den Eintrag", "Alles auf Deutsch übertragen", "Translate everything")


def fruehere_kommentare(ausser: str, n: int = 40) -> List[Dict[str, str]]:
    """Die letzten Anmerkungen aus anderen Bewerbungen. Damit erkennt Claude, wenn ein Wunsch wiederkommt,
    und merkt ihn als Regel (eine einzelne Runde sieht sonst nie, dass sie das schon fünfmal gehört hat)."""
    eintraege = []
    if not db.BEWERBUNGEN.exists():
        return []
    for o in db.BEWERBUNGEN.iterdir():
        f = o / "feedback.jsonl"
        if o.name == ausser or not f.exists():
            continue
        firma = o.name.split("_", 2)[-1].split("_")[0].replace("-", " ")
        for z in f.read_text(encoding="utf-8").splitlines():
            try:
                e = json.loads(z)
            except ValueError:
                continue
            for k in e.get("kommentare") or []:
                text = " ".join(str(k.get("text") or "").split())
                if text and not text.startswith(AUTO_KOMMENTAR):
                    eintraege.append((o.name, e.get("id", ""), {"firma": firma, "dokument": e.get("dokument", "cv"),
                                                               "bezug": " ".join(str(k.get("bezug") or "").split())[:90],
                                                               "text": text[:240]}))
    eintraege.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in eintraege[-n:]]


def regeln_merken(vorschlaege: Any, bid: str, dokument: str) -> List[str]:
    """Allgemeine Entscheidungen aus Anmerkungen ohne Rückfrage als Regel ablegen. Doppelte fallen weg, Fehler beim
    Schreiben dürfen die fertige Überarbeitung nicht stoppen. Abschaltbar: config.yaml → regeln_lernen."""
    if not db.config().get("regeln_lernen", True) or not isinstance(vorschlaege, list):
        return []
    gemerkt: List[str] = []
    for v in vorschlaege:
        if len(gemerkt) >= MAX_NEUE_REGELN:
            break
        if not isinstance(v, dict) or v.get("gilt_fuer") not in REGEL_ZIELE:
            continue
        text = " ".join(str(v.get("text") or "").split())
        if not text:
            continue
        schluessel = _regel_schluessel(text)
        ziele = [z for z in REGEL_ZIELE[v["gilt_fuer"]] if schluessel not in _regel_schluessel(db.regeln(z))]
        try:
            for z in ziele:
                db.regel_anhaengen(text, z)
            if ziele:
                db.verlauf_anhaengen({"bewerbung": bid, "dokument": dokument, "kommentar": "automatisch gemerkt",
                                      "umfang": "regel", "regel_text": text, "daten_aenderung": None})
                gemerkt.append(text)
        except OSError:
            continue
    return gemerkt


def feedback_anwenden(bid: str, kommentare: List[Dict[str, str]], fp: Fortschritt = _nichts) -> Dict[str, Any]:
    o = ordner(bid)
    m = meta(bid)
    cfg = db.config()
    cv = _json(o / f"v{m['version']}.json")
    st_alle = db.stationen()
    st = db.stationen(nur_aktiv=True)
    kom = [{"ziel": k.get("ziel", "allgemein"), "bezug": _bezug_text(k.get("ziel", "allgemein"), cv, st_alle),
            "text": k["text"].strip()} for k in kommentare if k.get("text", "").strip()]
    if not kom:
        raise ValueError("Keine Kommentare übergeben.")
    fp("Feedback wird umgesetzt und eingeordnet …")
    prompt = prompts.feedback(_json(o / "stelle.json"), cv, kom, db.person(), db.fuer_prompt(st), db.regeln(),
                              db.verlauf(), int(cfg.get("max_seiten", 1)), lesart=prompts.lesart(_json(o / "stelle.json"), m),
                              gemerkt=db.gelernte_regeln(), frueher=fruehere_kommentare(bid))
    zusatz = "Kommentare des Bewerbers (neue Fakten daraus sind belegt, Quelle 'station-id.neu'):\n" + \
        "\n".join(f"- {k['bezug']}: {k['text']}" for k in kom)
    lesart = {**prompts.lesart(_json(o / "stelle.json"), m), "kommentare": " ".join(k["text"] for k in kom)}
    neu, warnungen, roh = _erstellen_mit_pruefung(prompt, prompts.FEEDBACK_SCHEMA, st, m["sprache"], "feedback", fp, o,
                                                  "feedback", zusatz, lesart)
    m.update({"warnungen": warnungen, "begruendung": neu.get("begruendung", m.get("begruendung")),
              "abdeckung": neu.get("abdeckung", m.get("abdeckung")), "passung": neu.get("passung") or m.get("passung")})
    fp("Word-Datei wird erstellt …")
    final = _rendern_und_einpassen(o, m, neu, st, fp)
    hinweise = kommentare_pruefen(kom, _cv_text(final, st, m["sprache"]))
    if hinweise:
        m.setdefault("warnungen", []).extend(hinweise)
        _meta_speichern(o, m)
    fb = {"id": f"fb{datetime.now():%H%M%S}", "version": m["version"], "kommentare": kom, "einordnung": [],
          "aenderungen": roh.get("aenderungen", ""), "hinweise": hinweise, "bestaetigt": True,
          "gemerkt": regeln_merken(roh.get("neue_regeln"), bid, "cv")}
    with (o / "feedback.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(fb, ensure_ascii=False) + "\n")
    fp("Fertig.")
    return fb


SPRACH_KOMMENTAR = {
    "de": "Alles auf Deutsch übertragen (Inhalt, Auswahl und Reihenfolge gleich lassen). Anrede, Betreff und E-Mail ebenfalls auf Deutsch.",
    "en": "Translate everything into English (keep content, selection and order). Salutation, subject and e-mail in English as well.",
}


def sprache_wechseln(bid: str, sprache: str, fp: Fortschritt = _nichts) -> Dict[str, Any]:
    """Stellt eine Bewerbung auf eine andere Sprache um: neue Version von Lebenslauf und (falls vorhanden) Anschreiben."""
    if sprache not in SPRACH_KOMMENTAR:
        raise ValueError(f"Unbekannte Sprache „{sprache}“.")
    o = ordner(bid)
    m = meta(bid)
    if m.get("sprache") == sprache:
        raise ValueError("Die Bewerbung ist schon in dieser Sprache.")
    m["sprache"] = sprache
    _meta_speichern(o, m)
    kom = [{"ziel": "allgemein", "text": SPRACH_KOMMENTAR[sprache]}]
    fp("Lebenslauf wird übertragen …")
    feedback_anwenden(bid, kom, fp)
    if meta(bid).get("anschreiben_version"):
        from . import anschreiben as ans
        fp("Anschreiben wird übertragen …")
        ans.feedback(bid, kom, fp)
    fp("Fertig.")
    return meta(bid)


def _cv_text(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], sprache: str) -> str:
    teile = [cv.get("headline", "")]
    for b in render.aufloesen(cv, st):
        for e in b["eintraege"]:
            teile += [e["titel"], e["untertitel"]] + [p.get("text", "") for p in e["punkte"]]
        teile += [f"{k.get('label', '')} {k.get('wert', '')}" for k in b["kenntnisse"]]
    return " ".join(teile)


def kommentare_pruefen(kom: List[Dict[str, Any]], text: str) -> List[str]:
    """Deterministische Gegenprobe: Zahlen und Zitate aus den Kommentaren müssen danach im Dokument stehen."""
    t = text.lower()
    hinweise = []
    for k in kom:
        fehlt = [z for z in re.findall(r"\d+(?:[.,]\d+)?", k["text"]) if z not in t]
        fehlt += [q for q in re.findall(r'[„"]([^“"]{4,80})[“"]', k["text"]) if q.lower() not in t]
        if fehlt:
            hinweise.append(f"Evtl. nicht umgesetzt: „{k['text'][:90]}“ ({', '.join(fehlt)} steht nicht im Ergebnis) – "
                            "bitte prüfen und ggf. noch einmal anmerken.")
    return hinweise


def einordnung_bestaetigen(bid: str, fb_id: str, einordnung: List[Dict[str, Any]]) -> List[str]:
    """Schreibt bestätigte Regeln/Datenkorrekturen zurück und protokolliert alles für die Mustererkennung."""
    o = ordner(bid)
    pfad = o / "feedback.jsonl"
    eintraege = [json.loads(z) for z in pfad.read_text(encoding="utf-8").splitlines() if z.strip()]
    ziel = next((e for e in eintraege if e["id"] == fb_id), None)
    if not ziel:
        raise ValueError("Feedback nicht gefunden.")
    if ziel.get("bestaetigt"):
        raise ValueError("Dieses Feedback wurde bereits übernommen.")
    protokoll = []
    for e in einordnung:
        umfang = e.get("umfang")
        if umfang == "regel" and e.get("regel_text", "").strip():
            db.regel_anhaengen(e["regel_text"], "anschreiben" if ziel.get("dokument") == "anschreiben" else "cv")
            protokoll.append(f"Regel ergänzt: {e['regel_text']}")
        elif umfang == "daten" and e.get("daten_aenderung"):
            d = e["daten_aenderung"]
            protokoll.append(db.station_patch(d.get("station", ""), d.get("aktion", ""), d.get("fakt_id") or None,
                                              d.get("feld") or None, d.get("text", "")))
        db.verlauf_anhaengen({"bewerbung": bid, "dokument": ziel.get("dokument", "cv"), "kommentar": e.get("kommentar"), "umfang": umfang,
                              "regel_text": e.get("regel_text"), "daten_aenderung": e.get("daten_aenderung")})
    ziel["bestaetigt"] = True
    ziel["einordnung"] = einordnung
    pfad.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in eintraege), encoding="utf-8")
    if any(e.get("umfang") == "daten" for e in einordnung):
        neu_rendern(bid)
        protokoll.append("Aktuelle Version mit den korrigierten Daten (Titel, Zeiträume …) neu erzeugt.")
    return protokoll or ["Alles nur für diese Bewerbung – nichts Allgemeines geändert."]


def neu_rendern(bid: str) -> None:
    """Aktuelle Version ohne LLM neu erzeugen (z. B. nach Datenkorrektur oder geänderter Word-Vorlage)."""
    o = ordner(bid)
    m = meta(bid)
    v = m["version"]
    docx = o / f"v{v}.docx"
    seiten = _render_pdf(docx, _json(o / f"v{v}.json"), db.stationen(), _nichts, m.get("foto"))
    name = _dateiname(m)
    shutil.copy(docx, o / f"{name}.docx")
    if docx.with_suffix(".pdf").exists():
        shutil.copy(docx.with_suffix(".pdf"), o / f"{name}.pdf")
    m["seiten"] = seiten
    m["pdf_fehler"] = pdf.letzter_fehler() if seiten is None else ""
    _meta_speichern(o, m)


def foto_setzen(bid: str, foto: Optional[bool], fp: Fortschritt = _nichts) -> Dict[str, Any]:
    """Foto für diese Bewerbung an/aus (None = Standard aus config.yaml) und Lebenslauf + Anschreiben ohne KI neu erzeugen."""
    o = ordner(bid)
    m = meta(bid)
    m["foto"] = foto
    _meta_speichern(o, m)
    if m.get("version"):
        fp("Lebenslauf: Word-Datei und PDF (ohne KI) …")
        neu_rendern(bid)
    from . import anschreiben as ans
    if m.get("anschreiben_version"):
        fp("Anschreiben: Word-Datei und PDF (ohne KI) …")
        ans.neu_rendern(bid)
    return meta(bid)


def station_ergaenzen(freitext: str, station_id: Optional[str], fp: Fortschritt = _nichts) -> Dict[str, Any]:
    fp("Erzählung wird strukturiert …")
    st = db.stationen()
    roh = json.dumps(db.station_obj(station_id), ensure_ascii=False, indent=1) if station_id and station_id in st else ""
    schema_doku = (db.DATEN / "STATIONEN_SCHEMA.md").read_text(encoding="utf-8")
    res = _llm("station", prompts.station_ergaenzen(freitext, roh, schema_doku, list(st)), prompts.STATION_SCHEMA, "auswertung")
    sid = res["station"].get("id")
    res["vorher"] = db.station_obj(sid) if sid in st else None
    fp("Fertig.")
    return res


def station_aendern(station: Dict[str, Any], anweisung: str, fp: Fortschritt = _nichts) -> Dict[str, Any]:
    """Kleine Änderung per Anweisung („Mit Claude ändern“) – speichert nicht, liefert nur den Vorschlag."""
    fp("Claude ändert die Station …")
    return _llm("aendern", prompts.station_aendern(station, anweisung), prompts.STATION_AENDERN_SCHEMA, "kleinkram")
