"""Dokumente (Zeugnisse, Zertifikate, Notenspiegel …): hochladen, von Claude lesen, taggen, beschreiben
und als Markdown ablegen – damit Anschreiben und Bewerbungsmappe sie direkt nutzen können.

Ablage: daten/dokumente/<id>/  →  original.<ext>, inhalt.md, meta.json
PDFs und Bilder liest Claude selbst (auch gescannte Dokumente, ohne eigenes OCR).
"""
from __future__ import annotations

import json
import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from . import db, llm, prompts

ORDNER = db.DATEN / "dokumente"
LESBAR_DURCH_CLAUDE = {".pdf", ".png", ".jpg", ".jpeg", ".gif", ".webp"}
TEXT = {".txt", ".md"}
ERLAUBT = LESBAR_DURCH_CLAUDE | TEXT | {".docx"}

Fortschritt = Callable[[str], None]


def _ordner(did: str) -> Path:
    if not re.fullmatch(r"[a-z0-9-]+", did or ""):
        raise FileNotFoundError(did)
    p = ORDNER / did
    if not p.is_dir():
        raise FileNotFoundError(did)
    return p


def _meta_schreiben(o: Path, m: Dict[str, Any]) -> None:
    (o / "meta.json").write_text(json.dumps(m, ensure_ascii=False, indent=2), encoding="utf-8")


def meta(did: str) -> Dict[str, Any]:
    return json.loads((_ordner(did) / "meta.json").read_text(encoding="utf-8"))


def original(did: str) -> Path:
    o = _ordner(did)
    treffer = [p for p in o.iterdir() if p.name.startswith("original.")]
    if not treffer:
        raise FileNotFoundError(did)
    return treffer[0]


def liste() -> List[Dict[str, Any]]:
    out = []
    if not ORDNER.exists():
        return out
    for o in sorted(ORDNER.iterdir(), reverse=True):
        if (o / "meta.json").exists():
            out.append(json.loads((o / "meta.json").read_text(encoding="utf-8")))
    return out


def details(did: str) -> Dict[str, Any]:
    o = _ordner(did)
    md = (o / "inhalt.md").read_text(encoding="utf-8") if (o / "inhalt.md").exists() else ""
    return {**meta(did), "markdown": md}


def speichern(dateiname: str, inhalt: bytes) -> str:
    endung = Path(dateiname).suffix.lower()
    if endung not in ERLAUBT:
        raise ValueError(f"Dateityp {endung or '?'} wird nicht unterstützt (erlaubt: {', '.join(sorted(ERLAUBT))}).")
    did = f"{datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:4]}"
    o = ORDNER / did
    o.mkdir(parents=True)
    (o / f"original{endung}").write_bytes(inhalt)
    _meta_schreiben(o, {"id": did, "dateiname": dateiname, "endung": endung, "groesse": len(inhalt),
                        "hochgeladen": datetime.now().isoformat(timespec="seconds"), "status": "wartet",
                        "titel": Path(dateiname).stem, "tags": [], "stationen": [], "fuer_mappe": False})
    return did


def _docx_text(pfad: Path) -> str:
    from docx import Document
    d = Document(str(pfad))
    teile = [p.text for p in d.paragraphs if p.text.strip()]
    for t in d.tables:
        for row in t.rows:
            teile.append(" | ".join(c.text.strip() for c in row.cells))
    return "\n".join(teile)


# ---------------------------------------------------------------- mehrsprachige Dokumente

# häufige Wörter je Sprache; reicht für Zeugnisse und Notenspiegel, die erst deutsch und dann englisch kommen
WOERTER = {
    "de": {"und", "der", "die", "das", "nicht", "wird", "für", "mit", "von", "zur", "zum", "ist", "den", "dem", "des",
           "eine", "ein", "auf", "datum", "note", "fächer", "prüfung", "prüfungsamt", "erläuterungen", "bescheinigung",
           "geburtsdatum", "geburtsort", "studiengang", "nachname", "vorname", "zeugnis", "semester"},
    "en": {"the", "and", "not", "is", "of", "for", "with", "to", "this", "be", "an", "at", "date", "grade", "courses",
           "examination", "examinations", "explanations", "certification", "birth", "course", "family", "name", "first",
           "degree", "transcript", "records", "university"},
}


