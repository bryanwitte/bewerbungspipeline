"""Gestaltung beim Erzeugen: Überschriftenfarbe und Fotoposition aus config.yaml, die Vorlage bleibt unverändert."""
from __future__ import annotations

import pytest
from docx import Document
from docx.oxml.ns import qn

from cvpipe import db, render


def _farben(el):
    return {c.get(qn("w:val")) for c in el.iter(qn("w:color"))}


def _foto_abstand(doc) -> int:
    for pr in doc.element.body.iter(qn("wp:docPr")):
        if render.ist_foto(pr):
            anker = pr.getparent()
            return int(anker.find(qn("wp:positionV")).find(qn("wp:posOffset")).text)
    raise AssertionError("kein Foto in der Vorlage")


def _muster(doc, key):
    return next(p._p for p in doc.paragraphs if "{{" + key + "}}" in p.text)


def test_ueberschrift_bekommt_neue_farbe():
    doc = Document(str(db.VORLAGE))
    el = _muster(doc, "SECTION")
    assert _farben(el) == {"00BC00"}
    render.farbe_setzen(el, "37ae2a")
    assert _farben(el) == {"37AE2A"}


def test_farbe_wird_geprueft():
    doc = Document(str(db.VORLAGE))
    with pytest.raises(ValueError, match="ueberschrift_farbe"):
        render.farbe_setzen(_muster(doc, "SECTION"), "grün")


def test_foto_wird_verschoben():
    doc = Document(str(db.VORLAGE))
    assert _foto_abstand(doc) == 306000
    render.foto_verschieben(doc, 11.1)
    assert _foto_abstand(doc) == 399600


def test_ohne_gestaltung_bleibt_vorlage(monkeypatch):
    monkeypatch.setattr(db, "config", lambda: {"foto": {"de": True}})
    doc = Document(str(db.VORLAGE))
    render.ats_aufbereiten(doc, "de")
    assert _foto_abstand(doc) == 306000


def test_gestaltung_aus_config(monkeypatch):
    monkeypatch.setattr(db, "config", lambda: {"foto": {"de": True}, "gestaltung": {"foto_abstand_oben_mm": 11.1}})
    doc = Document(str(db.VORLAGE))
    render.ats_aufbereiten(doc, "de")
    assert _foto_abstand(doc) == 399600
