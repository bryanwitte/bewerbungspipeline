"""Eckdaten: feste Felder je Station, die Zeile im Lebenslauf zieht mit, Zusätze bleiben."""
from __future__ import annotations

import pytest
import yaml
from fastapi.testclient import TestClient
from pydantic import ValidationError

from cvpipe import db, eckdaten, render, server
from cvpipe.eckdaten import Eckdaten, anwenden, lesen

STUDIUM = {"id": "s", "aktiv": False, "kategorie": "ausbildung", "titel": {"de": "B.A.", "en": "B.A."}, "organisation": "AGSC",
           "untertitel": {"de": "AGSC, Tokio  |  Note: 1,4", "en": "AGSC, Tokyo  |  Grade: 1.4"}, "ort": "Tokio", "ende": "2026-09", "fakten": []}


def _eck(s, **k):
    return Eckdaten(**{**lesen(s), **k})


def test_ohne_aenderung_bleibt_die_zeile():
    s = {**STUDIUM, "start": "2022"}
    neu = anwenden(s, _eck(s))
    assert neu["untertitel"] == s["untertitel"] and "note" not in neu and neu["ort"] == "Tokio"


def test_firma_ort_und_note_landen_im_lebenslauf():
    neu = anwenden(STUDIUM, _eck(STUDIUM, organisation="Académie Générale", ort="Paris", note="1,7", start="2022", aktiv=True))
    assert render.untertitel(neu, "de") == "Académie Générale, Paris  |  Note: 1,7"
    assert render.untertitel(neu, "en") == "Académie Générale, Paris  |  Grade: 1.7"
    assert neu["aktiv"] and render.datum(neu, "de") == "2022 – 09/2026"


@pytest.mark.parametrize("zeile,alt,neu,erwartet", [
    ("Imbiss Sodo, Aachen (Betrieb des Onkels)", "Imbiss Sodo", "Sodo GmbH", "Sodo GmbH, Aachen (Betrieb des Onkels)"),
    ("Muster Space", "Muster Space GmbH", "Muster Space SE", "Muster Space SE"),   # anders geschrieben als das Feld
    ("Motorenfabrik GmbH, Duisburg", "", "Motorenfabrik GmbH", "Motorenfabrik GmbH, Duisburg"),
    ("", "", "Neu AG", "Neu AG")])
def test_firmenname(zeile, alt, neu, erwartet):
    s = {"id": "x", "kategorie": "arbeit", "titel": {"de": "A"}, "untertitel": {"de": zeile, "en": zeile}, "organisation": alt,
         "start": "2025-01", "ende": "heute"}
    assert render.untertitel(anwenden(s, _eck(s, organisation=neu)), "de") == erwartet


@pytest.mark.parametrize("k,meldung", [({"titel_de": " "}, "Titel"), ({"start": "2025-13"}, "Beginn"), ({"start": "2025-05", "ende": "2025-04"}, "vor dem Beginn"),
                                       ({"start": "", "ende": "2025-04"}, "auch den Beginn"), ({"kategorie": "x"}, "kategorie")])
def test_falsche_angaben(k, meldung):
    with pytest.raises(ValidationError, match=meldung):
        _eck({**STUDIUM, "start": "2022"}, **k)


def test_jahr_allein_vergleicht_nur_das_jahr():
    assert _eck(STUDIUM, start="2026-10", ende="2026").ende == "2026"


def test_was_fehlt():
    assert eckdaten.fehlt(STUDIUM) == "Zeitraum"
    assert eckdaten.fehlt({"kategorie": "arbeit", "start": "2025"}) == "Ende"
    assert eckdaten.fehlt({"kategorie": "engagement", "start": "2025"}) == ""


def test_endpunkt(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "STATIONEN", tmp_path)
    (tmp_path / "s.yaml").write_text("# Notiz\n" + yaml.safe_dump({**STUDIUM, "fakten": [{"id": "a", "text": "T"}]}, allow_unicode=True), encoding="utf-8")
    c = TestClient(server.app)
    e = {**lesen(STUDIUM), "start": "2022-10", "aktiv": True}
    assert c.put("/api/daten/stationen/s/eckdaten", json=e).status_code == 200
    text = (tmp_path / "s.yaml").read_text(encoding="utf-8")
    d = yaml.safe_load(text)
    assert d["start"] == "2022-10" and d["aktiv"] and d["fakten"] == [{"id": "a", "text": "T"}] and "# Notiz" in text
    r = c.put("/api/daten/stationen/s/eckdaten", json={**e, "ende": "2020"})
    assert r.status_code == 400 and r.json()["detail"] == "Das Ende liegt vor dem Beginn."
    assert c.put("/api/daten/stationen/fehlt/eckdaten", json=e).status_code == 404


def test_neue_station_bekommt_eine_id(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "STATIONEN", tmp_path)
    o = {"id": "", "aktiv": True, "kategorie": "arbeit", "titel": {"de": "Köchin"}, "organisation": "Muster & Co", "fakten": []}
    assert [db.station_speichern_obj(o), db.station_speichern_obj(o)] == ["koechin-muster-co", "koechin-muster-co-2"]
