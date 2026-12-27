"""PDF → Seitenbilder + Textzeilen mit Position (für die anklickbare Vorschau mit Anmerkungen).

Bilder werden pro PDF-Stand zwischengespeichert (Ordner _vorschau in der Bewerbung).
"""
from __future__ import annotations

from importlib.util import find_spec
from pathlib import Path
from typing import Any, Dict

ZOOM = 2.0  # 144 dpi – scharf genug für Retina, klein genug für schnelles Laden


def verfuegbar() -> bool:
    return find_spec("pypdfium2") is not None


def seiten(pdf: Path) -> Dict[str, Any]:
    """Liefert {seiten: [{bild, breite, hoehe, zeilen: [{text, x0, y0, x1, y1}]}]} – Koordinaten relativ (0…1)."""
    from . import pdflesen
    cache = pdf.parent / "_vorschau"
    cache.mkdir(exist_ok=True)
    stand = int(pdf.stat().st_mtime)

    def name(nr: int) -> str:
        return f"{pdf.stem}_{stand}_s{nr}.png"

    def zeichnen(nr: int, seite: Any) -> None:
        if (cache / name(nr)).exists():
            return
        for alt in cache.glob(f"{pdf.stem}_*_s{nr}.png"):
            alt.unlink(missing_ok=True)
        pdflesen.bild_speichern(seite, cache / name(nr), ZOOM)

    return {"seiten": [{"bild": name(nr), **s} for nr, s in enumerate(pdflesen.seiten(pdf, zeichnen), 1)]}
