"""Formular-Fenster: Hat der Bewerber Chrome geschlossen, startet der nächste Klick ein neues Fenster statt mit einem
Fehler abzubrechen."""
from __future__ import annotations

import pytest

from cvpipe import formular_fenster as ff


class ToterKontext:
    def cookies(self):
        raise RuntimeError("Target page, context or browser has been closed")


class LebenderKontext:
    def cookies(self):
        return []


@pytest.fixture(autouse=True)
def sauber(monkeypatch):
    monkeypatch.setitem(ff._FENSTER, "ctx", None)
    monkeypatch.setitem(ff._FENSTER, "seiten", {})


def test_geschlossenes_fenster_wird_neu_gestartet(monkeypatch):
    ff._FENSTER["ctx"] = ToterKontext()
    versuche = []

    def laden(bid, url):
        versuche.append(ff._FENSTER["ctx"])
        if isinstance(ff._FENSTER["ctx"], ToterKontext):
            raise RuntimeError("Target page, context or browser has been closed")
        return {"url": url, "felder": [], "hindernis": ""}

    monkeypatch.setattr(ff, "_laden", laden)
    assert ff._anzeigen("b1", "https://x.io")["url"] == "https://x.io"
    assert len(versuche) == 2 and versuche[1] is None  # zweiter Versuch mit frischem Fenster


def test_anderer_fehler_bei_offenem_fenster_wird_gemeldet(monkeypatch):
    ff._FENSTER["ctx"] = LebenderKontext()

    def laden(bid, url):
        raise RuntimeError("net::ERR_INTERNET_DISCONNECTED")

    monkeypatch.setattr(ff, "_laden", laden)
    with pytest.raises(RuntimeError, match="DISCONNECTED"):
        ff._anzeigen("b1", "https://x.io")


def test_lebt():
    assert not ff._lebt()
    ff._FENSTER["ctx"] = ToterKontext()
    assert not ff._lebt()
    ff._FENSTER["ctx"] = LebenderKontext()
    assert ff._lebt()
