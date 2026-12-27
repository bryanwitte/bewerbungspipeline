"""PDF-Zeilen für die anklickbare Vorschau: Lage, Trennung bei großen Lücken und Umbruch nach Trennstrich."""
from __future__ import annotations

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from cvpipe import pdflesen, vorschau


def _pdf(pfad, texte):
    """texte: [(x, y, text)] in Punkt, Ursprung unten links, Helvetica 10."""
    w = PdfWriter()
    seite = w.add_blank_page(width=600, height=800)
    schrift = DictionaryObject({NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
                                NameObject("/BaseFont"): NameObject("/Helvetica")})
    seite[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): schrift})})
    strom = DecodedStreamObject()
    strom.set_data("".join(f"BT /F1 10 Tf {x} {y} Td ({t}) Tj ET\n" for x, y, t in texte).encode("latin-1"))
    seite[NameObject("/Contents")] = w._add_object(strom)
    w.write(pfad)
    return pfad


def _zeilen(pfad):
    return pdflesen.seiten(pfad, lambda nr, seite: None)[0]["zeilen"]


def test_titel_und_datum_sind_zwei_zeilen(tmp_path):
    z = _zeilen(_pdf(tmp_path / "a.pdf", [(60, 700, "Werkstudent bei Acme"), (480, 700, "01/2026")]))
    assert [x["text"] for x in z] == ["Werkstudent bei Acme", "01/2026"]
    assert abs(z[0]["x0"] - 0.1) < 0.01 and abs(z[1]["x0"] - 0.8) < 0.01
    assert z[0]["y0"] < 1 - 700 / 800 < z[0]["y1"]


def test_trennstrich_am_zeilenende_beginnt_eine_neue_zeile(tmp_path):
    z = _zeilen(_pdf(tmp_path / "a.pdf", [(60, 700, "Tool mit 3D-CAD-"), (60, 686, "Modellen gebaut")]))
    assert [x["text"] for x in z] == ["Tool mit 3D-CAD-", "Modellen gebaut"]
    assert pdflesen.text(tmp_path / "a.pdf") == "Tool mit 3D-CAD-\nModellen gebaut"


def test_text_und_bilder(tmp_path):
    p = _pdf(tmp_path / "a.pdf", [(60, 700, "Hallo Welt")])
    assert "Hallo Welt" in pdflesen.text(p)
    bilder = pdflesen.seitenbilder(p, tmp_path, max_zoom=2.5, max_pixel=400)
    from PIL import Image
    assert [b.name for b in bilder] == ["seite-1.png"] and max(Image.open(bilder[0]).size) == 400


def test_vorschau_zeichnet_nur_einmal(tmp_path):
    p = _pdf(tmp_path / "a.pdf", [(60, 700, "Hallo")])
    s = vorschau.seiten(p)["seiten"][0]
    bild = tmp_path / "_vorschau" / s["bild"]
    stand = bild.stat().st_mtime_ns
    assert s["breite"] == 600 and s["zeilen"][0]["text"] == "Hallo"
    vorschau.seiten(p)
    assert bild.stat().st_mtime_ns == stand
