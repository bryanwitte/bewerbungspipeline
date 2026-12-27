"""Anschreiben/Motivationsschreiben, E-Mail-Text und Bewerbungsmappe (PDF) für eine Bewerbung.

Dateien im Bewerbungsordner: anschreiben_v<n>.json/.docx/.pdf, Anschreiben_…docx/pdf (aktuell),
Bewerbungsmappe_….pdf. Feedback landet in derselben feedback.jsonl wie beim Lebenslauf (dokument="anschreiben").
"""
from __future__ import annotations

import copy
import json
import re
import shutil
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from docx import Document
from docx.text.paragraph import Paragraph

from . import db, dokumente, llm, pdf, pipeline, prompts, render, suchprofil

VORLAGE = db.ROOT / "vorlage" / "anschreiben.docx"
MONATE_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
             "November", "December"]
Fortschritt = Callable[[str], None]


def _nichts(_: str) -> None:
    pass


STANDARD_ZEITZONE = "Europe/Berlin"


def _zone() -> ZoneInfo:
    """config.yaml → zeitzone: das Datum gilt dort, wo das Unternehmen sitzt, nicht nach der Uhr des Rechners."""
    try:
        return ZoneInfo(str(db.config().get("zeitzone") or STANDARD_ZEITZONE))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(STANDARD_ZEITZONE)


def heute(jetzt: Optional[datetime] = None) -> date:
    return (jetzt or datetime.now(timezone.utc)).astimezone(_zone()).date()


def _datum_pruefen(wert: Any) -> Optional[date]:
    """Wunschdatum aus einer Anmerkung (JJJJ-MM-TT), sonst None."""
    try:
        return date.fromisoformat(str(wert or "").strip())
    except ValueError:
        return None


def _datum_uebernehmen(neu: Dict[str, Any], alt: Dict[str, Any]) -> Dict[str, Any]:
    """Gültiges neues Wunschdatum übernehmen, sonst das bisherige behalten; ohne beides gilt das heutige Datum."""
    d = _datum_pruefen(neu.get("datum")) or _datum_pruefen(alt.get("datum"))
    ohne = {k: v for k, v in neu.items() if k != "datum"}
    return {**ohne, "datum": d.isoformat()} if d else ohne


def anlagenzeile_standard() -> bool:
    """config.yaml → anschreiben_anlagenzeile (Einstellungen). Gilt, solange eine Anmerkung nichts anderes verlangt."""
    return bool(db.config().get("anschreiben_anlagenzeile", True))


def _wuensche_uebernehmen(neu: Dict[str, Any], alt: Dict[str, Any]) -> Dict[str, Any]:
    """Datum und Anlagenzeile sind Wünsche des Bewerbers: sie bleiben, wenn eine Überarbeitung die Felder nicht mitliefert.
    Gespeichert wird nur die Abweichung vom Standard aus config.yaml."""
    standard = anlagenzeile_standard()
    wert = neu.get("anlagenzeile") if isinstance(neu.get("anlagenzeile"), bool) else alt.get("anlagenzeile", standard)
    ohne = {k: v for k, v in _datum_uebernehmen(neu, alt).items() if k != "anlagenzeile"}
    return ohne if wert == standard else {**ohne, "anlagenzeile": wert}


def _ortdatum(sprache: str, datum: Any = None) -> str:
    person = db.person()
    ort = render._txt(person.get("ort"), sprache).split(",")[0]
    h = _datum_pruefen(datum) or heute()
    return f"{ort}, {h:%d.%m.%Y}" if sprache == "de" else f"{ort}, {h.day} {MONATE_EN[h.month - 1]} {h.year}"


