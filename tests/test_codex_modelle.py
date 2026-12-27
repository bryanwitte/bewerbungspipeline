"""Codex wählt sein Modell nach der Aufgabe (Stufe des Claude-Modells), Migration und Aufräumen beim Limit."""
from __future__ import annotations

import yaml

from cvpipe import ablauf_lauf, db, llm, llm_codex, pipeline

MODELLE = {"opus": "gpt-6.3-astra", "sonnet": "gpt-6.1-terra", "haiku": "gpt-6-luna"}


def test_modell_nach_aufgabe():
    codex = {"modell": None, "modelle": MODELLE}
    assert llm_codex.modell_fuer(codex, "claude-opus-5-5") == "gpt-6.3-astra"
    assert llm_codex.modell_fuer(codex, "claude-sonnet-5-5") == "gpt-6.1-terra"
    assert llm_codex.modell_fuer(codex, "haiku") == "gpt-6-luna"
    assert llm_codex.modell_fuer(codex, "irgendwas") is None
    assert llm_codex.modell_fuer({"modell": "fest", "modelle": MODELLE}, "claude-opus-5-5") == "fest"
    assert llm_codex.modell_fuer({}, "claude-opus-5-5") is None


def test_effort_aus_aufgabe_sonst_codex_standard():
    assert llm_codex.effort_fuer({"effort": "medium"}, None) == "medium"
    assert llm_codex.effort_fuer({"effort": "medium"}, "low") == "low"
    assert llm_codex.effort_fuer({}, None) is None
    assert llm_codex.effort_fuer({"effort": "ultra"}, None) is None


def _migrieren(tmp_path, monkeypatch, text):
    (tmp_path / "config.yaml").write_text(text, encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(db, "einrichten", lambda: [])
    for d in ("DATEN", "BEWERBUNGEN"):
        monkeypatch.setattr(db, d, tmp_path / d.lower())
    db.migrieren()
    db.migrieren()
    return (tmp_path / "config.yaml").read_text(encoding="utf-8")


def test_migration_traegt_codex_modelle_ein(tmp_path, monkeypatch):
    text = _migrieren(tmp_path, monkeypatch, "codex:\n  befehl: codex\n  modell: null\n\nformular:\n  automatisch: true\n")
    cfg = yaml.safe_load(text)
    assert cfg["codex"]["modelle"] == MODELLE and cfg["codex"]["effort"] == "medium"
    assert cfg["codex"]["befehl"] == "codex" and cfg["formular"]["automatisch"] is True
    assert text.count("\n  modelle:") == 1


def test_migration_laesst_eigene_werte(tmp_path, monkeypatch):
    text = _migrieren(tmp_path, monkeypatch, "codex:\n  modelle:\n    opus: eigenes\n  effort: high\n")
    cfg = yaml.safe_load(text)
    assert cfg["codex"] == {"modelle": {"opus": "eigenes"}, "effort": "high"}


def test_limit_raeumt_halbe_bewerbung_weg(monkeypatch):
    weg = []
    monkeypatch.setattr(pipeline, "loeschen", weg.append)
    ablauf_lauf._halbe_bewerbung_wegraeumen(llm.LimitErreicht("x", bewerbung="b1"), lambda _: None)
    ablauf_lauf._halbe_bewerbung_wegraeumen(llm.LimitErreicht("x", bewerbung="b2", cv_fertig=True), lambda _: None)
    ablauf_lauf._halbe_bewerbung_wegraeumen(llm.LimitErreicht("x"), lambda _: None)
    assert weg == ["b1"]
