"""Gruppen im Lebenslauf: Gesamtzeitraum als Standard, auf Wunsch die einzelnen Zeiträume der Mitglieder."""
from __future__ import annotations

import yaml

from cvpipe import db, render

ST = {"tiedtke": {"start": "2022-09", "ende": "2022-09", "kategorie": "arbeit"},
      "liesen": {"start": "2026-01", "ende": "2026-02", "kategorie": "arbeit"}}


def _gruppe(monkeypatch, **extra):
    g = {"id": "praktika", "titel": {"de": "Praktika", "en": "Internships"}, "stationen": ["tiedtke", "liesen"], **extra}
    monkeypatch.setattr(db, "gruppen", lambda: {"praktika": g})


def test_standard_ist_der_gesamtzeitraum(monkeypatch):
    _gruppe(monkeypatch)
    assert render.datum(render.gruppen_station("gruppe:praktika", ST), "de") == "09/2022 – 02/2026"


def test_einzelne_zeitraeume_neueste_zuerst(monkeypatch):
    _gruppe(monkeypatch, zeitraeume_einzeln=True)
    s = render.gruppen_station("gruppe:praktika", ST)
    assert render.datum(s, "de") == "01/2026 – 02/2026, 09/2022"
    assert s["start"] == "2022-09" and s["ende"] == "2026-02"  # Sortierung im Lebenslauf bleibt wie gehabt


def test_speichern_behaelt_die_einstellung(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "GRUPPEN", tmp_path / "gruppen.yaml")
    db.gruppen_speichern([{"id": "praktika", "titel": {"de": "P", "en": "I"}, "stationen": ["a", "b"], "zeitraeume_einzeln": True}])
    assert yaml.safe_load((tmp_path / "gruppen.yaml").read_text(encoding="utf-8"))[0]["zeitraeume_einzeln"] is True
