"""Frischer Klon: persönliche Dateien kommen aus muster/, der Kopf der Vorlagen wird aus person.yaml gefüllt."""
from __future__ import annotations

import io

from docx import Document
from docx.oxml.ns import qn
from PIL import Image

from cvpipe import db, render


def test_einrichten_legt_fehlendes_an_und_ueberschreibt_nichts(tmp_path, monkeypatch):
    muster = tmp_path / "muster"
    (muster / "daten" / "stationen").mkdir(parents=True)
    (muster / "daten" / "person.yaml").write_text("name: Muster\n", encoding="utf-8")
    (muster / "daten" / "stationen" / ".gitkeep").write_text("", encoding="utf-8")
    (muster / "config.yaml").write_text("port: 1\n", encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(db, "MUSTER", muster)
    (tmp_path / "config.yaml").write_text("port: 2\n", encoding="utf-8")
    neu = db.einrichten()
    assert sorted(neu) == ["daten/person.yaml", "daten/stationen/.gitkeep"]
    assert (tmp_path / "config.yaml").read_text(encoding="utf-8") == "port: 2\n"
    assert db.einrichten() == []


def test_kopf_ersetzungen():
    k = render.kopf_ersetzungen({"name": "Max Erik Mustermann", "email": "m@x.de", "telefon": "", "linkedin": "linkedin.com/in/max",
                                 "ort": {"de": "Berlin", "en": "Berlin, Germany"}}, "en")
    assert k["{{VORNAME}}"] == "Max " and k["{{NACHNAME}}"] == "Erik Mustermann"
    assert k["{{KONTAKT}}"] == "m@x.de" and k["{{LINKEDIN}}"] == "  |  linkedin.com/in/max"
    assert k["{{LOCATION}}"] == "Berlin, Germany"
    assert render.kopf_ersetzungen({}, "de")["{{LINKEDIN}}"] == ""


def test_foto_einsetzen_tauscht_platzhalter(tmp_path):
    doc = Document(str(db.MUSTER / "vorlage" / "vorlage.docx"))
    eigen = tmp_path / "foto.png"
    Image.new("RGB", (800, 800), (200, 0, 0)).save(eigen)
    assert render.foto_einsetzen(doc, eigen)
    for pr in doc.element.body.iter(qn("wp:docPr")):
        if render.ist_foto(pr):
            rid = next(pr.getparent().iter(qn("a:blip"))).get(qn("r:embed"))
            bild = Image.open(io.BytesIO(doc.part.related_parts[rid].blob))
            assert bild.size == (600, 800) and bild.getpixel((300, 400))[0] > 150
