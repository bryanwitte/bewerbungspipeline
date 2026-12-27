"""Endpunkte der Stellensuche über den TestClient (ohne Claude, in einem temporären suche/-Ordner)."""
from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from cvpipe import jobs, llm, server

PROFIL_YAML = """zusammenfassung: Test
hart:
  start_fruehestens: 2027-01
  umfang: vollzeit
  arten: [praktikum]
kategorien:
- name: Founders Associate
  suchbegriffe: [Founders Associate]
"""




@pytest.fixture
def client():
    return TestClient(server.app)


def _warten(jid: str) -> dict:
    for _ in range(100):
        j = jobs.JOBS[jid]
        if j["status"] != "laeuft":
            return j
        time.sleep(0.02)
    raise AssertionError("Job hängt")


def test_profil_leer(client):
    r = client.get("/api/suche/profil").json()
    assert r == {"profil": None, "yaml": "", "fehler": None}


def test_profil_speichern_und_fehler(client):
    r = client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    assert r.status_code == 200
    assert r.json()["profil"]["kategorien"][0]["id"] == "founders-associate"
    r = client.put("/api/suche/profil", json={"text": "hart:\n  umfang: halbtags\n"})
    assert r.status_code == 400 and "umfang" in r.json()["detail"]


def test_kaputtes_profil_wird_trotzdem_angezeigt(client, tmp_path):
    (tmp_path / "suche").mkdir()
    (tmp_path / "suche" / "profil.yaml").write_text("hart: [kaputt", encoding="utf-8")
    r = client.get("/api/suche/profil").json()
    assert r["profil"] is None and r["fehler"] and r["yaml"] == "hart: [kaputt"


def test_interview_ablauf(client, monkeypatch):
    antworten = [
        {"frage": "Wo?", "art": "basis", "thema": "ort", "begruendung": "", "fortschritt": 30, "fertig": False},
        {"zusammenfassung": "Praktikum", "hart": {"umfang": "vollzeit"}, "weich": [], "kategorien": [{"name": "VC"}],
         "rueckfragen": []},
    ]
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: antworten.pop(0))
    assert client.post("/api/suche/interview/auswerten").status_code == 400
    assert client.post("/api/suche/interview/antwort", json={"antwort": " "}).status_code == 400
    jid = client.post("/api/suche/interview/antwort", json={"antwort": "Praktikum ab Januar"}).json()["job"]
    assert _warten(jid)["status"] == "fertig"
    assert client.get("/api/suche/interview").json()["verlauf"][-1]["frage"] == "Wo?"
    jid = client.post("/api/suche/interview/auswerten").json()["job"]
    assert _warten(jid)["status"] == "fertig"
    r = client.post("/api/suche/interview/uebernehmen").json()
    assert r["profil"]["kategorien"][0]["id"] == "vc"
    assert client.post("/api/suche/interview/neu").json()["id"] is None


def test_statische_scripte(client):
    r = client.get("/static/suche.js")
    assert r.status_code == 200 and "viewSuche" in r.text
    assert client.get("/static/index.html").status_code == 404
    assert client.get("/static/..%2Fserver.py").status_code == 404


def test_suchlauf_treffer_und_status(client, monkeypatch):
    from cvpipe import quellen, treffer
    client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    monkeypatch.setattr(treffer, "_cfg", lambda: {"quellen": ["arbeitnow"], "max_alter_tage": 9999})
    monkeypatch.setattr(quellen, "arbeitnow", lambda cfg: [quellen.neu_treffer(
        quelle="arbeitnow", extern_id="a1", titel="Founders Associate", firma="ACME", url="https://a/1")])
    assert client.post("/api/suche/lauf", json={"kategorie": "gibt-es-nicht"}).status_code == 400
    jid = client.post("/api/suche/lauf", json={"kategorie": "founders-associate"}).json()["job"]
    assert _warten(jid)["status"] == "fertig"
    r = client.get("/api/suche/treffer", params={"kategorie": "founders-associate"}).json()
    assert [t["id"] for t in r["treffer"]] == ["arbeitnow:a1"] and r["laeufe"][0]["neu"] == 1
    assert client.put("/api/suche/treffer/status", json={"id": "arbeitnow:a1", "status": "gemerkt"}).json()["status"] == "gemerkt"
    assert client.put("/api/suche/treffer/status", json={"id": "x", "status": "gemerkt"}).status_code == 404
    assert client.put("/api/suche/treffer/status", json={"id": "arbeitnow:a1", "status": "x"}).status_code == 400


