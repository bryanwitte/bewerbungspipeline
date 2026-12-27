"""Bewerbung auf eine andere Sprache umstellen: Meta-Sprache zuerst, dann je ein Feedback-Lauf für CV und Anschreiben."""
from __future__ import annotations

import json

import pytest

from cvpipe import anschreiben, pipeline


def test_sprache_wechseln(tmp_path, monkeypatch):
    o = tmp_path / "b1"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": "b1", "sprache": "en", "version": 1, "anschreiben_version": 1}), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ordner", lambda bid: o)
    aufrufe = []
    monkeypatch.setattr(pipeline, "feedback_anwenden",
                        lambda bid, kom, fp: aufrufe.append(("cv", pipeline.meta(bid)["sprache"], kom[0]["text"])))
    monkeypatch.setattr(anschreiben, "feedback", lambda bid, kom, fp: aufrufe.append(("as", pipeline.meta(bid)["sprache"], kom[0]["text"])))
    pipeline.sprache_wechseln("b1", "de")
    assert [a[:2] for a in aufrufe] == [("cv", "de"), ("as", "de")]
    assert "Deutsch" in aufrufe[0][2]
    with pytest.raises(ValueError):
        pipeline.sprache_wechseln("b1", "de")
    with pytest.raises(ValueError):
        pipeline.sprache_wechseln("b1", "fr")


def test_neu_erstellen(tmp_path, monkeypatch):
    o = tmp_path / "b2"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": "b2", "sprache": "en", "version": 3, "anschreiben_version": 2}), encoding="utf-8")
    (o / "stelle.json").write_text(json.dumps({"firma": "ACME"}), encoding="utf-8")
    (o / "anschreiben_v2.json").write_text(json.dumps({"art": "anschreiben"}), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ordner", lambda bid: o)
    monkeypatch.setattr(pipeline.prompts, "lebenslauf_erstellen", lambda *a, **k: "prompt")
    monkeypatch.setattr(pipeline, "_erstellen_mit_pruefung", lambda *a, **k: ({"begruendung": "neu"}, [], {}))
    aufrufe = []
    monkeypatch.setattr(pipeline, "_rendern_und_einpassen", lambda o_, m, cv, st, fp: aufrufe.append(("cv", m["sprache"], cv["begruendung"])))
    monkeypatch.setattr(anschreiben, "erstellen", lambda bid, art, fp: aufrufe.append(("as", art)))
    assert pipeline.neu_erstellen("b2") == "b2"
    assert aufrufe == [("cv", "en", "neu"), ("as", "anschreiben")]
