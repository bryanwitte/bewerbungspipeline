"""Fremde Webseiten dürfen den lokalen Server weder auslesen noch etwas auslösen lassen."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from cvpipe import db, schutz, server

LOKAL = "http://127.0.0.1:8765"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setattr(schutz, "ERLAUBTE_HOSTS", schutz.LOKALE_HOSTS)  # ohne die Ausnahme für die übrigen Tests
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    return TestClient(server.app, base_url=LOKAL)


@pytest.mark.parametrize("host", ["127.0.0.1:8765", "localhost:8765", "localhost", "[::1]:8765"])
def test_lokale_adressen_gehen(client, host):
    assert client.get("/api/lead-arten", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8765", "127.0.0.1.evil.example", "localhost.evil.example",
                                  "127.0.0.1@evil.example", "192.168.0.5:8765", "[kaputt", ""])
@pytest.mark.parametrize("pfad", ["/api/lead-arten", "/app/", "/klassisch"])
def test_fremder_hostname_wird_abgelehnt(client, host, pfad):
    assert client.get(pfad, headers={"Host": host}).status_code == 403


def test_eigene_oberflaeche_darf_aendern(client):
    kopf = {"Origin": LOKAL, "Sec-Fetch-Site": "same-origin"}
    assert client.post("/api/warteschlange/erneut", headers=kopf).status_code == 200


def test_werkzeuge_ohne_browser_duerfen_aendern(client):
    assert client.post("/api/warteschlange/erneut").status_code == 200


@pytest.mark.parametrize("origin", ["https://evil.example", "null", "http://127.0.0.1:3000", "http://localhost:8765",
                                    "https://127.0.0.1:8765", "http://127.0.0.1:8765.evil.example"])
def test_fremde_herkunft_wird_abgelehnt(client, origin):
    assert client.post("/api/warteschlange/erneut", headers={"Origin": origin}).status_code == 403
    assert client.get("/api/lead-arten", headers={"Origin": origin}).status_code == 403


def test_upload_von_fremder_seite_wird_abgelehnt(client):
    r = client.post("/api/dokumente", files={"dateien": ("x.txt", b"hallo")}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize("seite", ["cross-site", "same-site"])
def test_eingebettete_anfragen_ohne_origin(client, seite):
    """Bilder, Frames und Formulare fremder Seiten schicken bei GET keinen Origin, aber Sec-Fetch-Site."""
    for pfad in ("/api/lead-arten", "/dateien/b1/x.pdf", "/dokumente/d1/original", "/vorschau/b1/s1.png", "/static/suche.js"):
        assert client.get(pfad, headers={"Sec-Fetch-Site": seite}).status_code == 403


def test_link_auf_die_app_bleibt_moeglich(client):
    kopf = {"Sec-Fetch-Site": "cross-site", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Dest": "document"}
    assert client.get("/app/", headers=kopf).status_code == 200


def test_einbetten_in_fremde_seiten_ist_gesperrt(client):
    r = client.get("/app/")
    assert r.headers["content-security-policy"] == "frame-ancestors 'self'"
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("pfad", ["/dateien/%2e%2e/config.yaml", "/dateien/gibtsnicht/x.pdf", "/api/bewerbungen/gibtsnicht"])
def test_unbekannte_bewerbung_ist_404(client, pfad):
    assert client.get(pfad).status_code == 404
