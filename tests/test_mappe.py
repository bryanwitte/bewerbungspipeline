"""Bewerbungsmappe: Versionen wählbar, Anlagenzeile folgt der Auswahl (Testordner, echte Bewerbungen bleiben unberührt)."""
from __future__ import annotations

import json

import pytest
from docx import Document
from pypdf import PdfReader, PdfWriter

from cvpipe import anschreiben, db, pdf, pipeline

BID = "2026-11-05_1300_ACME_Praktikum"


def _pdf(pfad, seiten: int) -> None:
    w = PdfWriter()
    for _ in range(seiten):
        w.add_blank_page(width=595, height=842)
    with pfad.open("wb") as f:
        w.write(f)


@pytest.fixture
def bewerbung(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / BID
    o.mkdir()
    for v, seiten in ((1, 1), (2, 2)):  # Seitenzahl verrät, welche Version in der Mappe landet
        (o / f"v{v}.json").write_text(json.dumps({"headline": f"Headline {v}"}), encoding="utf-8")
        _pdf(o / f"v{v}.pdf", seiten)
        (o / f"anschreiben_v{v}.json").write_text(json.dumps({"sprache": "de", "betreff": f"Betreff {v}",
                                                             "anlagen": ["vorschlag"]}), encoding="utf-8")
        _pdf(o / f"anschreiben_v{v}.pdf", 1)
    (o / "meta.json").write_text(json.dumps({"id": BID, "firma": "ACME", "sprache": "de", "version": 2,
                                             "anschreiben_version": 2}), encoding="utf-8")
    gerendert = []

    def rendern(a, ziel, foto=None, mit_lebenslauf=True):
        gerendert.append({"a": dict(a), "mit_lebenslauf": mit_lebenslauf})
        ziel.write_bytes(b"docx")

    def erzeugen(docx, ziel):
        _pdf(ziel, 3)  # Anschreiben der Mappe: 3 Seiten, damit es sich von den Dateien oben unterscheidet
        return True

    monkeypatch.setattr(anschreiben, "rendern", rendern)
    monkeypatch.setattr(pdf, "erzeugen", erzeugen)
    return o, gerendert


def test_aeltere_versionen_in_der_mappe(bewerbung):
    o, gerendert = bewerbung
    r = anschreiben.mappe_erstellen(BID, [], cv_version=1, anschreiben_version=1)
    assert len(PdfReader(str(o / r["datei"])).pages) == 3 + 1
    assert gerendert[-1]["a"]["betreff"] == "Betreff 1" and gerendert[-1]["a"]["_headline"] == "Headline 1"
    m = pipeline.meta(BID)
    assert m["mappe"]["lebenslauf_version"] == 1 and m["mappe"]["anschreiben_version"] == 1
    assert m["version"] == 2 and m["anschreiben_version"] == 2  # die Mappe ändert die aktuellen Versionen nicht


def test_standard_sind_die_aktuellen_versionen(bewerbung):
    o, gerendert = bewerbung
    r = anschreiben.mappe_erstellen(BID, [])
    assert len(PdfReader(str(o / r["datei"])).pages) == 3 + 2
    assert gerendert[-1]["a"]["betreff"] == "Betreff 2"


def test_anlagenzeile_folgt_der_auswahl(bewerbung, monkeypatch):
    o, gerendert = bewerbung
    _pdf(o / "zeugnis.pdf", 1)
    monkeypatch.setattr(anschreiben.dokumente, "original",
                        lambda did: o / "zeugnis.pdf" if did == "zeugnis" else (_ for _ in ()).throw(FileNotFoundError(did)))
    monkeypatch.setattr(anschreiben.dokumente, "meta",
                        lambda did: {} if did == "zeugnis" else (_ for _ in ()).throw(FileNotFoundError(did)))
    r = anschreiben.mappe_erstellen(BID, ["zeugnis", "fehlt"], mit_lebenslauf=False)
    assert gerendert[-1]["a"]["anlagen"] == ["zeugnis"] and gerendert[-1]["mit_lebenslauf"] is False
    assert r["fehlend"] == ["fehlt"]  # was nicht in die Mappe kommt, steht auch nicht in der Anlagenzeile
    gespeichert = json.loads((bewerbung[0] / "anschreiben_v2.json").read_text(encoding="utf-8"))
    assert gespeichert["anlagen"] == ["vorschlag"]  # gespeicherte Version bleibt unverändert


def test_unbekannte_version(bewerbung):
    with pytest.raises(ValueError, match="Lebenslauf-Version 7"):
        anschreiben.mappe_erstellen(BID, [], cv_version=7)
    with pytest.raises(ValueError, match="Anschreiben-Version 7"):
        anschreiben.mappe_erstellen(BID, [], anschreiben_version=7)


def _text(docx) -> str:
    return "\n".join(p.text for p in Document(str(docx)).paragraphs)


def test_anlagenzeile_im_echten_anschreiben(tmp_path):
    a = {"sprache": "de", "betreff": "B", "anrede": "Hallo,", "absaetze": [{"text": "Text"}], "gruss": "Viele Grüße",
         "anlagen": []}
    anschreiben.rendern(a, tmp_path / "mit.docx")
    anschreiben.rendern(a, tmp_path / "ohne.docx", mit_lebenslauf=False)
    assert "Anlagen: Lebenslauf" in _text(tmp_path / "mit.docx")
    assert "Anlagen" not in _text(tmp_path / "ohne.docx")
