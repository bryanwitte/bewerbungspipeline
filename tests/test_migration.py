"""Migration der config.yaml an einer Kopie prüfen (die echte Datei bleibt unberührt)."""
from __future__ import annotations

import shutil

import yaml

from cvpipe import db


def test_migration_ergaenzt_suche_einmalig(tmp_path, monkeypatch):
    shutil.copy(db.MUSTER / "config.yaml", tmp_path / "config.yaml")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    db.migrieren()
    erster = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    db.migrieren()
    zweiter = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert erster == zweiter  # idempotent
    cfg = yaml.safe_load(zweiter)
    assert cfg["modelle"]["suche"] == "claude-sonnet-5-6"
    assert cfg["effort"]["suche"] == "low"
    assert erster.count("  suche:") == 2
    assert cfg["suche"]["max_alter_tage"] == 45 and cfg["suche"]["quellen"] == ["arbeitsagentur", "arbeitnow", "firmen"]
    assert cfg["suche"]["paket_groesse"] == 25 and cfg["suche"]["max_treffer_pro_lauf"] == 100
    assert cfg["suche"]["geschmack_alle"] == 10 and cfg["suche"]["websuche_max_runden"] == 12
    assert cfg["modelle"]["entdecken"] == "claude-sonnet-5-6" and cfg["effort"]["entdecken"] == "low"
    assert cfg["modelle"]["kontakte"] == "claude-sonnet-5-6" and cfg["effort"]["kontakte"] == "low"
    assert cfg["suche"]["nachfassen_tage"] == 7 and cfg["suche"]["kaltmail_max_woerter"] == 90
    assert cfg["ablauf"] == {"kontakt_zuerst_tage": 4, "initiativ_tage": 14, "max_kontakte": 2,
                             "aus_warteschlange": True, "parallel_firmen": 2}
    assert cfg["suche"]["notiz_max_zeichen"] == 300 and cfg["suche"]["initiativ_anzahl"] == 10
    assert cfg["humanizer"]["kontakte"] is True and cfg["humanizer"]["anschreiben"] is True
    assert cfg["suche"]["websuche_seiten_abrufen"] is False
    assert cfg["gestaltung"] == {"ueberschrift_farbe": "37AE2A", "foto_abstand_oben_mm": 11.1}
    assert cfg["zeitzone"] == "Europe/Berlin"
    assert cfg["regeln_lernen"] is True


MINI = """modelle:
  analyse: claude-sonnet-5-5
  suche: claude-opus-5-5
effort:
  interview: low
"""


def test_migration_laesst_eigene_werte_stehen(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text(MINI, encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    db.migrieren()
    cfg = yaml.safe_load((tmp_path / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["modelle"]["suche"] == "claude-opus-5-5"
    assert cfg["modelle"]["analyse"] == "claude-sonnet-5-5" and cfg["effort"]["interview"] == "low"
