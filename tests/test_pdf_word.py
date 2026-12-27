"""Word konvertiert immer im selben Ordner, damit eine einzige Freigabe reicht (Word wird hier nicht gestartet)."""
from __future__ import annotations

import subprocess

import pytest

from cvpipe import db, pdf


@pytest.fixture
def umgebung(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path / "bewerbungen")
    monkeypatch.setattr(pdf, "_VARIANTE_DATEI", tmp_path / ".pdf_variante")
    gesehen = []

    def lauf(docx, ziel, timeout=180):
        gesehen.append(docx)
        ziel.write_bytes(b"pdf")
        return subprocess.CompletedProcess([], 0, stdout="", stderr="")

    monkeypatch.setattr(pdf, "WORD_VARIANTEN", [("applescript", lauf)])
    return tmp_path, gesehen


def _docx(ordner, name="cv.docx"):
    ordner.mkdir(parents=True, exist_ok=True)
    (ordner / name).write_bytes(b"docx")
    return ordner / name


def test_alle_bewerbungen_nutzen_denselben_ordner(umgebung):
    tmp, gesehen = umgebung
    for bid in ("bewerbung-a", "bewerbung-b"):
        d = _docx(tmp / "bewerbungen" / bid)
        pdf._word(d, d.with_suffix(".pdf"))
        assert d.with_suffix(".pdf").read_bytes() == b"pdf"
    assert {g.parent for g in gesehen} == {tmp / "bewerbungen" / pdf.WORD_ORDNER_NAME}
    assert gesehen[0].name != gesehen[1].name  # gleichzeitige Läufe kommen sich nicht in die Quere


def test_arbeitsordner_bleibt_leer_und_stoert_die_liste_nicht(umgebung):
    tmp, _ = umgebung
    d = _docx(tmp / "bewerbungen" / "bewerbung-a")
    pdf._word(d, d.with_suffix(".pdf"))
    assert list((tmp / "bewerbungen" / pdf.WORD_ORDNER_NAME).iterdir()) == []
    assert pdf.WORD_ORDNER_NAME.startswith("_")  # pipeline.liste() überspringt Ordner mit Unterstrich


def test_alte_gemerkte_variante_stoert_nicht(umgebung):
    tmp, gesehen = umgebung
    pdf._VARIANTE_DATEI.write_text("projektordner:applescript")
    d = _docx(tmp / "bewerbungen" / "bewerbung-a")
    pdf._word(d, d.with_suffix(".pdf"))
    assert gesehen[0].parent.name == pdf.WORD_ORDNER_NAME


def test_zeitueberschreitung_erklaert_die_freigabe(umgebung, monkeypatch):
    tmp, _ = umgebung

    def haengt(docx, ziel, timeout=180):
        raise subprocess.TimeoutExpired("osascript", timeout)

    monkeypatch.setattr(pdf, "WORD_VARIANTEN", [("applescript", haengt)])
    d = _docx(tmp / "bewerbungen" / "bewerbung-a")
    with pytest.raises(RuntimeError):
        pdf._word(d, d.with_suffix(".pdf"))
    assert pdf.WORD_ORDNER_NAME in pdf.letzter_fehler() and "einmal" in pdf.letzter_fehler()
