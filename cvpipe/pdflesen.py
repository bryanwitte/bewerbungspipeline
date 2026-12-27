"""PDFs lesen: Text, Seitenbilder und Textzeilen mit Position (pypdfium2, frei nutzbar unter BSD/Apache).

PDFium ist nicht threadsicher, der Server arbeitet aber mit mehreren Threads. Deshalb läuft hier alles hinter einer Sperre.
"""
from __future__ import annotations

import ctypes
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from typing import Any, Dict, Iterator, List, Optional

import pypdfium2 as pdfium
import pypdfium2.raw as roh

_SPERRE = RLock()
LUECKE = 1.5  # Abstand zwischen zwei Zeichen, ab dem eine neue Zeile beginnt (Vielfaches der Zeilenhöhe, z. B. Tabulator)
ZEILENUMBRUCH = "\r\n"
TRENNSTRICHE = ("\x02", "\ufffe")  # so meldet PDFium einen Trennstrich am Zeilenende (je nach Funktion)


@contextmanager
def _offen(pfad: Path) -> Iterator[pdfium.PdfDocument]:
    with _SPERRE:
        doc = pdfium.PdfDocument(str(pfad))
        try:
            yield doc
        finally:
            doc.close()


def text(pfad: Path) -> str:
    with _offen(pfad) as doc:
        inhalt = "\n".join(seite.get_textpage().get_text_range().replace("\r\n", "\n") for seite in doc)
    for strich in TRENNSTRICHE:
        inhalt = inhalt.replace(strich, "-\n")
    return inhalt


def bild_speichern(seite: pdfium.PdfPage, ziel: Path, zoom: float) -> None:
    seite.render(scale=zoom).to_pil().convert("RGB").save(ziel)


def seitenbilder(pfad: Path, ordner: Path, max_zoom: float, max_pixel: int) -> List[Path]:
    """Jede Seite als PNG in ordner (seite-1.png …), die lange Kante höchstens max_pixel."""
    ziele: List[Path] = []
    with _offen(pfad) as doc:
        for nr, seite in enumerate(doc, 1):
            ziel = ordner / f"seite-{nr}.png"
            bild_speichern(seite, ziel, min(max_zoom, max_pixel / max(seite.get_size())))
            ziele.append(ziel)
    return ziele


def _zeichenrahmen(tp: pdfium.PdfTextPage, i: int) -> Optional[Dict[str, float]]:
    r = roh.FS_RECTF()
    if not roh.FPDFText_GetLooseCharBox(tp, i, ctypes.byref(r)) or r.right <= r.left:
        return None
    return {"x0": r.left, "x1": r.right, "unten": r.bottom, "oben": r.top}


def _neue_zeile(vorher: Dict[str, float], jetzt: Dict[str, float]) -> bool:
    """Große Lücke in derselben Zeile oder Sprung nach unten. Nach einem Trennstrich meldet PDFium keinen Umbruch."""
    if jetzt["x0"] - vorher["x1"] > LUECKE * (jetzt["oben"] - jetzt["unten"]):
        return True
    return jetzt["x0"] < vorher["x0"] and (jetzt["oben"] + jetzt["unten"]) / 2 < vorher["unten"]


def zeilen(seite: pdfium.PdfPage) -> List[Dict[str, Any]]:
    """Textzeilen als {text, x0, y0, x1, y1}, relativ zur Seite (0…1, Ursprung oben links). Eine große Lücke trennt:
    Titel links und Datum rechts sind zwei Zeilen, damit man sie einzeln anklicken kann."""
    breite, hoehe = seite.get_size()
    tp = seite.get_textpage()
    fertig: List[Dict[str, Any]] = []
    zeichen: List[str] = []
    rahmen: List[Dict[str, float]] = []

    def abschliessen() -> None:
        inhalt = "".join(zeichen).strip()
        if inhalt and rahmen:
            fertig.append({"text": inhalt,
                           "x0": round(min(r["x0"] for r in rahmen) / breite, 4),
                           "y0": round(1 - max(r["oben"] for r in rahmen) / hoehe, 4),
                           "x1": round(max(r["x1"] for r in rahmen) / breite, 4),
                           "y1": round(1 - min(r["unten"] for r in rahmen) / hoehe, 4)})
        zeichen.clear()
        rahmen.clear()

    for i in range(tp.count_chars()):
        z = chr(roh.FPDFText_GetUnicode(tp, i))
        if z in ZEILENUMBRUCH:
            abschliessen()
            continue
        r = None if z.isspace() else _zeichenrahmen(tp, i)
        if r and rahmen and _neue_zeile(rahmen[-1], r):
            abschliessen()
        zeichen.append("-" if z in TRENNSTRICHE else z)
        if r:
            rahmen.append(r)
    abschliessen()
    return fertig


def seiten(pfad: Path, bild: Any) -> List[Dict[str, Any]]:
    """Je Seite {breite, hoehe, zeilen}. bild(nr, seite) wird für jede Seite aufgerufen, um sie bei Bedarf zu zeichnen."""
    ergebnis: List[Dict[str, Any]] = []
    with _offen(pfad) as doc:
        for nr, seite in enumerate(doc, 1):
            bild(nr, seite)
            b, h = seite.get_size()
            ergebnis.append({"breite": b, "hoehe": h, "zeilen": zeilen(seite)})
    return ergebnis