def test_firmen_endpunkte(client):
    r = client.post("/api/suche/firmen", json={"name": "ACME", "url": "https://jobs.lever.co/acme"})
    assert r.status_code == 200 and r.json()["ats"] == "lever"
    assert client.post("/api/suche/firmen", json={"name": "ACME", "url": "https://jobs.lever.co/acme"}).status_code == 400
    assert [f["id"] for f in client.get("/api/suche/firmen").json()] == ["acme"]
    assert client.delete("/api/suche/firmen/acme").json() == {"ok": True}
    assert client.delete("/api/suche/firmen/acme").status_code == 404


def test_bewerten_und_urteil_endpunkte(client, monkeypatch):
    from cvpipe import quellen, treffer
    client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "quellen": ["arbeitnow"], "max_alter_tage": 9999})
    monkeypatch.setattr(quellen, "arbeitnow", lambda cfg: [quellen.neu_treffer(
        quelle="arbeitnow", extern_id="a1", titel="Founders Associate", firma="ACME", url="https://a/1")])
    _warten(client.post("/api/suche/lauf", json={"kategorie": "founders-associate"}).json()["job"])
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: {"bewertungen": [
        {"nr": 1, "passung": 88, "begruendung": "Passt.", "bereich": "Founders Office", "firmentyp": "startup", "zeitraum": "passt"}]})
    assert client.post("/api/suche/bewerten", json={"kategorie": "nix"}).status_code == 400
    j = _warten(client.post("/api/suche/bewerten", json={"kategorie": "founders-associate"}).json()["job"])
    assert j["ergebnis"] == {"bewertet": 1, "offen": 0}
    t = client.get("/api/suche/treffer").json()["treffer"][0]
    assert t["bewertung"]["passung"] == 88
    r = client.put("/api/suche/treffer/urteil", json={"id": "arbeitnow:a1", "urteil": "dislike", "grund": "Sales"})
    assert r.json()["status"] == "ausgeblendet"
    assert client.put("/api/suche/treffer/urteil", json={"id": "x", "urteil": "like"}).status_code == 404
    assert client.post("/api/suche/treffer/bewerbung", json={"id": "x"}).status_code == 404


def test_geschmack_und_aehnliche_firmen_endpunkte(client, monkeypatch):
    from cvpipe import initiativ
    client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    r = client.get("/api/suche/geschmack").json()
    assert r == {"geschmack": None, "faellig": False, "urteile": 0}
    assert client.post("/api/suche/geschmack").status_code == 400
    assert client.post("/api/suche/initiativ", json={"kategorie": "nix"}).status_code == 400
    assert client.post("/api/suche/initiativ", json={"kategorie": "founders-associate", "treffer_id": "x"}).status_code == 404
    monkeypatch.setattr(initiativ, "suchen", lambda sid, fp, bid=None: {"neu_firmen": 1, "sid": sid})
    j = _warten(client.post("/api/suche/initiativ", json={"kategorie": "founders-associate"}).json()["job"])
    assert j["ergebnis"] == {"neu_firmen": 1, "sid": "founders-associate"}