def _stationen_auswahl(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], extra: Optional[Dict[str, Any]] = None,
                       text: str = "") -> List[str]:
    """Stationen fürs Anschreiben: nur was im Lebenslauf steht (spart ~30k Tokens gegenüber der ganzen Datenbank).
    Dazu: Stationen, die das bisherige Anschreiben zitiert, und Stationen, die in Kommentaren/Hinweisen genannt werden."""
    ids: List[str] = []

    def dazu(sid: str) -> None:
        if sid in st and sid not in ids:
            ids.append(sid)

    gruppen = db.gruppen()
    for a in cv.get("abschnitte", []):
        for e in a.get("eintraege", []):
            sid = str(e.get("station", ""))
            if sid.startswith("gruppe:"):
                for mitglied in (gruppen.get(sid.split(":", 1)[1]) or {}).get("stationen", []):
                    dazu(mitglied)
            else:
                dazu(sid)
    for ab in (extra or {}).get("absaetze", []):
        for q in ab.get("quellen", []):
            dazu(str(q).split(".", 1)[0])
    def norm(x: str) -> str:
        return re.sub(r"[^0-9a-zäöüß]", "", x.lower())

    t = norm(text or "")
    if t:
        for sid, s in st.items():
            namen = {sid, sid.replace("-", " "), str(s.get("organisation") or "")} | {
                str(v) for feld in ("titel", "untertitel") for v in ((s.get(feld) or {}).values()
                                                                     if isinstance(s.get(feld), dict) else [s.get(feld) or ""])}
            if any(len(norm(n)) >= 4 and norm(n) in t for n in namen):
                dazu(sid)
    return ids


def _kontext(o: Path, m: Dict[str, Any], extra: Optional[Dict[str, Any]] = None, text: str = "") -> str:
    cv = json.loads((o / f"v{m['version']}.json").read_text(encoding="utf-8")) if m.get("version") else {}
    st = db.stationen(nur_aktiv=True)
    if cv.get("abschnitte"):
        ids = _stationen_auswahl(cv, st, extra, " ".join([text, m.get("hinweise", ""), (m.get("lead") or {}).get("details", "")]))
        auswahl = {sid: st[sid] for sid in ids}
        sp = m.get("sprache", "de")
        weitere = "\n".join(f"- {sid}: {render._txt(s.get('titel'), sp)}, {s.get('organisation') or render._txt(s.get('untertitel'), sp)}"
                            f" ({render.datum(s, sp)})" for sid, s in st.items() if sid not in auswahl)
    else:  # noch kein Lebenslauf: ganze Datenbank
        auswahl, weitere = st, ""
    return prompts._anschreiben_kontext(
        json.loads((o / "stelle.json").read_text(encoding="utf-8")), cv, db.person(), db.fuer_prompt(auswahl),
        dokumente.fuer_prompt(), db.regeln("anschreiben"), m.get("lead") or {}, m.get("hinweise", ""),
        m=m, weitere_stationen=weitere, verfuegbarkeit=_verfuegbarkeit(m))


def _verfuegbarkeit(m: Dict[str, Any]) -> str:
    """Eigener Zeitraum der Bewerbung (z. B. aus der Warteschlange) ersetzt das Suchprofil ganz, damit dessen
    Hintergrund (etwa der Master-Start) nicht ins Anschreiben rutscht."""
    eigen = str(m.get("verfuegbarkeit") or "").strip()
    if eigen:
        return (f"Für diese Bewerbung festgelegt: verfügbar {eigen}, in Vollzeit. Nur Start und Dauer nennen, "
                "keine Gründe dafür (Studium, Master) und keinen Endtermin dazuerfinden.")
    return suchprofil.verfuegbarkeit_text()


FLOSKELN = [r"hiermit bewerbe ich mich", r"mit gro(ß|ss)em interesse", r"traum(arbeitgeber|job)", r"leidenschaftlich",
            r"\bdynamisch", r"\bteamfähig", r"\bbelastbar", r"i am writing to (apply|express)", r"\bpassionate\b",
            r"dream (job|company)", r"i am excited to apply"]


