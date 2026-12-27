"""Anschreiben kennt die Verfügbarkeit aus dem Suchprofil (Testprofil im isolierten suche/-Ordner)."""
from __future__ import annotations

import json

from cvpipe import anschreiben, db, prompts, suchprofil

PROFIL = {
    "zusammenfassung": "Max startet am 1. Oktober 2027 den neuen Job und sucht für Juni bis August 2027 ein Praktikum.",
    "hart": {"start_fruehestens": "2027-06", "start_spaetestens": "2027-07", "dauer_monate": 3, "umfang": "vollzeit",
             "arten": ["praktikum"]},
    "weich": [{"text": "Start ab Anfang Juni; Ende bis Ende August wegen des neuen Jobs", "gewicht": "hoch"},
              {"text": "Prestigefirmen wie NVIDIA auch ohne Startup-Status", "gewicht": "mittel"}],
}


def test_verfuegbarkeit_aus_suchprofil():
    suchprofil.profil_speichern(PROFIL)
    text = suchprofil.verfuegbarkeit_text()
    assert "2027-06" in text and "2027-07" in text and "3 Monate" in text and "vollzeit" in text
    assert "Ende August" in text and "1. Oktober 2027" in text
    assert "NVIDIA" not in text  # Suchwünsche ohne Zeitbezug gehören nicht ins Anschreiben


def test_ohne_suchprofil_leer():
    assert suchprofil.verfuegbarkeit_text() == ""


def test_kontext_des_anschreibens_enthaelt_verfuegbarkeit(tmp_path, monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b1"
    o.mkdir()
    (o / "stelle.json").write_text(json.dumps({"firma": "ACME", "unternehmenstyp": "startup"}), encoding="utf-8")
    k = anschreiben._kontext(o, {"sprache": "de"})
    assert "<verfuegbarkeit_des_bewerbers>" in k and "2027-06" in k


def test_prompt_ohne_verfuegbarkeit_ohne_block():
    k = prompts._anschreiben_kontext({}, {}, {}, "", "", "", {}, "", m={"sprache": "de"})
    assert "<verfuegbarkeit_des_bewerbers>" not in k


def test_verfuegbarkeit_der_bewerbung_ersetzt_suchprofil(tmp_path, monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b1"
    o.mkdir()
    (o / "stelle.json").write_text(json.dumps({"firma": "ACME", "unternehmenstyp": "startup"}), encoding="utf-8")
    k = anschreiben._kontext(o, {"sprache": "de", "verfuegbarkeit": "ab Februar 2027 für 6 Monate"})
    assert "ab Februar 2027 für 6 Monate" in k
    assert "1. Oktober 2027" not in k and "2027-06" not in k  # Suchprofil (mit Jobstart) bleibt draußen