def _sprache_der_seite(text: str) -> Optional[str]:
    woerter = re.findall(r"[a-zäöüß]+", text.lower())
    punkte = {s: sum(w in liste for w in woerter) for s, liste in WOERTER.items()}
    beste = max(punkte, key=punkte.get)
    andere = min(punkte.values())
    return beste if punkte[beste] >= 3 and punkte[beste] >= 2 * andere else None


def sprachteile_aus_texten(texte: List[str]) -> List[Dict[str, Any]]:
    """Zusammenhängende Seitenblöcke je Sprache, z. B. [{de, 1–4}, {en, 5–8}]. Leer, wenn das Dokument nur eine Sprache
    hat, die Sprachen sich abwechseln oder kein Text lesbar ist. Seiten ohne klare Sprache zählen zum Block davor."""
    sprachen = [_sprache_der_seite(t or "") for t in texte]
    erste = next((s for s in sprachen if s), None)
    if not erste:
        return []
    bloecke: List[Dict[str, Any]] = []
    for i, s in enumerate(sprachen, 1):
        s = s or (bloecke[-1]["sprache"] if bloecke else erste)
        if bloecke and bloecke[-1]["sprache"] == s:
            bloecke[-1]["bis"] = i
        else:
            bloecke.append({"sprache": s, "von": i, "bis": i})
    namen = [b["sprache"] for b in bloecke]
    return bloecke if len(bloecke) > 1 and len(set(namen)) == len(namen) else []


def sprachteile_erkennen(pfad: Path) -> List[Dict[str, Any]]:
    if pfad.suffix.lower() != ".pdf":
        return []
    try:
        from pypdf import PdfReader
        return sprachteile_aus_texten([(s.extract_text() or "") for s in PdfReader(str(pfad)).pages])
    except Exception:  # noqa: BLE001 – im Zweifel als ein Dokument behandeln
        return []


def teil_als_pdf(did: str, sprache: str, ziel_ordner: Path) -> Optional[Path]:
    """Nur die Seiten einer Sprache als eigenes PDF; None, wenn das Dokument diese Sprache nicht getrennt enthält."""
    teil = next((t for t in meta(did).get("sprachteile") or [] if t.get("sprache") == sprache), None)
    datei = original(did)
    if not teil or datei.suffix.lower() != ".pdf":
        return None
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(str(datei))
    w = PdfWriter()
    for nr in range(int(teil["von"]), min(int(teil["bis"]), len(r.pages)) + 1):
        w.add_page(r.pages[nr - 1])
    ziel = ziel_ordner / f"{did}_{sprache}.pdf"
    with ziel.open("wb") as f:
        w.write(f)
    return ziel


def _pdf_text(pfad: Path) -> str:
    try:
        from pypdf import PdfReader
        r = PdfReader(str(pfad))
        return "\n".join((p.extract_text() or "") for p in r.pages[:15])
    except Exception:  # noqa: BLE001
        return ""


def analysieren(did: str, fp: Fortschritt = lambda _: None) -> Dict[str, Any]:
    o = _ordner(did)
    m = meta(did)
    datei = original(did)
    m["status"] = "laeuft"
    _meta_schreiben(o, m)
    fp(f"Claude liest „{m['dateiname']}“ …")
    try:
        lesen = None
        if datei.suffix in LESBAR_DURCH_CLAUDE:
            hinweis = f"Lies die Datei „{datei.name}“ im aktuellen Ordner mit dem Read-Tool (alle Seiten)."
            if datei.suffix == ".pdf":
                vorab = _pdf_text(datei)
                if len(vorab) > 200:
                    hinweis += f"\nZur Kontrolle der automatisch extrahierte Text (kann Fehler enthalten):\n<extrakt>\n{vorab[:20000]}\n</extrakt>"
            lesen = o
        elif datei.suffix == ".docx":
            hinweis = f"<dokument>\n{_docx_text(datei)[:40000]}\n</dokument>"
        else:
            hinweis = f"<dokument>\n{datei.read_text(encoding='utf-8', errors='replace')[:40000]}\n</dokument>"
        st = db.stationen()
        kurz = "\n".join(f"- {sid}: {(s.get('titel') or {}).get('de', sid)} ({s.get('start') or '?'}–{s.get('ende') or ''})"
                         for sid, s in st.items())
        fakten = db.fuer_prompt(st)
        prompt = prompts.dokument_analysieren(m["dateiname"], hinweis, kurz, fakten)
        r = llm.aufrufen(prompt, prompts.DOKUMENT_SCHEMA, prompts.SYSTEM, db.modell("dokumente"), lesen_in=lesen,
                         schritt="dokument", effort=db.effort("dokumente"))
    except Exception as e:  # noqa: BLE001
        m["status"] = "fehler"
        m["fehler"] = str(e)[:500]
        _meta_schreiben(o, m)
        raise
    (o / "inhalt.md").write_text(r.pop("markdown", "").strip() + "\n", encoding="utf-8")
    r["stationen"] = [s for s in r.get("stationen", []) if s in st]
    m.update(r)
    m["status"] = "analysiert"
    m["fuer_mappe"] = bool(r.get("anhaengen_empfohlen"))
    teile = sprachteile_erkennen(datei)
    if teile:
        m["sprachteile"] = teile
    else:
        m.pop("sprachteile", None)
    m.pop("fehler", None)
    _meta_schreiben(o, m)
    fp("Fertig.")
    return m


