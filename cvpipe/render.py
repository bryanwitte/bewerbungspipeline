"""cv.json + Datenbank → Word-Datei auf Basis von vorlage/vorlage.docx.

Titel, Untertitel und Daten kommen deterministisch aus der Datenbank (nie vom LLM),
das LLM liefert nur Auswahl, Reihenfolge, Stichpunkte, Headline und Kenntnisse.
"""
from __future__ import annotations

import copy
import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from docx import Document
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph

from . import db

ABSCHNITTE = {
    "berufserfahrung": {"de": "Berufserfahrung", "en": "Work Experience"},
    "ausbildung": {"de": "Ausbildung", "en": "Education"},
    "projekte": {"de": "Projekte", "en": "Projects"},
    "kenntnisse": {"de": "Kenntnisse", "en": "Skills"},
    "engagement": {"de": "Engagement & Auszeichnungen", "en": "Engagement & Awards"},
}
HEUTE = {"de": "heute", "en": "today"}
STANDARD_ABSCHNITT = {
    "arbeit": "berufserfahrung",
    "ausbildung": "ausbildung",
    "projekt": "projekte",
    "engagement": "engagement",
    "auszeichnung": "engagement",
}


def _txt(v: Any, sprache: str) -> str:
    if isinstance(v, dict):
        return str(v.get(sprache) or v.get("de") or v.get("en") or "")
    return str(v or "")


def _monat(d: str, sprache: str) -> str:
    if not d:
        return ""
    if d == "heute":
        return HEUTE[sprache]
    j, _, m = d.partition("-")
    return f"{m}/{j}" if m else j


def datum(s: Dict[str, Any], sprache: str) -> str:
    if s.get("zeitraeume"):  # Gruppe mit getrennten Zeiträumen der Mitglieder
        return ", ".join(datum(z, sprache) for z in s["zeitraeume"])
    start, ende = s.get("start"), s.get("ende")
    if not start:
        return _monat(ende, sprache) if ende == "heute" else ""
    if not ende or ende == start:
        return _monat(start, sprache)
    return f"{_monat(start, sprache)} – {_monat(ende, sprache)}"


# Orte im englischen Lebenslauf in englischer Schreibweise (Rest bleibt wie in der Datenbank)
ORT_EN = {"München": "Munich", "Köln": "Cologne", "Nürnberg": "Nuremberg", "Tokio": "Tokyo", "Wien": "Vienna",
          "Zürich": "Zurich", "Genf": "Geneva", "Brüssel": "Brussels", "Mailand": "Milan", "Rom": "Rome",
          "Kopenhagen": "Copenhagen", "Prag": "Prague", "Warschau": "Warsaw", "Peking": "Beijing",
          "Deutschland": "Germany", "Österreich": "Austria", "Schweiz": "Switzerland", "Frankreich": "France",
          "Italien": "Italy", "Spanien": "Spain", "Niederlande": "Netherlands", "Belgien": "Belgium",
          "Dänemark": "Denmark", "Schweden": "Sweden", "Polen": "Poland", "Tschechien": "Czech Republic",
          "China": "China", "Südkorea": "South Korea", "Vereinigte Staaten": "United States", "USA": "USA"}


def _ort(s: Dict[str, Any], sprache: str) -> str:
    ort = _txt(s.get("ort"), sprache).strip()
    if sprache == "en" and ort:
        ort = ", ".join(ORT_EN.get(t.strip(), t.strip()) for t in ort.split(","))
    return ort


def _ort_schon_drin(ort: str, unter: str) -> bool:
    """True, wenn der Ort (oder ein Teil davon, z. B. das Land) schon im Untertitel steht – auch in anderer Schreibweise."""
    u = unter.lower()
    teile = [t.strip() for t in ort.split(",") if len(t.strip()) >= 3]
    varianten = set()
    for t in teile:
        varianten.add(t.lower())
        varianten.add(ORT_EN.get(t, t).lower())
        varianten.update(de.lower() for de, en in ORT_EN.items() if en == t)
    return any(v in u for v in varianten)


