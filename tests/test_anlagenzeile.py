"""Zeile „Anlagen“ im Anschreiben lässt sich abschalten, per Anmerkung und im Mappen-Dialog."""
from __future__ import annotations

import json

from docx import Document
from pypdf import PdfWriter

from cvpipe import anschreiben, db, pdf

BRIEF = {"sprache": "en", "betreff": "B", "anrede": "Hi,", "absaetze": [{"text": "Text"}], "gruss": "Best", "anlagen": []}


def _text(pfad) -> str:
    return "\n".join(p.text for p in Document(str(pfad)).paragraphs)


def test_zeile_entfaellt_auf_wunsch(tmp_path):
    anschreiben.rendern(BRIEF, tmp_path / "mit.docx")
    anschreiben.rendern({**BRIEF, "anlagenzeile": False}, tmp_path / "ohne.docx")
    assert "Enclosures: CV" in _text(tmp_path / "mit.docx")
    assert "Enclosures" not in _text(tmp_path / "ohne.docx")


def test_wunsch_bleibt_bei_weiteren_runden():
    u = anschreiben._wuensche_uebernehmen
    assert u({"anlagenzeile": False}, {})["anlagenzeile"] is False
    assert u({}, {"anlagenzeile": False})["anlagenzeile"] is False  # Claude lässt das Feld weg: Wunsch bleibt
    assert "anlagenzeile" not in u({"anlagenzeile": True}, {"anlagenzeile": False})  # ausdrücklich wieder an
    assert u({}, {"datum": "2026-11-04"})["datum"] == "2026-11-04"


def test_kuerzen_behaelt_die_wuensche(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b1"
    o.mkdir()
    seiten = iter([2, 1])
    monkeypatch.setattr(anschreiben, "rendern", lambda a, ziel, foto=None, mit_lebenslauf=True: ziel.write_bytes(b"docx"))
    monkeypatch.setattr(pdf, "erzeugen", lambda docx, ziel: ziel.write_bytes(b"pdf") or True)
    monkeypatch.setattr(pdf, "seiten", lambda p: next(seiten))
    monkeypatch.setattr(anschreiben.pipeline, "_llm", lambda *a, **k: dict(BRIEF))  # Kürzung liefert die Felder nicht mit
    m = {"id": "b1", "firma": "ACME", "sprache": "en", "version": 0}
    a = anschreiben._speichern(o, m, {**BRIEF, "anlagenzeile": False, "datum": "2026-11-04"}, lambda s: None)
    assert a["anlagenzeile"] is False and a["datum"] == "2026-11-04"


def test_mappe_kann_die_zeile_abschalten(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b1"
    o.mkdir()
    (o / "anschreiben_v1.json").write_text(json.dumps(BRIEF), encoding="utf-8")
    (o / "meta.json").write_text(json.dumps({"id": "b1", "firma": "ACME", "sprache": "en", "anschreiben_version": 1}), encoding="utf-8")
    gerendert = []
    monkeypatch.setattr(anschreiben, "rendern", lambda a, ziel, foto=None, mit_lebenslauf=True: gerendert.append(a) or ziel.write_bytes(b"docx"))

    def erzeugen(docx, ziel):
        w = PdfWriter()
        w.add_blank_page(width=595, height=842)
        with ziel.open("wb") as f:
            w.write(f)
        return True

    monkeypatch.setattr(pdf, "erzeugen", erzeugen)
    anschreiben.mappe_erstellen("b1", [], anlagenzeile=False)
    assert gerendert[-1]["anlagenzeile"] is False
    anschreiben.mappe_erstellen("b1", [])
    assert gerendert[-1].get("anlagenzeile", True) is True  # ohne Wahl gilt, was im Anschreiben steht