def _pruefen(a: Dict[str, Any], m: Optional[Dict[str, Any]] = None) -> List[str]:
    ids = db.fakt_ids(db.stationen()) | {d["id"] for d in dokumente.liste()}
    warnungen = []
    for i, ab in enumerate(a.get("absaetze", []), 1):
        for q in ab.get("quellen", []):
            if q not in ids and not q.endswith(".neu") and not str(q).startswith("person.motivation"):
                warnungen.append(f"Absatz {i}: unbekannte Quelle „{q}“ – Aussage bitte prüfen.")
    gueltig = {d["id"] for d in dokumente.liste()}
    a["anlagen"] = [x for x in a.get("anlagen", []) if x in gueltig]
    texte = [a.get("betreff", "")] + [x.get("text", "") for x in a.get("absaetze", [])] + [(a.get("email") or {}).get("text", "")]
    if any(re.search(r"[—–]", t or "") for t in texte):
        warnungen.append("Im Text steht noch ein Gedankenstrich (Humanizer-Regel) – ggf. per Anmerkung ändern lassen.")
    fliess = " ".join(x.get("text", "") for x in a.get("absaetze", []))
    for muster in FLOSKELN:
        treffer = re.search(muster, fliess, re.I)
        if treffer:
            warnungen.append(f"Floskel im Anschreiben: „{treffer.group(0)}“ – lieber konkret formulieren.")
    if m:
        firma = (m.get("firma") or "").strip()
        kern = re.split(r"[\s,(]", firma)[0] if firma else ""
        if len(kern) >= 3 and kern.lower() not in fliess.lower():
            warnungen.append(f"Der Firmenname „{firma}“ kommt im Anschreiben nicht vor – wirkt schnell austauschbar.")
        try:
            stelle = json.loads((pipeline.ordner(m["id"]) / "stelle.json").read_text(encoding="utf-8"))
            von, bis = prompts.stil_bestimmen(stelle, m)["woerter"]
            n = len(fliess.split())
            if n > bis * 1.2:
                warnungen.append(f"Anschreiben hat {n} Wörter, für diesen Unternehmenstyp sind {von}–{bis} üblich.")
            lesart = prompts.lesart(stelle, m)
            if lesart["zahlen"] == "sparsam":
                for ab in a.get("absaetze", []):
                    z = prompts.ungefaehre_zahl(ab.get("text", ""))
                    if z:
                        warnungen.append(f"Ungefähre Zahl im Anschreiben („{z}“) – für diese Stelle lieber ohne Zahl.")
            unklar = sorted({b for ab in a.get("absaetze", []) for b in prompts.unklare_begriffe(ab.get("text", ""), lesart)})
            if unklar:
                warnungen.append("Evtl. unklare Begriffe für diese Leser: " + ", ".join(f"„{b}“" for b in unklar) + ".")
        except (OSError, ValueError, KeyError):
            pass
    return warnungen


