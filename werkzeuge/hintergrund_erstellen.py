"""Erzeugt das Hintergrundbild im Kopf der Mustervorlagen (weicher grüner Verlauf) und setzt es in die Word-Dateien ein.

Aufruf: .venv/bin/python werkzeuge/hintergrund_erstellen.py muster/vorlage/vorlage.docx muster/vorlage/anschreiben.docx
Farben und Form stehen unten. Wer ein eigenes Bild will, tauscht es in Word aus.
"""
from __future__ import annotations

import io
import sys
import zipfile
from pathlib import Path

import numpy as np
from PIL import Image

BREITE, HOEHE = 1536, 1024
DUNKEL = np.array([3, 12, 10])
HELL = np.array([34, 102, 74])
BAENDER = ((0.78, 0.20, 1.0), (0.30, 0.10, 0.25))  # Lage auf der Diagonale, Breite, Stärke


def verlauf() -> Image.Image:
    y, x = np.mgrid[0:1:HOEHE * 1j, 0:1:BREITE * 1j]
    diagonale = 0.75 * x + 0.45 * y
    licht = sum(staerke * np.exp(-(((diagonale - lage) / breite) ** 2)) for lage, breite, staerke in BAENDER)
    rauschen = np.random.default_rng(7).normal(0, 0.008, licht.shape)  # verhindert sichtbare Farbstufen
    anteil = np.clip(licht + rauschen, 0, 1)[..., None]
    return Image.fromarray((DUNKEL + (HELL - DUNKEL) * anteil).round().astype("uint8"))


def einsetzen(vorlage: Path, bild: bytes) -> None:
    """Ersetzt das einzige PNG in word/media, alles andere bleibt Byte für Byte gleich."""
    with zipfile.ZipFile(vorlage) as z:
        teile = [(i, z.read(i.filename)) for i in z.infolist()]
    bilder = [i.filename for i, _ in teile if i.filename.startswith("word/media/") and i.filename.endswith(".png")]
    if len(bilder) != 1:
        sys.exit(f"{vorlage}: genau ein PNG erwartet, gefunden: {len(bilder)}")
    puffer = io.BytesIO()
    with zipfile.ZipFile(puffer, "w", zipfile.ZIP_DEFLATED) as z:
        for info, inhalt in teile:
            z.writestr(info, bild if info.filename == bilder[0] else inhalt, zipfile.ZIP_DEFLATED)
    vorlage.write_bytes(puffer.getvalue())


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    ausgabe = io.BytesIO()
    verlauf().save(ausgabe, "PNG", optimize=True)
    for pfad in sys.argv[1:]:
        einsetzen(Path(pfad), ausgabe.getvalue())
        print("Hintergrund ersetzt:", pfad)
