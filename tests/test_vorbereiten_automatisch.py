"""Ohne Knopf: Nachholen startet von selbst, aber nicht doppelt, nicht direkt nach einem Limit, nicht bei Fehlern."""
from __future__ import annotations

import threading
import time

from cvpipe import ablauf, ablauf_lauf


def test_automatisch_starten_wartet_nach_limit(monkeypatch):
    gestartet = []
    starten = lambda fn, art: gestartet.append(art) or "j1"
    monkeypatch.setitem(ablauf_lauf._ANGEHALTEN_BIS, "zeit", time.time() + 60)
    assert not ablauf_lauf.automatisch_starten(starten)
    monkeypatch.setitem(ablauf_lauf._ANGEHALTEN_BIS, "zeit", 0.0)
    assert ablauf_lauf.automatisch_starten(starten) and gestartet == ["vorbereiten"]
    ablauf_lauf.LAEUFT.set()
    try:
        assert not ablauf_lauf.automatisch_starten(starten)
    finally:
        ablauf_lauf.LAEUFT.clear()


def test_nachholen_ueberspringt_firmen_mit_fehler(monkeypatch):
    monkeypatch.setattr(ablauf, "laden", lambda: {"firmen": {"a": {"name": "A"}, "b": {"name": "B", "fehler": "kaputt"}}})
    gesehen = []
    monkeypatch.setattr(ablauf_lauf, "firma_vorbereiten",
                        lambda fid, fp, stopp: gesehen.append(fid) or {"erledigt": 0, "fehler": 0, "angehalten": ""})
    ablauf_lauf.vorbereiten(ohne_fehler=True)
    assert gesehen == ["a"]
    gesehen.clear()
    ablauf_lauf.vorbereiten(nur="b")
    assert gesehen == ["b"]


def test_eine_firma_nie_doppelt(monkeypatch):
    monkeypatch.setattr(ablauf, "laden", lambda: {"firmen": {"a": {"name": "A"}}})
    monkeypatch.setattr(ablauf_lauf, "_firma_vorbereiten", lambda fid, fp, stopp: {"erledigt": 1, "fehler": 0, "angehalten": ""})
    assert ablauf_lauf._reservieren("a")
    try:
        assert ablauf_lauf.firma_vorbereiten("a", lambda _: None, threading.Event())["erledigt"] == 0
    finally:
        ablauf_lauf._AKTIV.pop("a", None)
    try:
        assert ablauf_lauf.firma_vorbereiten("a", lambda _: None, threading.Event())["erledigt"] == 1
    finally:
        ablauf_lauf._AKTIV.pop("a", None)


def test_grenze_haelt_vorbereitung_an_bis_zum_reset(monkeypatch):
    from cvpipe import db, llm
    monkeypatch.setattr(db, "einstellung", lambda pfad: 80)
    monkeypatch.setitem(ablauf_lauf._ANGEHALTEN_BIS, "zeit", 0.0)
    reset = time.time() + 3600
    monkeypatch.setattr(llm, "auslastung", lambda: {"five_hour": 0.79, "five_hour_reset": reset, "seven_day": 0.5, "seven_day_reset": reset})
    assert ablauf_lauf._ueber_grenze() == ""
    monkeypatch.setattr(llm, "auslastung", lambda: {"five_hour": 0.81, "five_hour_reset": reset})
    assert "81 %" in ablauf_lauf._ueber_grenze() and ablauf_lauf._ANGEHALTEN_BIS["zeit"] == reset
    assert not ablauf_lauf.automatisch_starten(lambda fn, art: "j")
    monkeypatch.setattr(llm, "auslastung", lambda: {"five_hour": 0.95, "five_hour_reset": time.time() - 1})
    assert ablauf_lauf._ueber_grenze() == ""  # Fenster schon zurückgesetzt
    monkeypatch.setattr(db, "einstellung", lambda pfad: 100)
    monkeypatch.setattr(llm, "auslastung", lambda: {"five_hour": 0.99, "five_hour_reset": reset})
    assert ablauf_lauf._ueber_grenze() == ""


def test_auslastung_aus_stream():
    from cvpipe import llm
    roh = "\n".join([
        '{"type":"system"}',
        '{"type":"rate_limit_event","rate_limit_info":{"unifiedWindows":{"five_hour":{"utilization":0.71,"resetsAt":123},"seven_day":{"utilization":0.54,"resetsAt":456}}}}',
        '{"type":"result","structured_output":{"ok":true}}',
    ])
    assert llm._ergebnis_aus_stream(roh)["structured_output"] == {"ok": True}
    a = llm.auslastung()
    assert a["five_hour"] == 0.71 and a["seven_day_reset"] == 456


def test_hunter_schritte_laufen_trotz_ki_grenze(monkeypatch):
    from cvpipe import ablauf_lauf
    monkeypatch.setattr(ablauf_lauf, "_ueber_grenze", lambda: "Claude bei 90 %")
    gestartet = []
    assert not ablauf_lauf.automatisch_starten(lambda fn, art: gestartet.append(art) or "j")
    assert ablauf_lauf.automatisch_starten(lambda fn, art: gestartet.append(art) or "j", ohne_ki_offen=True)
    assert gestartet == ["vorbereiten"]


def test_kein_nachholen_wenn_nur_firmen_mit_fehler_offen(monkeypatch):
    """Nachholen lässt Firmen mit Fehler liegen. Hat nur so eine Firma automatische Schritte, darf Heute keinen Lauf
    starten: der endete sofort, Heute lüde neu und startete den nächsten (Endlosschleife, Server unter Volllast)."""
    from fastapi.testclient import TestClient
    from cvpipe import server, server_ablauf
    schritt = {"art": "person_recherchieren", "text": "x", "auto": True}
    firmen = [{"id": "owow", "name": "OWOW", "fehler": "abgebrochen", "zustand": "aktiv", "schritte": [schritt]}]
    monkeypatch.setattr(ablauf, "uebersicht", lambda: {"firmen": firmen, "vorbereitbar": 1})
    gestartet = []
    monkeypatch.setattr(ablauf_lauf, "automatisch_starten", lambda *a, **k: gestartet.append(1) or True)
    c = TestClient(server.app)
    assert c.get("/api/ablauf").status_code == 200 and gestartet == []
    firmen.append({"id": "acme", "name": "ACME", "fehler": "", "zustand": "aktiv", "schritte": [schritt]})
    assert c.get("/api/ablauf").status_code == 200 and gestartet == [1]