def rendern(a: Dict[str, Any], ziel: Path, foto: Optional[bool] = None, mit_lebenslauf: bool = True) -> None:
    """mit_lebenslauf: Lebenslauf in der Zeile „Anlagen“ nennen. Ohne Anlagen entfällt die Zeile."""
    sprache = a.get("sprache", "de")
    person = db.person()
    doc = Document(str(VORLAGE))
    body = doc.element.body
    keys = ("EMPFAENGER_1", "EMPFAENGER", "ORTDATUM", "BETREFF", "ANREDE", "ABSATZ", "GRUSS", "NAME", "ANLAGEN")
    muster: Dict[str, Any] = {}
    for p in list(doc.paragraphs):
        for k in keys:
            if "{{" + k + "}}" in p.text and k not in muster:
                muster[k] = p._p
                break
    for el in muster.values():
        body.remove(el)
    ersetzungen = {**render.kopf_ersetzungen(person, sprache), "{{HEADLINE}}": ""}
    # Headline aus dem Lebenslauf derselben Bewerbung übernehmen (wird vom Aufrufer gesetzt)
    ersetzungen["{{HEADLINE}}"] = (a.get("_headline") or "").upper()
    for p in doc.paragraphs:
        for r in p.runs:
            for alt, neu in ersetzungen.items():
                if alt in r.text:
                    r.text = r.text.replace(alt, neu)
    sectPr = body.sectPr

    def neu(k: str, text: str) -> None:
        if k not in muster:
            return
        el = copy.deepcopy(muster[k])
        sectPr.addprevious(el)
        par = Paragraph(el, doc._body)
        if par.runs:
            par.runs[0].text = text
            for r in par.runs[1:]:
                r.text = ""

    empf = [z for z in a.get("empfaenger", []) if z.strip()] or [" "]
    neu("EMPFAENGER_1", empf[0])
    for z in empf[1:]:
        neu("EMPFAENGER", z)
    neu("ORTDATUM", _ortdatum(sprache, a.get("datum")))
    neu("BETREFF", a.get("betreff", ""))
    neu("ANREDE", a.get("anrede", ""))
    for ab in a.get("absaetze", []):
        neu("ABSATZ", ab.get("text", "").strip())
    neu("GRUSS", a.get("gruss", ""))
    neu("NAME", person.get("name", ""))
    titel = {d["id"]: dokumente.anlagen_name(d, sprache) for d in dokumente.liste()}
    anlagen = (["Lebenslauf" if sprache == "de" else "CV"] if mit_lebenslauf else []) + \
        [titel[x] for x in a.get("anlagen", []) if x in titel]
    if anlagen and a.get("anlagenzeile", anlagenzeile_standard()):
        neu("ANLAGEN", ("Anlagen: " if sprache == "de" else "Enclosures: ") + ", ".join(anlagen))
    doc.core_properties.title = ("Anschreiben " if sprache == "de" else "Cover Letter ") + person.get("name", "")
    doc.core_properties.author = person.get("name", "")
    render.ats_aufbereiten(doc, sprache, foto)
    doc.save(str(ziel))


def _namensteil(m: Dict[str, Any]) -> str:
    return f"{pipeline.name_kurz(db.person().get('name', ''))}_{pipeline.firma_kurz(m.get('firma', ''))}"


def _dateiname(m: Dict[str, Any], art: str) -> str:
    if m.get("sprache") == "en":
        return f"{'Motivation_Letter' if art == 'motivationsschreiben' else 'Cover_Letter'}_{_namensteil(m)}"
    return f"{'Motivationsschreiben' if art == 'motivationsschreiben' else 'Anschreiben'}_{_namensteil(m)}"


def _mappe_name(m: Dict[str, Any]) -> str:
    """z. B. Bewerbungsmappe_MaxMustermann_Acme.pdf"""
    return f"{'Application' if m.get('sprache') == 'en' else 'Bewerbungsmappe'}_{_namensteil(m)}.pdf"


def _speichern(o: Path, m: Dict[str, Any], a: Dict[str, Any], fp: Fortschritt) -> Dict[str, Any]:
    """Neue Version rendern, Länge prüfen (ggf. kürzen) und ablegen."""
    version = int(m.get("anschreiben_version", 0)) + 1
    cv_pfad = o / f"v{m['version']}.json"
    headline = json.loads(cv_pfad.read_text(encoding="utf-8")).get("headline", "") if cv_pfad.exists() else ""
    docx = o / f"anschreiben_v{version}.docx"
    seiten: Optional[int] = None
    for versuch in range(3):
        a["_headline"] = headline
        rendern(a, docx, m.get("foto"))
        fp("PDF wird erzeugt …")
        try:
            if pdf.erzeugen(docx, docx.with_suffix(".pdf")):
                seiten = pdf.seiten(docx.with_suffix(".pdf"))
        except Exception as e:  # noqa: BLE001
            fp(f"PDF fehlgeschlagen: {e}")
        if not seiten or seiten <= 1 or versuch == 2:
            break
        fp(f"Anschreiben hat {seiten} Seiten – wird gekürzt …")
        a = _wuensche_uebernehmen(pipeline._llm("anschreiben_kuerzen", prompts.anschreiben_kuerzen(a, seiten), prompts.ANSCHREIBEN_SCHEMA, "kleinkram", o), a)
    a.pop("_headline", None)
    a["_warnungen"] = _pruefen(a, m) + ([f"Anschreiben hat {seiten} Seiten."] if seiten and seiten > 1 else [])
    (o / f"anschreiben_v{version}.json").write_text(json.dumps(a, ensure_ascii=False, indent=2), encoding="utf-8")
    name = _dateiname(m, a.get("art", "anschreiben"))
    shutil.copy(docx, o / f"{name}.docx")
    if docx.with_suffix(".pdf").exists():
        shutil.copy(docx.with_suffix(".pdf"), o / f"{name}.pdf")
    m.update({"anschreiben_version": version, "anschreiben_datei": name, "anschreiben_seiten": seiten})
    if not m.get("anlagen_auswahl_manuell"):
        m["anlagen"] = a.get("anlagen", [])
    pipeline._meta_speichern(o, m)
    return a


