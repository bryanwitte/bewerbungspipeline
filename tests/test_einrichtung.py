"""Einrichten: Stand aus den Dateien, Stammdaten, Foto, Motivation, Überspringen und die Sperre vor der ersten Bewerbung."""
from __future__ import annotations

import io

import pytest
import yaml
from fastapi.testclient import TestClient
from PIL import Image

from cvpipe import db, einrichtung, server

DATEN = {"name": "Mia  Beispiel", "email": "mia@example.org", "telefon": "0170 1", "linkedin": "https://www.linkedin.com/in/mia/",
         "ort_de": "Köln, Deutschland", "ort_en": "Cologne, Germany", "beruf_de": "Designerin, Illustratorin", "beruf_en": "Designer",
         "sprachen": [{"de": "Deutsch", "en": "German", "niveau_de": "Muttersprache", "niveau_en": "native"}]}


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Frischer Stand wie nach dem ersten Start: alles aus muster/."""
    monkeypatch.setattr(db, "ROOT", tmp_path)
    for name, pfad in (("DATEN", "daten"), ("STATIONEN", "daten/stationen"), ("PERSON", "daten/person.yaml"),
                       ("VORLAGE", "vorlage/vorlage.docx"), ("BEWERBUNGEN", "bewerbungen"), ("INTERVIEWS", "daten/interviews")):
        monkeypatch.setattr(db, name, tmp_path / pfad)
    db.einrichten()
    monkeypatch.setattr(einrichtung.llm, "claude_pfad", lambda: "/bin/claude")
    monkeypatch.setattr(einrichtung.pdf, "motor", lambda: "word")
    return TestClient(server.app)


def _punkte(client):
    return {p["id"]: p for p in client.get("/api/einrichtung").json()["punkte"]}


def _station(fakten: str = "[{id: a, text: Logos entworfen}]") -> None:
    (db.STATIONEN / "x.yaml").write_text(f"id: x\nkategorie: arbeit\ntitel: {{de: X}}\nfakten: {fakten}\n", encoding="utf-8")


def _bild(groesse=(800, 1000), art="PNG") -> bytes:
    b = io.BytesIO()
    Image.new("RGB", groesse, (200, 0, 0)).save(b, art)
    return b.getvalue()


def test_frischer_stand(client):
    r = client.get("/api/einrichtung").json()
    assert [p["id"] for p in r["punkte"]] == ["ki", "person", "stationen", "motivation", "suchprofil", "rundgang"]
    assert {p["id"] for p in r["punkte"] if p["erledigt"]} == {"ki"}
    assert r["bereit"] is False and r["fertig"] is False
    p = client.get("/api/einrichtung/person").json()
    assert p["name"] == "" and p["sprachen"] == [] and p["motivation"] == []


def test_alte_platzhalter_zaehlen_nicht_als_angabe(client):
    db.PERSON.write_text("name: Max Mustermann\nemail: max.mustermann@example.com\n", encoding="utf-8")
    assert not _punkte(client)["person"]["erledigt"]
    assert client.get("/api/einrichtung/person").json()["name"] == ""


def test_echter_max_mustermann(client):
    client.put("/api/einrichtung/person", json={**DATEN, "name": "Max Mustermann"})
    assert _punkte(client)["person"]["erledigt"]
    assert client.get("/api/einrichtung/person").json()["name"] == "Max Mustermann"


def test_pdf_steht_nur_da_wenn_es_fehlt(client, monkeypatch):
    monkeypatch.setattr(einrichtung.pdf, "motor", lambda: None)
    assert not _punkte(client)["pdf"]["erledigt"]


def test_codex_allein_reicht(client, monkeypatch):
    monkeypatch.setattr(einrichtung.llm, "claude_pfad", lambda: None)
    monkeypatch.setattr(einrichtung.llm_codex, "_befehl", lambda wahl: "/bin/codex")
    assert _punkte(client)["ki"]["erledigt"]


def test_stammdaten_speichern_laesst_den_rest_stehen(client):
    db.PERSON.write_text(db.PERSON.read_text(encoding="utf-8").replace("kenntnisse: []", "kenntnisse:\n  - name: Figma"), encoding="utf-8")
    r = client.put("/api/einrichtung/person", json=DATEN)
    assert r.status_code == 200 and _punkte(client)["person"]["erledigt"]
    text = db.PERSON.read_text(encoding="utf-8")
    p = yaml.safe_load(text)
    assert p["name"] == "Mia Beispiel" and p["linkedin"] == "linkedin.com/in/mia" and p["kenntnisse"] == [{"name": "Figma"}]
    assert p["headlines"] == {"de": ["Designerin", "Illustratorin"], "en": ["Designer"]} and p["ort"]["en"] == "Cologne, Germany"
    assert "# Kenntnis-Inventar" in text
    assert client.get("/api/einrichtung/person").json()["beruf_de"] == "Designerin, Illustratorin"


def test_ort_wird_uebersetzt(client):
    client.put("/api/einrichtung/person", json={**DATEN, "ort_en": ""})
    assert db.person()["ort"]["en"] == "Cologne, Germany"


@pytest.mark.parametrize("feld,wert,meldung", [("name", "Mia", "Vor- und Nachnamen"), ("name", "", "Vor- und Nachnamen"),
                                               ("email", "mia@", "E-Mail-Adresse")])
def test_falsche_stammdaten(client, feld, wert, meldung):
    vorher = db.PERSON.read_text(encoding="utf-8")
    r = client.put("/api/einrichtung/person", json={**DATEN, feld: wert})
    assert r.status_code == 400 and meldung in r.json()["detail"]
    assert db.PERSON.read_text(encoding="utf-8") == vorher


def test_foto(client):
    assert client.get("/api/einrichtung/foto").status_code == 404
    assert client.post("/api/einrichtung/foto", files={"datei": ("f.png", _bild((3000, 4000)))}).status_code == 200
    assert client.get("/api/einrichtung").json()["foto"]
    assert max(Image.open(db.DATEN / "foto.jpg").size) == einrichtung.FOTO_MAX_KANTE
    assert client.get("/api/einrichtung/foto").headers["content-type"] == "image/jpeg"
    erstes = (db.DATEN / "foto.jpg").read_bytes()
    client.post("/api/einrichtung/foto", files={"datei": ("f.jpg", _bild(art="JPEG"))})
    assert (db.DATEN / "foto.vorher.jpg").read_bytes() == erstes


@pytest.mark.parametrize("inhalt,meldung", [(b"kein bild", "nicht lesen"), (_bild((100, 100)), "zu klein")])
def test_foto_unbrauchbar(client, inhalt, meldung):
    r = client.post("/api/einrichtung/foto", files={"datei": ("f.png", inhalt)})
    assert r.status_code == 400 and meldung in r.json()["detail"] and not (db.DATEN / "foto.jpg").exists()


def test_motivation_behaelt_ids(client):
    r = client.put("/api/einrichtung/motivation", json={"motivation": [{"id": "gruenden", "text": "Selbst  gründen."}, {"text": "Design"},
                                                                       {"text": " "}]})
    assert r.status_code == 200
    assert einrichtung.motivation() == [{"id": "gruenden", "text": "Selbst gründen."}, {"id": "punkt-1", "text": "Design"}]
    assert _punkte(client)["motivation"]["erledigt"]


def test_rundgang(client):
    client.put("/api/einrichtung/rundgang")
    assert _punkte(client)["rundgang"]["erledigt"]


def test_rundgang_faellt_weg_wenn_es_schon_bewerbungen_gibt(client):
    (db.BEWERBUNGEN / "2026-01-01_x").mkdir(parents=True)
    (db.BEWERBUNGEN / "2026-01-01_x" / "meta.json").write_text("{}", encoding="utf-8")
    assert _punkte(client)["rundgang"]["erledigt"]


def test_fortschritt_der_interviews(client, monkeypatch):
    stand = lambda: client.get("/api/einrichtung").json()["fortschritt"]  # noqa: E731
    assert stand() == {"stationen": 0, "motivation": 0, "suchprofil": 0}
    iv = [{"modus": "entdecken", "fortschritt": 30, "vorschlag": False}, {"modus": "station", "fortschritt": 70, "vorschlag": False}]
    monkeypatch.setattr(einrichtung.interview, "liste", lambda: iv)
    assert stand()["stationen"] == 30
    iv[0]["vorschlag"] = True
    assert stand()["stationen"] == 90
    _station()
    assert stand()["stationen"] == 100


def test_schon_eine_station_ohne_fakten_reicht(client):
    _station("[]")
    assert _punkte(client)["stationen"]["erledigt"]


def test_ohne_einrichtung_keine_bewerbung(client, monkeypatch):
    monkeypatch.setattr(server, "_job", lambda *a: "j1")
    neu = lambda: client.post("/api/bewerbungen", json={"url": "https://example.org/1"})  # noqa: E731
    for r in (neu(), client.post("/api/warteschlange/start", json={}), client.post("/api/suche/treffer/bewerbung", json={"id": "x"})):
        assert r.status_code == 409 and "deine Stammdaten und mindestens eine Station" in r.json()["detail"]
    client.put("/api/einrichtung/person", json=DATEN)
    assert "Stammdaten" not in neu().json()["detail"]
    _station()
    assert neu().json() == {"job": "j1"}


def test_eigene_vorlage_mit_festem_kontakt(client):
    """Wer den Kontakt fest in der Vorlage hat, muss ihn nicht noch einmal eintragen."""
    from docx import Document
    doc = Document()
    doc.add_paragraph("{{HEADLINE}} mia@example.org")
    doc.save(db.VORLAGE)
    db.PERSON.write_text("name: Mia Beispiel\n", encoding="utf-8")
    p = _punkte(client)
    assert p["person"]["erledigt"]


def test_fertig_wenn_alles_da_ist(client, monkeypatch):
    client.put("/api/einrichtung/person", json=DATEN)
    _station()
    client.put("/api/einrichtung/motivation", json={"motivation": [{"text": "Design"}]})
    client.put("/api/einrichtung/rundgang")
    assert not client.get("/api/einrichtung").json()["fertig"]
    monkeypatch.setattr(einrichtung.suchprofil, "profil", lambda: {"hart": {}})
    r = client.get("/api/einrichtung").json()
    assert r["bereit"] and r["fertig"] and r["stationen"] == 1
