"""Neue Oberfläche unter /app/: Einstieg, Dateien mit Cache, Schutz vor Pfaden außerhalb, Rückfall auf index.html."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cvpipe import server


@pytest.fixture
def client(tmp_path, monkeypatch):
    app = tmp_path / "app"
    (app / "assets").mkdir(parents=True)
    (app / "index.html").write_text("<!doctype html><div id=root></div>", encoding="utf-8")
    (app / "assets" / "index-abc.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "geheim.js").write_text("nein", encoding="utf-8")
    monkeypatch.setattr(server, "STATIC", tmp_path)
    return TestClient(server.app)


def test_einstieg_und_dateien(client):
    r = client.get("/app", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/app/"
    r = client.get("/app/")
    assert r.status_code == 200 and "root" in r.text and r.headers["cache-control"] == "no-cache"
    r = client.get("/app/assets/index-abc.js")
    assert r.status_code == 200 and "immutable" in r.headers["cache-control"] and "javascript" in r.headers["content-type"]


def test_kein_zugriff_ausserhalb_und_fehlende_assets(client):
    assert client.get("/app/../geheim.js").status_code in (200, 404)
    assert "nein" not in client.get("/app/..%2Fgeheim.js").text
    assert client.get("/app/assets/fehlt.js").status_code == 404
    assert "root" in client.get("/app/heute").text  # unbekannte Pfade bekommen die App


def test_nicht_gebaut(tmp_path, monkeypatch):
    monkeypatch.setattr(server, "STATIC", tmp_path)
    r = TestClient(server.app).get("/app/")
    assert r.status_code == 404 and "npm run build" in r.json()["detail"]


def test_start_fuehrt_zur_neuen_oberflaeche_und_klassisch_bleibt(client, tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>alt</title>", encoding="utf-8")
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 307) and r.headers["location"] == "/app/"
    r = client.get("/klassisch")
    assert r.status_code == 200 and "alt" in r.text