def _humanisieren(o: Path, a: Dict[str, Any], sprache: str, fp: Fortschritt, kommentare: str = "") -> Dict[str, Any]:
    """Zweiter Durchgang mit dem Humanizer-Skill (abschaltbar in config.yaml → humanizer.anschreiben).
    Übernimmt nur die Texte; Empfänger, Anlagen und Quellen bleiben vom Original. Bei Fehlern bleibt das Original."""
    if not (db.config().get("humanizer") or {}).get("anschreiben", True):
        return a
    fp("Texte werden mit dem Humanizer überarbeitet …")
    sauber = {k: v for k, v in a.items() if not k.startswith("_")}
    try:
        h = pipeline._llm("humanizer", prompts.humanisieren(sauber, sprache, db.regeln("anschreiben"), kommentare), prompts.ANSCHREIBEN_SCHEMA, "humanizer", o,
                          system=prompts.humanizer_system())
    except Exception as e:  # noqa: BLE001
        fp(f"Humanizer übersprungen ({e}).")
        return a
    neu = dict(a)
    for k in ("betreff", "anrede", "gruss"):
        if str(h.get(k, "")).strip():
            neu[k] = h[k]
    alte = a.get("absaetze", [])
    neue = h.get("absaetze", [])
    if neue and all(str(x.get("text", "")).strip() for x in neue):
        if len(neue) == len(alte):
            neu["absaetze"] = [{**alt, "text": n["text"]} for alt, n in zip(alte, neue)]
        else:  # Absätze zusammengelegt/geteilt: Quellen zusammenführen
            alle_q = sorted({q for x in alte for q in x.get("quellen", [])})
            neu["absaetze"] = [{"text": n["text"], "quellen": n.get("quellen") or alle_q} for n in neue]
    if isinstance(h.get("email"), dict) and str(h["email"].get("text", "")).strip():
        neu["email"] = {**a.get("email", {}), "betreff": h["email"].get("betreff") or a.get("email", {}).get("betreff", ""),
                        "text": h["email"]["text"]}
    return neu


def erstellen(bid: str, art: str = "auto", fp: Fortschritt = _nichts) -> Dict[str, Any]:
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    fp("Anschreiben und E-Mail werden geschrieben …")
    stelle = json.loads((o / "stelle.json").read_text(encoding="utf-8"))
    woerter = prompts.stil_bestimmen(stelle, m)["woerter"]
    a = pipeline._llm("anschreiben", prompts.anschreiben_erstellen(_kontext(o, m), m.get("sprache", "de"), art, woerter),
                      prompts.ANSCHREIBEN_SCHEMA, "anschreiben", o)
    a = {k: v for k, v in a.items() if k not in ("datum", "anlagenzeile")}  # Wünsche kommen erst per Anmerkung
    a = _humanisieren(o, a, m.get("sprache", "de"), fp)
    a = _speichern(o, m, a, fp)
    fp("Fertig.")
    return a


