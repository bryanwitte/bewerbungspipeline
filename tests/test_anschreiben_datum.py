"""Datum im Anschreiben (feste Zeitzone, Wunschdatum per Anmerkung) und klare Dateinamen."""
from __future__ import annotations

from datetime import datetime, timezone

from cvpipe import anschreiben, db, pipeline


def test_heute_in_der_zeitzone_des_unternehmens(monkeypatch):
    abends_utc = datetime(2026, 11, 4, 20, 0, tzinfo=timezone.utc)  # Berlin 21 Uhr, Tokio schon der 5.
    monkeypatch.setattr(db, "config", lambda: {"zeitzone": "Europe/Berlin"})
    assert str(anschreiben.heute(abends_utc)) == "2026-11-04"
    monkeypatch.setattr(db, "config", lambda: {"zeitzone": "Asia/Tokyo"})
    assert str(anschreiben.heute(abends_utc)) == "2026-11-05"


def test_unbekannte_zeitzone_faellt_auf_berlin_zurueck(monkeypatch):
    monkeypatch.setattr(db, "config", lambda: {"zeitzone": "Mond/Krater"})
    assert str(anschreiben.heute(datetime(2026, 11, 4, 23, 30, tzinfo=timezone.utc))) == "2026-11-05"


def test_wunschdatum(monkeypatch):
    monkeypatch.setattr(db, "person", lambda: {"ort": {"de": "Aachen, Deutschland", "en": "Aachen, Germany"}})
    assert anschreiben._ortdatum("de", "2026-11-04") == "Aachen, 04.11.2026"
    assert anschreiben._ortdatum("en", "2026-11-04") == "Aachen, 4 November 2026"
    assert anschreiben._ortdatum("de", "morgen") == anschreiben._ortdatum("de")  # Unsinn wird ignoriert


def test_wunschdatum_bleibt_bei_weiteren_anmerkungen():
    assert anschreiben._datum_uebernehmen({"datum": "2026-11-04"}, {})["datum"] == "2026-11-04"
    assert anschreiben._datum_uebernehmen({}, {"datum": "2026-11-04"})["datum"] == "2026-11-04"
    assert anschreiben._datum_uebernehmen({"datum": "04.11."}, {"datum": "2026-11-03"})["datum"] == "2026-11-03"
    assert "datum" not in anschreiben._datum_uebernehmen({"datum": ""}, {})


def test_kurzer_firmenname():
    assert pipeline.firma_kurz("voltigo (Anstellung über die Uni Musterstadt)") == "Voltigo"
    assert pipeline.firma_kurz("Erste Welle Ventures GmbH") == "ErsteWelleVentures"
    assert pipeline.firma_kurz("Müller & Söhne AG, Werk Köln") == "MuellerSoehne"
    assert pipeline.firma_kurz("") == "Firma"
    assert pipeline.name_kurz("Max Erik Mustermann") == "MaxMustermann"


def test_name_der_mappe(monkeypatch):
    monkeypatch.setattr(db, "person", lambda: {"name": "Max Erik Mustermann"})
    m = {"firma": "voltigo (Anstellung über die Uni Musterstadt)", "sprache": "de"}
    assert anschreiben._mappe_name(m) == "Bewerbungsmappe_MaxMustermann_Voltigo.pdf"
    assert anschreiben._mappe_name({**m, "sprache": "en"}) == "Application_MaxMustermann_Voltigo.pdf"
    assert anschreiben._dateiname(m, "anschreiben") == "Anschreiben_MaxMustermann_Voltigo"
