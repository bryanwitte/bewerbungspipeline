"""Motivationsinterview: Fragen, Auswerten, Übernehmen, ohne echte KI."""
from __future__ import annotations

import pytest

from cvpipe import db, einrichtung, llm, motivation

FRAGE = {"frage": "Woher kommt das?", "art": "vertiefung", "thema": "herkunft", "begruendung": "", "fortschritt": 40, "fertig": False}


@pytest.fixture
def ki(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "INTERVIEWS", tmp_path / "interviews")
    monkeypatch.setattr(db, "PERSON", tmp_path / "person.yaml")
    db.PERSON.write_text("name: Mia Beispiel\nmotivation:\n  - {id: design, text: Ich mag Design.}\n", encoding="utf-8")
    aufrufe, antworten = [], []
    monkeypatch.setattr(motivation.interview, "_kurzuebersicht", lambda: "- a: Praktikum")
    monkeypatch.setattr(llm, "aufrufen", lambda prompt, *a, **k: aufrufe.append((k["schritt"], prompt)) or antworten.pop(0))
    return aufrufe, antworten


def test_ablauf_bis_person_yaml(ki):
    aufrufe, antworten = ki
    assert motivation.laden()["verlauf"][0]["frage"] == motivation.ERSTE_FRAGE_UPDATE  # es gibt schon einen Punkt
    antworten += [FRAGE, {"punkte": [{"id": "design", "text": "Ich baue gern  Dinge."}, {"id": "", "text": "Neu"}, {"id": "x", "text": " "}],
                          "rueckfragen": ["Und sonst?"]}]
    s = motivation.antworten("Als ich ein Regal gebaut habe.")
    assert s["fortschritt"] == 40 and s["verlauf"][0]["antwort"].startswith("Als ich") and s["verlauf"][1]["antwort"] is None
    assert "Ich mag Design." in aufrufe[0][1] and "NICHT nach Zeitraum" in aufrufe[0][1]
    assert motivation.auswerten()["vorschlag"] == [{"id": "design", "text": "Ich baue gern Dinge."}, {"id": "", "text": "Neu"}]
    assert einrichtung.motivation() == [{"id": "design", "text": "Ich mag Design."}]  # erst nach „Übernehmen“
    motivation.uebernehmen()
    assert einrichtung.motivation() == [{"id": "design", "text": "Ich baue gern Dinge."}, {"id": "punkt-1", "text": "Neu"}]
    s = motivation.laden()
    assert s["uebernommen"] and s["vorher"] == [{"id": "design", "text": "Ich mag Design."}] and not s["laeuft"]


def test_antwort_bleibt_bei_ki_fehler_erhalten(ki, monkeypatch):
    def kaputt(*a, **k):
        raise llm.LLMFehler("weg")
    monkeypatch.setattr(llm, "aufrufen", kaputt)
    with pytest.raises(llm.LLMFehler):
        motivation.antworten("Wichtig")
    assert motivation.laden()["verlauf"][0]["antwort"] == "Wichtig"
    with pytest.raises(llm.LLMFehler):
        motivation.auswerten()
    assert not motivation.laden()["laeuft"]


def test_leere_eingaben_und_neustart(ki):
    with pytest.raises(ValueError):
        motivation.antworten(" ")
    with pytest.raises(ValueError):
        motivation.auswerten()
    with pytest.raises(ValueError):
        motivation.uebernehmen()
    ki[1].append(FRAGE)
    motivation.antworten("", ueberspringen=True)
    assert motivation.neu_starten()["id"] is None and motivation.laden()["id"] is None
    assert len(list((db.INTERVIEWS / "_papierkorb").glob("motivation-*.json"))) == 1
