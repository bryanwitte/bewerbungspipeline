"""Lernen über Bewerbungen hinweg und Anlagenzeile nach Einstellung."""
from __future__ import annotations

import json

from cvpipe import anschreiben, db, pipeline, prompts

STANDARD_ECHT = anschreiben.anlagenzeile_standard  # vor dem autouse-Fixture aus conftest.py gemerkt


def test_fruehere_kommentare(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    for bid, text in [("2026-12-01_1000_Acme_Intern", "Lesefluss bitte verbessern"),
                      ("2026-12-02_1000_Beta-GmbH_Intern", "Bitte wieder aufnehmen (X): „y“"),
                      ("2026-12-03_1000_Jetzt_Intern", "aktuelle Runde")]:
        (tmp_path / bid).mkdir()
        (tmp_path / bid / "feedback.jsonl").write_text(json.dumps({"id": "fb1", "dokument": "anschreiben",
                                                                   "kommentare": [{"text": text, "bezug": "gesamt"}]}) + "\n", encoding="utf-8")
    k = pipeline.fruehere_kommentare("2026-12-03_1000_Jetzt_Intern")
    assert [x["text"] for x in k] == ["Lesefluss bitte verbessern"]  # eigene Bewerbung und Automatik-Kommentare fehlen
    assert k[0]["firma"] == "Acme" and k[0]["dokument"] == "anschreiben"
    text = prompts._lernaufgabe("- Regel A", k)
    assert "Lesefluss bitte verbessern" in text and "Wiederholung heißt" in text


def test_anlagenzeile_folgt_einstellung(monkeypatch):
    monkeypatch.setattr(db, "config", lambda: {"anschreiben_anlagenzeile": False})
    assert STANDARD_ECHT() is False
    monkeypatch.setattr(anschreiben, "anlagenzeile_standard", lambda: False)
    assert anschreiben._wuensche_uebernehmen({"betreff": "x"}, {}) == {"betreff": "x"}  # Standard aus: nichts gespeichert
    assert anschreiben._wuensche_uebernehmen({"anlagenzeile": True}, {})["anlagenzeile"] is True
    assert "anlagenzeile" not in anschreiben._wuensche_uebernehmen({}, {"anlagenzeile": False})
    monkeypatch.setattr(db, "config", lambda: {})
    assert STANDARD_ECHT() is True
    monkeypatch.setattr(anschreiben, "anlagenzeile_standard", lambda: True)
    assert anschreiben._wuensche_uebernehmen({"anlagenzeile": False}, {})["anlagenzeile"] is False


def test_humanizer_kennt_regeln_und_kommentare():
    p = prompts.humanisieren({"absaetze": []}, "de", "- Erst Motivation, dann Studium", "  - gesamt: flüssiger bitte")
    assert "Erst Motivation" in p and "flüssiger bitte" in p and "Lesefluss" in p