def neu_rendern(bid: str) -> None:
    """Aktuelles Anschreiben ohne KI neu erzeugen (z. B. nach Umschalten des Fotos)."""
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    v = int(m.get("anschreiben_version", 0))
    if not v:
        return
    a = json.loads((o / f"anschreiben_v{v}.json").read_text(encoding="utf-8"))
    cv_pfad = o / f"v{m['version']}.json"
    a["_headline"] = json.loads(cv_pfad.read_text(encoding="utf-8")).get("headline", "") if cv_pfad.exists() else ""
    docx = o / f"anschreiben_v{v}.docx"
    rendern(a, docx, m.get("foto"))
    try:
        pdf.erzeugen(docx, docx.with_suffix(".pdf"))
    except Exception:  # noqa: BLE001 – Word-Datei ist trotzdem aktuell
        pass
    name = _dateiname(m, a.get("art", "anschreiben"))
    shutil.copy(docx, o / f"{name}.docx")
    if docx.with_suffix(".pdf").exists():
        shutil.copy(docx.with_suffix(".pdf"), o / f"{name}.pdf")


def aktuell(bid: str, version: Optional[int] = None) -> Optional[Dict[str, Any]]:
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    v = version or m.get("anschreiben_version")
    p = o / f"anschreiben_v{v}.json"
    return json.loads(p.read_text(encoding="utf-8")) if v and p.exists() else None


def _bezug(ziel: str, a: Dict[str, Any]) -> str:
    if ziel.startswith("frei:"):
        return f"Markierte Stelle: „{ziel[5:]}“"
    if ziel.startswith("a:"):
        i = int(ziel[2:])
        if i < len(a.get("absaetze", [])):
            return f"Absatz {i + 1}: „{a['absaetze'][i]['text']}“"
    return {"betreff": f"Betreff „{a.get('betreff')}“", "email": f"E-Mail-Text: „{a.get('email', {}).get('text', '')}“",
            "anrede": f"Anrede „{a.get('anrede')}“"}.get(ziel, "gesamtes Anschreiben")


