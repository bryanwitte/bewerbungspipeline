"""Anschreiben-Regel der Warteschlange kommt aus den Einstellungen (Standard: nur wenn verlangt)."""
from __future__ import annotations

import yaml
from fastapi.testclient import TestClient

from cvpipe import db, server, warteschlange


def test_standard_und_speichern(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("foto:\n  de: true\n", encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    assert db.einstellung("warteschlange.anschreiben") == "auto"
    db.einstellungen_speichern({"warteschlange.anschreiben": "immer"})
    assert db.einstellung("warteschlange.anschreiben") == "immer"
    eintrag = next(e for e in db.einstellungen() if e["pfad"] == "warteschlange.anschreiben")
    assert eintrag["texte"]["auto"] == "wenn verlangt"


def test_migration_ergaenzt_block_einmal(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("foto:\n  de: true\n", encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    monkeypatch.setattr(db, "einrichten", lambda: [])
    for d in ("DATEN", "BEWERBUNGEN"):
        monkeypatch.setattr(db, d, tmp_path / d.lower())
    db.migrieren()
    db.migrieren()
    text = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert text.count("\nwarteschlange:") == 1
    assert yaml.safe_load(text)["warteschlange"]["anschreiben"] == "auto"


def test_start_nimmt_die_einstellung(monkeypatch):
    gestartet = {}
    monkeypatch.setattr(db, "einstellung", lambda pfad: "nie")
    monkeypatch.setattr(warteschlange, "abarbeiten", lambda fp, a: gestartet.setdefault("anschreiben", a))
    monkeypatch.setattr(server, "_job", lambda fn, art: (fn(lambda _: None), "j1")[1])
    monkeypatch.setattr(warteschlange.LAEUFT, "is_set", lambda: False)
    c = TestClient(server.app)
    assert c.post("/api/warteschlange/start", json={}).json() == {"job": "j1"}
    assert gestartet["anschreiben"] == "nie"
    assert c.post("/api/warteschlange/start", json={"anschreiben": "quatsch"}).status_code == 400
