"""Pause-Schalter für die Vorbereitung: nichts startet mehr von selbst, laufende Läufe halten nach dem aktuellen Schritt an,
was der Bewerber danach per Knopf startet, läuft trotzdem. Der Schalter übersteht einen Neustart."""
from __future__ import annotations

import threading

from cvpipe import ablauf, ablauf_lauf, formular_auto, vorbereitung_pause


def test_schalter_bleibt_gespeichert():
    assert not vorbereitung_pause.pausiert()
    s = vorbereitung_pause.schalten(True)
    assert s["pause"] and s["seit"]
    assert vorbereitung_pause.pausiert()
    assert (vorbereitung_pause._pfad()).exists()  # liegt in suche/, übersteht den Neustart
    assert not vorbereitung_pause.schalten(False)["pause"]
    assert not vorbereitung_pause.pausiert()


def test_kaputte_datei_heisst_nicht_pausiert():
    p = vorbereitung_pause._pfad()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("{kaputt", encoding="utf-8")
    assert not vorbereitung_pause.pausiert()


def test_pause_haelt_laufende_laeufe_an():
    stopp = threading.Event()
    with vorbereitung_pause.beobachtet(stopp):
        vorbereitung_pause.schalten(True)
        assert stopp.is_set()
    andere = threading.Event()
    with vorbereitung_pause.beobachtet(andere):  # nach dem Einschalten per Knopf gestartet: läuft
        assert not andere.is_set()
    vorbereitung_pause.schalten(False)
    assert not vorbereitung_pause._BEOBACHTET  # abgemeldet


def test_pause_verhindert_automatischen_start():
    gestartet = []
    starten = lambda fn, art: gestartet.append(art) or "j1"
    vorbereitung_pause.schalten(True)
    assert not ablauf_lauf.automatisch_starten(starten)
    assert not ablauf_lauf.automatisch_starten(starten, ohne_ki_offen=True)
    assert gestartet == []
    vorbereitung_pause.schalten(False)
    assert ablauf_lauf.automatisch_starten(starten) and gestartet == ["vorbereiten"]


def test_pause_mitten_im_lauf_stoppt_nach_dem_schritt(monkeypatch):
    firmen = {"a": {"name": "A"}, "b": {"name": "B"}}
    monkeypatch.setattr(ablauf, "laden", lambda: {"firmen": firmen})
    monkeypatch.setattr(ablauf, "_aendern", lambda fid, fn: None)
    schritte = []

    def naechster(fid):
        return ({"name": firmen[fid]["name"]}, {"art": "kontakte_finden", "text": "Kontakte finden"})

    def ausfuehren(e, s, fp):
        schritte.append(e["name"])
        vorbereitung_pause.schalten(True)  # Bewerber drückt Pause, während der erste Schritt läuft

    monkeypatch.setattr(ablauf_lauf, "_naechster", naechster)
    monkeypatch.setattr(ablauf_lauf, "ausfuehren", ausfuehren)
    monkeypatch.setattr(ablauf_lauf, "_ki_gesperrt", lambda: "")
    monkeypatch.setattr(ablauf_lauf.db, "config", lambda: {"ablauf": {"parallel_firmen": 1}})
    meldungen = []
    r = ablauf_lauf.vorbereiten(meldungen.append)
    assert schritte == ["A"]  # der laufende Schritt endet, danach nichts mehr
    assert r["angehalten"] == vorbereitung_pause.GRUND
    assert any("pausiert" in m for m in meldungen)


def test_status_meldet_pause():
    vorbereitung_pause.schalten(True)
    s = ablauf_lauf.status()
    assert s["pausiert"] and s["pausiert_seit"]
    vorbereitung_pause.schalten(False)
    assert not ablauf_lauf.status()["pausiert"]


def test_formulare_werden_bei_pause_nicht_vorgemerkt(monkeypatch):
    monkeypatch.setattr(formular_auto, "an", lambda: True)
    monkeypatch.setattr(formular_auto, "_geeignet", lambda bid: True)
    gespeichert = []
    monkeypatch.setattr(formular_auto.formular, "_stand_speichern", lambda bid, s: gespeichert.append(bid))
    vorbereitung_pause.schalten(True)
    assert formular_auto.vormerken(["b1"]) == 0 and gespeichert == []


def test_endpunkt_schaltet_pause():
    from fastapi.testclient import TestClient
    from cvpipe import server
    c = TestClient(server.app)
    r = c.put("/api/ablauf/pause", json={"pause": True})
    assert r.status_code == 200 and r.json()["pausiert"]
    assert c.put("/api/ablauf/pause", json={"pause": False}).json()["pausiert"] is False