def untertitel(s: Dict[str, Any], sprache: str) -> str:
    """Zeile unter dem Titel: Organisation, Ort und Note (Harvard). Ohne eigene Zeile gilt die Organisation."""
    unter = _txt(s.get("untertitel"), sprache) or str(s.get("organisation") or "")
    note = str(s.get("note") or "").strip()
    kopf, trenner, rest = unter.partition("  |  ")
    ort = _ort(s, sprache)
    if ort and not _ort_schon_drin(ort, unter):
        kopf = f"{kopf}, {ort}" if kopf else ort
    unter = kopf + trenner + rest
    if note and not re.search(r"\b(note|grade|gpa)\b", unter, re.IGNORECASE):
        wert = f"Grade: {note.replace(',', '.')}" if sprache == "en" else f"Note: {note}"
        unter = f"{unter}  |  {wert}" if unter else wert
    return unter


def _sortschluessel(s: Dict[str, Any]) -> str:
    ende = s.get("ende") or s.get("start") or ""
    return "9999-99" if ende == "heute" else ende


def gruppen_station(ref: str, st: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """„gruppe:<id>“ → Pseudo-Station mit Gruppentitel, Organisationen der Mitglieder und Gesamtzeitraum."""
    g = db.gruppen().get(ref.split(":", 1)[1])
    if not g:
        return None
    mitglieder = [st[m] for m in g.get("stationen", []) if m in st]
    if not mitglieder:
        return None
    starts = [m["start"] for m in mitglieder if m.get("start")]
    enden = [m.get("ende") or m.get("start") for m in mitglieder if m.get("ende") or m.get("start")]
    ende = "heute" if "heute" in enden else (max(enden) if enden else None)
    unter = g.get("untertitel") or {
        sp: " · ".join(f"{m.get('organisation') or _txt(m.get('untertitel'), sp)}{', ' + m['ort'] if m.get('ort') else ''}"
                       for m in mitglieder) for sp in ("de", "en")}
    gruppe = {"id": ref, "titel": g.get("titel"), "untertitel": unter, "start": min(starts) if starts else None,
              "ende": ende, "kategorie": mitglieder[0].get("kategorie")}
    if not g.get("zeitraeume_einzeln"):
        return gruppe
    zeitraeume = sorted(({"start": m.get("start"), "ende": m.get("ende")} for m in mitglieder if m.get("start")),
                        key=lambda z: z["start"], reverse=True)
    return {**gruppe, "zeitraeume": zeitraeume}


def aufloesen(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Baut die Anzeigestruktur: Abschnitte mit Überschrift und Einträgen inkl. Titel/Datum."""
    sprache = cv.get("sprache", "de")
    sortieren = db.config().get("chronologisch_sortieren", True)
    out = []
    typen = [a.get("typ") for a in cv.get("abschnitte", [])]
    abschnitte = list(cv.get("abschnitte", []))
    if "kenntnisse" not in typen and cv.get("kenntnisse"):
        pos = typen.index("engagement") if "engagement" in typen else len(abschnitte)
        abschnitte.insert(pos, {"typ": "kenntnisse", "eintraege": []})
    for a in abschnitte:
        typ = a.get("typ")
        if typ not in ABSCHNITTE:
            continue
        block = {"typ": typ, "ueberschrift": ABSCHNITTE[typ][sprache], "eintraege": [], "kenntnisse": []}
        if typ == "kenntnisse":
            block["kenntnisse"] = [k for k in cv.get("kenntnisse", []) if k.get("wert")]
            if block["kenntnisse"]:
                out.append(block)
            continue
        eintraege = []
        for e in a.get("eintraege", []):
            s = gruppen_station(e.get("station"), st) if str(e.get("station", "")).startswith("gruppe:") else st.get(e.get("station"))
            if not s:
                continue
            unter = untertitel(s, sprache)
            if str(e.get("untertitel_ersetzen") or "").strip():  # per Kommentar nur für diese Bewerbung geändert
                unter = e["untertitel_ersetzen"].strip()
            eintraege.append({
                "station": e.get("station"),
                "titel": str(e.get("titel_ersetzen") or "").strip() or _txt(s.get("titel"), sprache),
                "untertitel": unter,
                "datum": datum(s, sprache),
                "punkte": [p for p in e.get("punkte", []) if p.get("text", "").strip()],
                "_sort": _sortschluessel(s),
            })
        if sortieren:
            eintraege.sort(key=lambda x: x["_sort"], reverse=True)
        for x in eintraege:
            x.pop("_sort", None)
        block["eintraege"] = eintraege
        if eintraege:
            out.append(block)
    return out


# ---------------------------------------------------------------- ATS / Bewerbungsportale

def foto_zeigen(sprache: str) -> bool:
    """config.yaml → foto: {de: true, en: false}. International (englisch) ohne Foto ist der übliche Standard."""
    f = db.config().get("foto", {"de": True, "en": False})
    if isinstance(f, bool):
        return f
    return bool((f or {}).get(sprache, sprache == "de"))


def ist_foto(pr) -> bool:
    """wp:docPr des Porträtfotos (Name/Beschreibung „Photo“/„Foto“/„Portrait“)."""
    kennung = f"{pr.get('name', '')} {pr.get('descr', '')} {pr.get('title', '')}".lower()
    return "photo" in kennung or "foto" in kennung or "portrait" in kennung


def _bildteile(doc) -> List[Any]:
    """(Wurzelelement, Part) für Text und eigene Kopfzeilen."""
    return [(doc.element.body, doc.part)] + [(h._element, h.part) for s in doc.sections
                                              for h in (s.header, s.first_page_header)
                                              if h is not None and not h.is_linked_to_previous]


def kopf_ersetzungen(person: Dict[str, Any], sprache: str) -> Dict[str, str]:
    """Platzhalter im Kopf der Vorlagen. Die eigene Vorlage kann Name und Kontakt auch fest enthalten,
    dann greifen nur {{HEADLINE}} und {{LOCATION}}."""
    name = str(person.get("name") or "").split()
    kontakt = "  |  ".join(str(person[k]).strip() for k in ("email", "telefon") if str(person.get(k) or "").strip())
    linkedin = str(person.get("linkedin") or "").strip()
    return {
        "{{VORNAME}}": (name[0] + " ") if name else "",
        "{{NACHNAME}}": " ".join(name[1:]),
        "{{KONTAKT}}": kontakt,
        "{{LINKEDIN}}": ("  |  " + linkedin) if linkedin else "",
        "{{LOCATION}}": _txt(person.get("ort"), sprache),
    }


def foto_einsetzen(doc, pfad: Path) -> bool:
    """Ersetzt das Bild des Porträtfotos (Platzhalter in der Vorlage) durch die eigene Datei. Seitenverhältnis 3:4."""
    try:
        from PIL import Image
        bild = Image.open(pfad).convert("RGB")
    except Exception:
        return False
    w, h = bild.size
    if w / h > 0.75:  # zu breit: mittig zuschneiden
        neu_w = int(h * 0.75)
        bild = bild.crop(((w - neu_w) // 2, 0, (w - neu_w) // 2 + neu_w, h))
    elif w / h < 0.75:
        neu_h = int(w / 0.75)
        bild = bild.crop((0, (h - neu_h) // 2, w, (h - neu_h) // 2 + neu_h))
    buf = io.BytesIO()
    bild.save(buf, "JPEG", quality=88)
    getauscht = False
    for wurzel, part in _bildteile(doc):
        for pr in wurzel.iter(qn("wp:docPr")):
            if not ist_foto(pr):
                continue
            el = pr.getparent()
            for blip in el.iter(qn("a:blip")):
                rid = blip.get(qn("r:embed"))
                bildpart = part.related_parts.get(rid) if rid else None
                if bildpart is not None:
                    bildpart._blob = buf.getvalue()
                    if not str(bildpart.partname).lower().endswith((".jpg", ".jpeg")):
                        bildpart.partname = type(bildpart.partname)(str(bildpart.partname).rsplit(".", 1)[0] + ".jpeg")
                        bildpart._content_type = "image/jpeg"
                    getauscht = True
    return getauscht


def eigenes_foto() -> Optional[Path]:
    """person.yaml → foto: Dateiname in daten/ (z. B. foto.jpg). None, wenn nicht gesetzt oder nicht vorhanden."""
    name = str(db.person().get("foto") or "").strip()
    p = (db.DATEN / name) if name else None
    return p if p is not None and p.is_file() else None


def foto_entfernen(doc) -> None:
    """Entfernt das Porträtfoto aus Text und Kopfzeilen."""
    for wurzel, part in _bildteile(doc):
        for pr in list(wurzel.iter(qn("wp:docPr"))):
            if not ist_foto(pr):
                continue
            el = pr
            while el is not None and el.tag != qn("w:r"):
                el = el.getparent()
            if el is None or el.getparent() is None:
                continue
            ids = [b.get(qn("r:embed")) for b in el.iter(qn("a:blip")) if b.get(qn("r:embed"))]
            el.getparent().remove(el)
            for rid in ids:  # Bilddatei mit entfernen, sonst bleibt sie unsichtbar in der .docx
                part.drop_rel(rid)


EMU_PRO_MM = 36000


def gestaltung() -> Dict[str, Any]:
    """config.yaml → gestaltung. Fehlt ein Wert, bleibt die Vorlage an der Stelle, wie sie ist."""
    return db.config().get("gestaltung") or {}


def farbe_setzen(el, farbe: str) -> None:
    """Schriftfarbe aller Textläufe in el (z. B. Musterabsatz einer Überschrift), Hex wie „37AE2A“."""
    farbe = str(farbe).strip().lstrip("#").upper()
    if not re.fullmatch(r"[0-9A-F]{6}", farbe):
        raise ValueError(f"config.yaml: gestaltung.ueberschrift_farbe „{farbe}“ ist keine Hex-Farbe wie 37AE2A.")
    for r in el.iter(qn("w:r")):
        c = r.get_or_add_rPr().get_or_add_color()
        for attr in ("w:themeColor", "w:themeShade", "w:themeTint"):
            c.attrib.pop(qn(attr), None)
        c.set(qn("w:val"), farbe)


def foto_verschieben(doc, abstand_oben_mm: float) -> None:
    """Abstand des Porträtfotos zur Blattoberkante (nur bei frei positioniertem Bild relativ zur Seite)."""
    try:
        emu = round(float(abstand_oben_mm) * EMU_PRO_MM)
    except (TypeError, ValueError):
        raise ValueError(f"config.yaml: gestaltung.foto_abstand_oben_mm „{abstand_oben_mm}“ ist keine Zahl.")
    for wurzel, _ in _bildteile(doc):
        for pr in wurzel.iter(qn("wp:docPr")):
            anker = pr.getparent()
            if not ist_foto(pr) or anker.tag != qn("wp:anchor"):
                continue
            pos = anker.find(qn("wp:positionV"))
            versatz = pos.find(qn("wp:posOffset")) if pos is not None else None
            if versatz is not None and pos.get("relativeFrom") == "page":
                versatz.text = str(emu)


def bilder_verkleinern(doc, ab_bytes: int = 300_000, qualitaet: int = 85) -> None:
    """Große PNGs ohne Transparenz (z. B. Kopf-Hintergrund) als JPEG speichern: gleiche Optik, Datei statt ~4 MB < 1 MB.
    Manche Bewerbungsportale haben Upload-Grenzen von 1–2 MB."""
    try:
        from PIL import Image
        from docx.opc.packuri import PackURI
    except ImportError:
        return
    for part in doc.part.package.iter_parts():
        if not str(part.content_type).startswith("image/png"):
            continue
        blob = part.blob
        if len(blob) < ab_bytes:
            continue
        try:
            bild = Image.open(io.BytesIO(blob))
            if bild.mode in ("RGBA", "LA") or "transparency" in bild.info:
                alpha = bild.convert("RGBA").getchannel("A")
                if alpha.getextrema()[0] < 255:
                    continue  # echte Transparenz – PNG behalten
            puffer = io.BytesIO()
            bild.convert("RGB").save(puffer, "JPEG", quality=qualitaet, optimize=True, progressive=True)
        except Exception:  # noqa: BLE001 – im Zweifel Originalbild behalten
            continue
        if puffer.tell() > len(blob) * 0.7:
            continue
        part._blob = puffer.getvalue()
        part.partname = PackURI(str(part.partname).rsplit(".", 1)[0] + ".jpg")
        part._content_type = "image/jpeg"


def ats_aufbereiten(doc, sprache: str, foto: Optional[bool] = None) -> None:
    """foto: Wahl für diese Bewerbung (None = Standard aus config.yaml je Sprache)."""
    if not (foto_zeigen(sprache) if foto is None else foto):
        foto_entfernen(doc)
    else:
        eigen = eigenes_foto()
        if eigen is not None:
            foto_einsetzen(doc, eigen)
        if gestaltung().get("foto_abstand_oben_mm") is not None:
            foto_verschieben(doc, gestaltung()["foto_abstand_oben_mm"])
    bilder_verkleinern(doc)


def _kenntnis_zeile(par: Paragraph, label: str, wert: str) -> None:
    """„Label: Werte“ in einer Zeile. Mit Tabulator und hängendem Einzug trennen ATS-Parser Label und Werte
    (erst alle Labels, dann alle Werte) – so bleibt die Zuordnung erhalten. Optik: Label weiter halbfett."""
    if db.config().get("kenntnisse_tabulator", False):
        runs = par.runs
        if runs:
            runs[0].text = label
        if len(runs) > 1:
            runs[1].text = "\t" + wert
        return
    ppr = par._p.pPr
    if ppr is not None:
        for tag in ("w:tabs", "w:ind"):
            el = ppr.find(qn(tag))
            if el is not None:
                ppr.remove(el)
    runs = par.runs
    if runs:
        runs[0].text = f"{label}:" if label and not label.rstrip().endswith(":") else label
    if len(runs) > 1:
        runs[1].text = " " + wert


def rendern(cv: Dict[str, Any], st: Dict[str, Dict[str, Any]], ziel: Path, vorlage: Path = db.VORLAGE,
            foto: Optional[bool] = None) -> None:
    sprache = cv.get("sprache", "de")
    person = db.person()
    doc = Document(str(vorlage))
    body = doc.element.body

    muster: Dict[str, Any] = {}
    for p in list(doc.paragraphs):
        t = p.text
        for key in ("SECTION_1", "SECTION", "TITLE", "SUBTITLE", "BULLET", "LABEL"):
            if "{{" + key + "}}" in t and key not in muster:
                muster[key] = p._p
                break
    fehlend = {"SECTION_1", "SECTION", "TITLE", "BULLET", "LABEL"} - set(muster)
    if fehlend:
        raise RuntimeError(f"Vorlage unvollständig, Musterabsätze fehlen: {fehlend}")
    for el in muster.values():
        body.remove(el)
    farbe = gestaltung().get("ueberschrift_farbe")
    if farbe:
        for key in ("SECTION_1", "SECTION"):
            farbe_setzen(muster[key], farbe)

    # Kopf-Platzhalter
    ersetzungen = {**kopf_ersetzungen(person, sprache), "{{HEADLINE}}": (cv.get("headline") or "").upper()}
    for p in doc.paragraphs:
        for r in p.runs:
            for alt, neu in ersetzungen.items():
                if alt in r.text:
                    r.text = r.text.replace(alt, neu)

    sectPr = body.sectPr

    def neu(key: str) -> Paragraph:
        el = copy.deepcopy(muster[key])
        sectPr.addprevious(el)
        return Paragraph(el, doc._body)

    def setze(par: Paragraph, *texte: str) -> None:
        runs = par.runs
        for i, t in enumerate(texte):
            if i < len(runs):
                runs[i].text = t

    for i, block in enumerate(aufloesen(cv, st)):
        setze(neu("SECTION_1" if i == 0 else "SECTION"), block["ueberschrift"])
        if block["typ"] == "kenntnisse":
            for k in block["kenntnisse"]:
                _kenntnis_zeile(neu("LABEL"), k.get("label", "").strip(), k.get("wert", "").strip())
            continue
        for e in block["eintraege"]:
            setze(neu("TITLE"), e["titel"], ("\t" + e["datum"]) if e["datum"] else "")
            if e["untertitel"] and "SUBTITLE" in muster:
                setze(neu("SUBTITLE"), e["untertitel"])
            for pkt in e["punkte"]:
                setze(neu("BULLET"), pkt["text"].strip())

    doc.core_properties.title = ("Lebenslauf " if sprache == "de" else "CV ") + person.get("name", "")
    doc.core_properties.author = person.get("name", "")
    ats_aufbereiten(doc, sprache, foto)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(ziel))