def test_kontakte_endpunkte(client, monkeypatch):
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    assert client.get("/api/suche/kontakte").json()["firmen"] == []
    assert client.post("/api/suche/kontakte/recherche", json={"firma": " "}).status_code == 400
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: {"domain": "acme.de", "email_muster": "", "hinweise": "",
        "kontakte": [{"name": "Anna Beispiel", "rolle": "FA", "warum": "x", "prioritaet": 1, "linkedin_url": "",
                      "quelle_url": "https://acme.de/team", "email": "", "aufhaenger": ""}]})
    j = _warten(client.post("/api/suche/kontakte/recherche", json={"firma": "ACME"}).json()["job"])
    assert j["status"] == "fertig"
    f = client.get("/api/suche/kontakte").json()["firmen"][0]
    assert f["id"] == "acme" and f["kontakte"][0]["nachfassen"] is False
    body = {"firma": "acme", "kontakt": "anna-beispiel"}
    assert client.put("/api/suche/kontakte/status", json={**body, "status": "angefragt"}).json()["status"] == "angefragt"
    assert client.put("/api/suche/kontakte/status", json={**body, "status": "x"}).status_code == 400
    assert client.put("/api/suche/kontakte/status", json={"firma": "acme", "kontakt": "nix", "status": "angefragt"}).status_code == 404
    assert client.post("/api/suche/kontakte/email", json={**body, "aktion": "suchen"}).status_code == 400  # kein Schlüssel
    assert client.post("/api/suche/kontakte/email", json={**body, "aktion": "quatsch"}).status_code == 400
    assert client.get("/api/suche/hunter").json() == {"schluessel": False}
    assert client.put("/api/suche/hunter", json={"schluessel": "abc"}).json() == {"schluessel": True}
    assert client.put("/api/suche/hunter", json={"schluessel": "mit leerzeichen"}).status_code == 400
    assert "abc" not in str(client.get("/api/suche/kontakte").json())


def test_finden_endpunkt(client, monkeypatch):
    from cvpipe import bewertung
    client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    assert client.post("/api/suche/finden", json={"kategorie": "nix"}).status_code == 400
    monkeypatch.setattr(bewertung, "finden", lambda kid, fp, bewerten, firmen, wunsch, orte:
                        {"kid": kid, "bewerten": bewerten, "firmen": firmen, "wunsch": wunsch, "orte": orte})
    body = {"kategorie": "founders-associate", "bewerten": False, "firmen": True, "wunsch": "nur Seed", "orte": ["Aachen"]}
    j = _warten(client.post("/api/suche/finden", json=body).json()["job"])
    assert j["ergebnis"] == {"kid": "founders-associate", "bewerten": False, "firmen": True, "wunsch": "nur Seed", "orte": ["Aachen"]}
    assert client.post("/api/suche/finden", json={**body, "wunsch": "x" * 501}).status_code == 400


def test_firmensuche_und_initiativ_endpunkte(client, monkeypatch):
    from cvpipe import initiativ
    client.put("/api/suche/profil", json={"text": PROFIL_YAML})
    assert client.put("/api/suche/firmensuche", json={"name": "KI Aachen", "beschreibung": " "}).status_code == 400
    fs = client.put("/api/suche/firmensuche", json={"name": "KI Aachen", "beschreibung": "KI-Startups in Aachen"}).json()
    assert fs["id"] == "firmen-ki-aachen"
    assert client.post("/api/suche/initiativ", json={"kategorie": "nix"}).status_code == 400
    monkeypatch.setattr(initiativ, "suchen", lambda fsid, fp, bid=None: {"neu_firmen": 1, "fsid": fsid})
    j = _warten(client.post("/api/suche/initiativ", json={"kategorie": fs["id"]}).json()["job"])
    assert j["ergebnis"] == {"neu_firmen": 1, "fsid": "firmen-ki-aachen"}
    assert client.get("/api/suche/firmenprofile").json() == {"profile": {}, "fehlend": 0}
    assert client.get("/api/suche/bewerbung/gibt-es-nicht").status_code == 404
    assert client.get("/api/suche/kontakte").json()["notiz_max"] >= 100
