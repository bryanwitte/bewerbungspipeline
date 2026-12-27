"""Endpunkt Formular ausfüllen: auf Wunsch aus den gemerkten Antworten (ohne neue Zuordnung durch Claude)."""
from __future__ import annotations

from fastapi.testclient import TestClient

from cvpipe import formular, pipeline, server, server_formular


def test_ausfuellen_mit_speicher(monkeypatch):
    aufrufe = []
    monkeypatch.setattr(pipeline, "ordner", lambda bid: bid)
    monkeypatch.setattr(formular, "ausfuellen", lambda bid, fp, speicher=False: aufrufe.append((bid, speicher)) or {})
    monkeypatch.setattr(server_formular, "_job", lambda fn: fn(lambda _: None) or "j1")
    c = TestClient(server.app)
    assert c.post("/api/bewerbungen/b1/formular").json() == {"job": "j1"}
    assert c.post("/api/bewerbungen/b1/formular", json={"speicher": True}).json() == {"job": "j1"}
    assert aufrufe == [("b1", False), ("b1", True)]
