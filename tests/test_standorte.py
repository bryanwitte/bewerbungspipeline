"""Standorte der Treffer vereinheitlichen, damit sich danach filtern lässt."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cvpipe import server, treffer


@pytest.mark.parametrize("ort, erwartet", [
    ("Munich Office", ["München"]),
    ("Munich", ["München"]),
    ("Metropolregion München", ["München"]),
    ("Garching bei München", ["München"]),
    ("München", ["München"]),
    ("Berlin, Deutschland", ["Berlin"]),
    ("Nürnberg, Mittelfranken", ["Nürnberg"]),
    ("Hybrid Paris", ["Paris"]),
    ("Köln", ["Köln"]),
    ("Cologne, Germany", ["Köln"]),
    ("Deutschland", ["Deutschland"]),
    ("Mörfelden-Walldorf", ["Mörfelden-Walldorf"]),
    ("Berlin / Hamburg", ["Berlin", "Hamburg"]),
    ("Munich; Berlin", ["München", "Berlin"]),
    ("Remote", ["Remote"]),
    ("Remote, Germany", ["Remote"]),
    ("", []),
    ("   ", []),
])
def test_standorte(ort, erwartet):
    assert treffer.standorte(ort) == erwartet


def test_trefferliste_liefert_die_zuordnung(monkeypatch):
    monkeypatch.setattr(treffer, "liste", lambda kategorie=None, status=None: [{"id": "a", "ort": "Munich Office"},
                                                                                {"id": "b", "ort": "Aachen"}, {"id": "c", "ort": ""}])
    d = TestClient(server.app).get("/api/suche/treffer").json()
    assert d["standorte"] == {"Munich Office": ["München"], "Aachen": ["Aachen"], "": []}