def feedback(bid: str, kommentare: List[Dict[str, str]], fp: Fortschritt = _nichts) -> Dict[str, Any]:
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    a = aktuell(bid)
    if not a:
        raise ValueError("Es gibt noch kein Anschreiben.")
    kom = [{"ziel": k.get("ziel", "allgemein"), "bezug": _bezug(k.get("ziel", "allgemein"), a), "text": k["text"].strip()}
           for k in kommentare if k.get("text", "").strip()]
    if not kom:
        raise ValueError("Keine Kommentare übergeben.")
    fp("Feedback wird umgesetzt und eingeordnet …")
    sauber = {k: v for k, v in a.items() if not k.startswith("_")}
    roh = pipeline._llm("anschreiben_feedback", prompts.anschreiben_feedback(_kontext(o, m, sauber, " ".join(k["text"] for k in kom)), sauber, kom, db.verlauf(),
                                                                            heute=f"{heute().isoformat()} ({_zone().key})", gemerkt=db.gelernte_regeln(),
                                                                            frueher=pipeline.fruehere_kommentare(bid)),
                        prompts.ANSCHREIBEN_FEEDBACK_SCHEMA, "feedback", o)
    ueberarbeitet = _wuensche_uebernehmen(roh["anschreiben"], a)
    neu = _speichern(o, m, _humanisieren(o, ueberarbeitet, m.get("sprache", "de"), fp,
                                         "\n".join(f"  - {k['bezug']}: {k['text']}" for k in kom)), fp)
    text = " ".join([neu.get("betreff", "")] + [x.get("text", "") for x in neu.get("absaetze", [])]
                    + [(neu.get("email") or {}).get("text", ""), (neu.get("email") or {}).get("betreff", "")])
    hinweise = pipeline.kommentare_pruefen(kom, text)
    fb = {"id": f"fb{datetime.now():%H%M%S}", "dokument": "anschreiben", "version": m["anschreiben_version"],
          "kommentare": kom, "einordnung": [], "aenderungen": roh.get("aenderungen", ""), "hinweise": hinweise,
          "bestaetigt": True, "gemerkt": pipeline.regeln_merken(roh.get("neue_regeln"), bid, "anschreiben")}
    with (o / "feedback.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(fb, ensure_ascii=False) + "\n")
    fp("Fertig.")
    return {"anschreiben": neu, "feedback": fb}


# ---------------------------------------------------------------- Bewerbungsmappe

def _als_pdf(datei: Path, arbeit: Path) -> Optional[Path]:
    if datei.suffix == ".pdf":
        return datei
    if datei.suffix in (".png", ".jpg", ".jpeg", ".webp", ".gif"):
        from PIL import Image
        ziel = arbeit / (datei.stem + "_bild.pdf")
        Image.open(datei).convert("RGB").save(ziel, "PDF", resolution=150)
        return ziel
    if datei.suffix == ".docx":
        kopie = arbeit / (datei.parent.name + ".docx")
        shutil.copy(datei, kopie)
        ziel = kopie.with_suffix(".pdf")
        return ziel if pdf.erzeugen(kopie, ziel) else None
    return None


def anlage_teilen(eintrag: str) -> Tuple[str, str]:
    """„did@en“ → (did, "en"); ohne Zusatz (did, ""). „alle“ = das ganze Dokument in allen Sprachen."""
    did, _, sprache = str(eintrag).partition("@")
    return did, sprache


def _anlage_als_pdf(eintrag: str, sprache_bewerbung: str, arbeit: Path) -> Optional[Path]:
    """Mehrsprachige Dokumente: gewählte Sprache, ohne Wahl die der Bewerbung (sonst das ganze Dokument)."""
    did, wahl = anlage_teilen(eintrag)
    if wahl != "alle":
        teil = dokumente.teil_als_pdf(did, wahl or sprache_bewerbung, arbeit)
        if teil:
            return teil
    return _als_pdf(dokumente.original(did), arbeit)


def _pdf_sicherstellen(ziel: Path, was: str) -> Path:
    """Fehlt das PDF (z. B. weil Word beim Erstellen streikte), jetzt noch einmal versuchen."""
    if not ziel.exists() and ziel.with_suffix(".docx").exists():
        try:
            pdf.erzeugen(ziel.with_suffix(".docx"), ziel)
        except Exception:  # noqa: BLE001
            pass
    if not ziel.exists():
        raise ValueError(f"Für {was} gibt es kein PDF: {pdf.letzter_fehler() or 'Word/LibreOffice nötig.'}")
    return ziel


def _versionen_fuer_mappe(o: Path, m: Dict[str, Any], cv_version: Optional[int],
                         anschreiben_version: Optional[int]) -> Tuple[int, int]:
    """Gewählte Versionen prüfen; ohne Angabe gelten die aktuellen."""
    cv_v = int(cv_version or m.get("version") or 0)
    if cv_version and cv_v not in pipeline.versionen(o, m):
        raise ValueError(f"Lebenslauf-Version {cv_v} gibt es in dieser Bewerbung nicht.")
    an_v = int(anschreiben_version or m.get("anschreiben_version") or 0)
    if anschreiben_version and not (o / f"anschreiben_v{an_v}.json").exists():
        raise ValueError(f"Anschreiben-Version {an_v} gibt es in dieser Bewerbung nicht.")
    return cv_v, an_v


def _anschreiben_fuer_mappe(o: Path, m: Dict[str, Any], an_v: int, cv_v: int, anlagen: List[str],
                            mit_lebenslauf: bool, arbeit: Path, anlagenzeile: Optional[bool] = None) -> Path:
    """Gewählte Anschreiben-Version mit einer Anlagenzeile passend zur Mappe rendern (gespeicherte Version bleibt)."""
    a = json.loads((o / f"anschreiben_v{an_v}.json").read_text(encoding="utf-8"))
    cv_pfad = o / f"v{cv_v}.json"
    headline = json.loads(cv_pfad.read_text(encoding="utf-8")).get("headline", "") if cv_v and cv_pfad.exists() else ""
    docx = arbeit / f"{_dateiname(m, a.get('art', 'anschreiben'))}.docx"
    wahl = {} if anlagenzeile is None else {"anlagenzeile": anlagenzeile}
    rendern({**a, **wahl, "anlagen": anlagen, "_headline": headline}, docx, m.get("foto"), mit_lebenslauf=mit_lebenslauf)
    try:
        ok = pdf.erzeugen(docx, docx.with_suffix(".pdf"))
    except Exception as e:  # noqa: BLE001
        raise ValueError(f"Für das Anschreiben gibt es kein PDF: {e}")
    if not ok:
        raise ValueError(f"Für das Anschreiben gibt es kein PDF: {pdf.letzter_fehler() or 'Word/LibreOffice nötig.'}")
    return docx.with_suffix(".pdf")


def mappe_erstellen(bid: str, anlagen: List[str], mit_anschreiben: bool = True, fp: Fortschritt = _nichts,
                    mit_lebenslauf: bool = True, cv_version: Optional[int] = None,
                    anschreiben_version: Optional[int] = None, anlagenzeile: Optional[bool] = None) -> Dict[str, Any]:
    """Anschreiben → Lebenslauf → Anlagen als ein PDF. Versionen frei wählbar (Standard: die aktuellen);
    die Zeile „Anlagen“ im Anschreiben nennt genau, was in der Mappe steckt."""
    from pypdf import PdfReader, PdfWriter
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    cv_v, an_v = _versionen_fuer_mappe(o, m, cv_version, anschreiben_version)
    mit_anschreiben = mit_anschreiben and bool(an_v)
    mit_lebenslauf = mit_lebenslauf and bool(cv_v)
    if not mit_anschreiben and not mit_lebenslauf and not anlagen:
        raise ValueError("Nichts ausgewählt.")
    m["anlagen"] = anlagen
    m["anlagen_auswahl_manuell"] = True
    pipeline._meta_speichern(o, m)
    fp("Bewerbungsmappe wird zusammengestellt …")
    arbeit = o / "_mappe_tmp"
    arbeit.mkdir(exist_ok=True)
    try:
        lebenslauf = [_pdf_sicherstellen(o / f"v{cv_v}.pdf", "den Lebenslauf")] if mit_lebenslauf else []
        anhang, ok_ids, fehlend = [], [], []
        for eintrag in anlagen:
            try:
                p = _anlage_als_pdf(eintrag, m.get("sprache", "de"), arbeit)
            except FileNotFoundError:
                p = None
            if p:
                anhang.append(p)
                ok_ids.append(anlage_teilen(eintrag)[0])
            else:
                fehlend.append(eintrag)
        brief = [_anschreiben_fuer_mappe(o, m, an_v, cv_v, ok_ids, mit_lebenslauf, arbeit, anlagenzeile)] if mit_anschreiben else []
        w = PdfWriter()
        for t in brief + lebenslauf + anhang:
            for page in PdfReader(str(t)).pages:
                w.add_page(page)
        try:
            w.compress_identical_objects()
        except Exception:  # noqa: BLE001
            pass
        name = _mappe_name(m)
        with (o / name).open("wb") as f:
            w.write(f)
    finally:
        shutil.rmtree(arbeit, ignore_errors=True)
    groesse = (o / name).stat().st_size
    m["mappe"] = {"datei": name, "groesse": groesse, "seiten": len(PdfReader(str(o / name)).pages),
                  "fehlend": fehlend, "erstellt": datetime.now().isoformat(timespec="seconds"),
                  "lebenslauf_version": cv_v if mit_lebenslauf else None,
                  "anschreiben_version": an_v if mit_anschreiben else None}
    pipeline._meta_speichern(o, m)
    fp("Fertig.")
    return {"datei": name, "groesse": groesse, "fehlend": fehlend}