# Bezeichnung in der Anlagenzeile englischer Anschreiben (deutsche Titel wie „Notenspiegel …“ versteht dort niemand)
ART_EN = {"arbeitszeugnis": "Employer reference", "praktikumszeugnis": "Internship reference",
          "zwischenzeugnis": "Interim reference", "notenspiegel": "Transcript of Records",
          "hochschulzeugnis": "Degree certificate", "schulzeugnis": "School leaving certificate (Abitur)",
          "zertifikat": "Certificate", "sprachzertifikat": "Language certificate",
          "empfehlungsschreiben": "Letter of recommendation", "teilnahmebestaetigung": "Certificate of participation",
          "lebenslauf": "CV"}
MIT_AUSSTELLER = {"arbeitszeugnis", "praktikumszeugnis", "zwischenzeugnis", "empfehlungsschreiben", "zertifikat",
                  "teilnahmebestaetigung"}


def anlagen_name(m: Dict[str, Any], sprache: str) -> str:
    """Name eines Dokuments in der Anlagenzeile. Englisch: eigener englischer Titel, sonst aus der Art abgeleitet
    (bei Zeugnissen mit Aussteller, z. B. „Internship reference (Muster GmbH)“)."""
    if sprache != "en":
        return m.get("titel") or m.get("dateiname") or ""
    if str(m.get("titel_en") or "").strip():
        return m["titel_en"].strip()
    name = ART_EN.get(m.get("art") or "")
    if not name:
        return m.get("titel") or m.get("dateiname") or ""
    aussteller = str(m.get("aussteller") or "").split(",")[0].strip()
    return f"{name} ({aussteller})" if aussteller and m.get("art") in MIT_AUSSTELLER else name


FELDER_AENDERBAR = {"titel", "titel_en", "art", "datum", "aussteller", "tags", "beschreibung", "stationen", "fuer_mappe", "zuordnung_bestaetigt"}


def aktualisieren(did: str, werte: Dict[str, Any]) -> Dict[str, Any]:
    o = _ordner(did)
    m = meta(did)
    for k, v in werte.items():
        if k in FELDER_AENDERBAR:
            m[k] = v
    _meta_schreiben(o, m)
    return m


def fakt_erledigt(did: str, index: int) -> None:
    o = _ordner(did)
    m = meta(did)
    if 0 <= index < len(m.get("neue_fakten") or []):
        m["neue_fakten"][index]["uebernommen"] = True
    _meta_schreiben(o, m)


def loeschen(did: str) -> None:
    o = _ordner(did)
    papierkorb = ORDNER / "_papierkorb"
    papierkorb.mkdir(exist_ok=True)
    shutil.move(str(o), str(papierkorb / did))


def fuer_prompt(nur_ids: List[str] = None) -> str:
    """Kompakte Übersicht aller analysierten Dokumente (für Anschreiben etc.)."""
    teile = []
    for m in liste():
        if m.get("status") != "analysiert" or (nur_ids is not None and m["id"] not in nur_ids):
            continue
        teile.append(json.dumps({k: m.get(k) for k in ("id", "titel", "art", "datum", "aussteller", "stationen",
                                                        "beschreibung", "kernaussagen", "zeugnis_bewertung",
                                                        "fuer_mappe")}, ensure_ascii=False))
    return "\n".join(teile) or "(keine Dokumente)"
