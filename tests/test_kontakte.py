"""Phase 5: Kontakte recherchieren, E-Mail-Muster und Hunter, Nachrichten, Status (ohne Claude/Netz)."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List

import httpx
import pytest

from cvpipe import bewertung, emaildienst, kontakte, kontaktsprache, llm, pipeline, quellen, suchprofil, treffer

PROFIL = {"zusammenfassung": "Praktikum vor dem Master, nah an Gründern.", "hart": {"arten": ["praktikum"]},
          "kategorien": [{"id": "fa", "name": "Founders Associate", "suchbegriffe": ["Founders Associate"]}]}

RECHERCHE = {
    "domain": "solarnova.de", "email_muster": "vorname.nachname@solarnova.de", "hinweise": "Kleines Venture-Team.",
    "kontakte": [
        {"kommunikationssprache": "de", "sprachquelle": "https://example.org/vortrag",
         "name": "Anna Beispiel", "rolle": "Founders Associate", "warum": "macht genau die Rolle", "prioritaet": 1,
         "linkedin_url": "https://www.linkedin.com/in/anna-beispiel", "quelle_url": "https://solarnova.de/team",
         "email": "", "aufhaenger": "Vortrag über Venture Building"},
        {"name": "Jörg Müller", "rolle": "Head of New Ventures", "warum": "leitet das Team", "prioritaet": 2,
         "linkedin_url": "", "quelle_url": "https://x.de/artikel", "email": "j.mueller@solarnova.de", "aufhaenger": ""},
        {"name": "", "rolle": "kaputt", "warum": "", "prioritaet": 3, "linkedin_url": "", "quelle_url": "", "email": "", "aufhaenger": ""},
    ],
}
NACHRICHTEN = {"sprache": "de", "anrede": "du", "notiz": "Hi Anna, dein Vortrag zu Venture Building hat mich neugierig gemacht. Ich würde mich gern vernetzen.",
               "nachfassen": "Hi Anna, kurze Erinnerung an meine Anfrage von letzter Woche.",
               "email_betreff": "Frage zu Venture Building bei Solarnova", "email_text": "Hallo Anna, ..."}


class Fake:
    def __init__(self, notiz_zu_lang: bool = False):
        self.aufrufe: List[Dict[str, Any]] = []
        self.notiz_zu_lang = notiz_zu_lang

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.aufrufe.append({"prompt": prompt, "system": system, **kw})
        felder = schema.get("properties", {})
        if "kontakte" in felder:
            return RECHERCHE
        if kw.get("schritt") == "kontakte_humanizer":
            return {**{k: NACHRICHTEN[k] for k in ("nachfassen", "email_betreff", "email_text")},
                    "notiz": ("x" * 360) if self.notiz_zu_lang else "Hi Anna, menschlicher formuliert."}
        if "notiz" in felder and len(felder) == 1:
            return {"notiz": "Hi Anna, kurze Frage zu Venture Building bei Solarnova. Lust, sich zu vernetzen?"}
        if "notiz" in felder:
            return {**NACHRICHTEN, "notiz": "x" * 360} if self.notiz_zu_lang else NACHRICHTEN
        raise AssertionError(f"unerwartetes Schema {list(felder)}")


@pytest.fixture(autouse=True)
def grundlage():
    suchprofil.profil_speichern(PROFIL)


def _treffer_anlegen() -> str:
    t = quellen.neu_treffer(quelle="ashby", extern_id="solarnova:1", titel="Founder's Associate Intern", firma="Solarnova",
                            url="https://jobs.ashbyhq.com/solarnova/1", ort="Berlin")
    treffer._schreiben({"treffer": {"k": {**t, "quellen": [{"quelle": "ashby", "id": t["id"], "url": t["url"]}],
                                          "kategorien": ["fa"], "status": "gemerkt", "gefunden": "", "gesehen": "",
                                          "bewertung": {"passung": 90, "bereich": "Venture Building", "firmentyp": "scaleup"}}},
                        "laeufe": []})
    return t["id"]


# ------------------------------------------------------------------ E-Mail-Muster

@pytest.mark.parametrize("email, name, muster", [
    ("max.mustermann@acme.de", "Max Mustermann", "{first}.{last}"),
    ("mmustermann@acme.de", "Max Mustermann", "{f}{last}"),
    ("max@acme.de", "Max Mustermann", "{first}"),
    ("m.mustermann@acme.de", "Max Mustermann", "{f}.{last}"),
    ("info@acme.de", "Max Mustermann", ""),
])
def test_muster_ableiten(email, name, muster):
    assert emaildienst.muster_ableiten(email, name) == muster


def test_email_bauen_mit_umlauten():
    assert emaildienst.email_bauen("{first}.{last}", "Jörg Müller-Lüdenscheidt", "solarnova.de") == "joerg.mueller-luedenscheidt@solarnova.de"
    assert emaildienst.email_bauen("{f}{last}", "Anna Beispiel", "x.de") == "abeispiel@x.de"
    assert emaildienst.email_bauen("", "Anna Beispiel", "x.de") == ""
    assert emaildienst.email_bauen("{first}.{last}", "Anna", "x.de") == ""  # ohne Nachname kein Raten


def test_muster_aus_text():
    assert emaildienst.muster_aus_text("vorname.nachname@solarnova.de") == "{first}.{last}"
    assert emaildienst.muster_aus_text("{first}{last}") == "{first}{last}"
    assert emaildienst.muster_aus_text("unklar") == ""


# ------------------------------------------------------------------ Recherche

def test_recherche_speichert_kontakte(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    tid = _treffer_anlegen()
    f = kontakte.recherchieren("Solarnova", treffer_id=tid)
    assert f["domain"] == "solarnova.de" and f["muster"] == "{first}.{last}" and f["muster_quelle"] == "recherche"
    k = {x["name"]: x for x in f["kontakte"]}
    assert set(k) == {"Anna Beispiel", "Jörg Müller"}
    assert k["Anna Beispiel"]["email"] == "anna.beispiel@solarnova.de" and k["Anna Beispiel"]["email_quelle"] == "muster"
    assert k["Jörg Müller"]["email"] == "j.mueller@solarnova.de" and k["Jörg Müller"]["email_quelle"] == "oeffentlich"
    assert "linkedin.com/search/results/people" in k["Jörg Müller"]["linkedin_suche"]
    assert k["Anna Beispiel"]["linkedin_url"] == "https://www.linkedin.com/in/anna-beispiel" and k["Jörg Müller"]["linkedin_url"] == ""
    assert k["Anna Beispiel"]["status"] == "vorgeschlagen"
    aufruf = fake.aufrufe[0]
    assert aufruf["web"] is True and aufruf["schritt"] == "kontakte_recherche"
    assert "Founder's Associate Intern" in aufruf["prompt"] and "Solarnova" in aufruf["prompt"]
    assert {"Founders Associate", "Chief of Staff", "Operations", "Werkstudenten"} <= {s["titel"].split(": ")[-1] for s in f["linkedin_suchen"]}


def test_unis_aus_ausbildung(monkeypatch):
    from cvpipe import db
    monkeypatch.setattr(db, "stationen", lambda nur_aktiv=False: {
        "bsc": {"kategorie": "ausbildung", "untertitel": {"de": "TU Musterstadt", "en": "TU Musterstadt University"}},
        "abi": {"kategorie": "ausbildung", "untertitel": {"de": "Gymnasium Musterstadt  |  Note: 2,0"}},
        "ex": {"kategorie": "ausbildung", "untertitel": {"de": "Example University, Osaka, Japan  |  Note: 2,0"}},
        "job": {"kategorie": "arbeit", "organisation": "Universität X"}})
    assert kontakte._unis() == ["TU Musterstadt", "Example University"]


def test_zweite_recherche_behaelt_status(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kontakte.recherchieren("Solarnova")
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    kontakte.status_setzen("solarnova", kid, "angefragt")
    kontakte.recherchieren("Solarnova")
    f = kontakte.laden()["solarnova"]
    assert len(f["kontakte"]) == 2 and next(k for k in f["kontakte"] if k["id"] == kid)["status"] == "angefragt"


# ------------------------------------------------------------------ Status

def test_status_und_nachfassen(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kontakte.recherchieren("Solarnova")
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    k = kontakte.status_setzen("solarnova", kid, "angefragt", "Notiz geschickt")
    assert k["verlauf"][-1]["status"] == "angefragt" and k["verlauf"][-1]["notiz"] == "Notiz geschickt"
    assert not kontakte.nachfassen_faellig(k, datetime.now())
    assert not kontakte.nachfassen_faellig(k, datetime.now() + timedelta(days=8))
    k = kontakte.status_setzen("solarnova", kid, "vernetzt")
    assert kontakte.nachfassen_faellig(k, datetime.now() + timedelta(days=8))
    k = kontakte.status_setzen("solarnova", kid, "geantwortet")
    assert not kontakte.nachfassen_faellig(k, datetime.now() + timedelta(days=30))
    with pytest.raises(ValueError):
        kontakte.status_setzen("solarnova", kid, "verliebt")
    with pytest.raises(KeyError):
        kontakte.status_setzen("solarnova", "niemand", "angefragt")


# ------------------------------------------------------------------ Nachrichten

def test_nachrichten(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    tid = _treffer_anlegen()
    kontakte.recherchieren("Solarnova", treffer_id=tid)
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    k = kontakte.nachrichten("solarnova", kid)
    assert k["nachrichten"]["notiz"] == "Hi Anna, menschlicher formuliert." and len(k["nachrichten"]["notiz"]) <= kontakte.NOTIZ_MAX
    entwurf, human = fake.aufrufe[-2], fake.aufrufe[-1]
    assert entwurf["schritt"] == "kontakte_nachricht" and not entwurf.get("web")
    assert "Vortrag über Venture Building" in entwurf["prompt"] and "Gedankenstriche" in entwurf["prompt"]
    assert "Kurz zu mir:" in entwurf["prompt"]  # steht als verbotene Floskel drin
    assert human["schritt"] == "kontakte_humanizer" and "Humanizer" in human["system"]


def test_humanizer_abschaltbar_und_fehlertolerant(monkeypatch):
    from cvpipe import db
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    kontakte.recherchieren("Solarnova")
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    cfg = db.config()
    monkeypatch.setattr(db, "config", lambda: {**cfg, "humanizer": {"kontakte": False}})
    k = kontakte.nachrichten("solarnova", kid)
    assert k["nachrichten"]["notiz"] == NACHRICHTEN["notiz"] and fake.aufrufe[-1]["schritt"] == "kontakte_nachricht"
    monkeypatch.setattr(db, "config", lambda: cfg)

    def kaputt(prompt, schema, system, modell="sonnet", **kw):
        if kw.get("schritt") == "kontakte_humanizer":
            raise llm.LLMFehler("Limit")
        return fake(prompt, schema, system, modell, **kw)
    monkeypatch.setattr(llm, "aufrufen", kaputt)
    assert kontakte.nachrichten("solarnova", kid)["nachrichten"]["notiz"] == NACHRICHTEN["notiz"]


def test_zu_lange_notiz_wird_gekuerzt(monkeypatch):
    fake = Fake(notiz_zu_lang=True)
    monkeypatch.setattr(llm, "aufrufen", fake)
    kontakte.recherchieren("Solarnova")
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    k = kontakte.nachrichten("solarnova", kid)
    assert len(k["nachrichten"]["notiz"]) <= kontakte.NOTIZ_MAX
    assert fake.aufrufe[-1]["schritt"] == "kontakte_kuerzen"


@pytest.mark.parametrize("kontakt,stelle,ziel", [
    ({"name": "Jörg Müller"}, {}, "en"),
    ({"kommunikationssprache": "de", "sprachquelle": ""}, {"sprache": "en"}, "en"),
    ({"person": {"kommunikationssprache": "de", "sprachquelle": "https://example.org/vortrag"}}, {"sprache": "en"}, "de"),
    ({"person": {"eigene_worte": ["We are building the next platform for entrepreneurs"]}}, {"sprache": "de"}, "en"),
    ({}, {"sprache": "de", "region": "usa"}, "en"),
    ({}, {"sprache": "de"}, "de"),
    ({}, {"sprache": "de", "typ": "firma"}, "en"),
])
def test_sprache_nach_beleg_oder_anzeige(kontakt, stelle, ziel):
    assert kontaktsprache.waehlen(kontakt, [stelle]) == ziel


def test_falsche_sprache_trotz_en_kennung_und_beim_humanisieren(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    k = kontakte.recherchieren("Solarnova")["kontakte"][1]
    aufrufe = []
    englisch = "Hi, how did you choose the first projects for your new team?"

    def schreiben(prompt, schema, system, modell, schritt):
        aufrufe.append(schritt)
        if schritt == "kontakte_humanizer":
            return {"notiz": "Hallo, ich suche ein Praktikum bei euch."}
        assert "Zielsprache: Englisch" in prompt
        assert schema["properties"]["sprache"]["enum"] == ["en"]
        assert "email_text" not in schema["properties"]
        return {"sprache": "en", "notiz": NACHRICHTEN["notiz"] if len(aufrufe) == 1 else englisch,
                "nachfassen": "Thanks for connecting!"}

    monkeypatch.setattr(llm, "aufrufen", schreiben)
    n = kontakte.nachrichten("solarnova", k["id"])["nachrichten"]
    assert n["notiz"] == englisch and n["sprache"] == "en"
    assert aufrufe == ["kontakte_nachricht", "kontakte_nachricht", "kontakte_humanizer"]


def test_zeichenlimit_wie_browser_und_entwurf_bleibt_bei_fehler(monkeypatch):
    assert kontakte.zeichen("x" * 299 + "🤖") == 301
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kid = kontakte.recherchieren("Solarnova")["kontakte"][0]["id"]
    vorher = kontakte.nachrichten("solarnova", kid)["nachrichten"]
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **kw: {"notiz": "x" * 299 + "🤖"})
    with pytest.raises(ValueError, match="höchstens"):
        kontakte.nachrichten("solarnova", kid)
    assert kontakte._kontakt("solarnova", kid)["nachrichten"] == vorher


def test_nach_annahme_fehlenden_folgetext_ergaenzen(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kid = kontakte.recherchieren("Solarnova")["kontakte"][0]["id"]
    n = {"notiz": "Hi Anna, how did you build the team?", "sprache": "en"}
    kontakte._kontakt_aendern("solarnova", kid, lambda k: {**k, "nachrichten": n, "status": "vernetzt"})

    def schreiben(prompt, *args, **kw):
        assert n["notiz"] in prompt and "Zielsprache: Englisch" in prompt
        return {"notiz": "Thanks for connecting! What helped your first interns get started?"}

    monkeypatch.setattr(llm, "aufrufen", schreiben)
    k = kontakte.nachrichten("solarnova", kid)
    assert k["nachrichten"]["notiz"] == n["notiz"] and k["nachrichten"]["nachfassen"].startswith("Thanks")
    assert k["status"] == "vernetzt"


# ------------------------------------------------------------------ Hunter

def _hunter(monkeypatch, antworten: Dict[str, Any]) -> List[httpx.Request]:
    gesehen: List[httpx.Request] = []

    def handler(r: httpx.Request) -> httpx.Response:
        gesehen.append(r)
        for pfad, (code, body) in antworten.items():
            if r.url.path.endswith(pfad):
                return httpx.Response(code, json=body)
        return httpx.Response(404, json={})
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return gesehen


def test_hunter_ohne_schluessel(monkeypatch):
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    assert emaildienst.schluessel() == ""
    with pytest.raises(ValueError, match="Schlüssel"):
        emaildienst.finden("solarnova.de", "Anna Beispiel")


def test_hunter_schluessel_speichern_und_nutzen(monkeypatch, suchordner):
    monkeypatch.delenv("HUNTER_API_KEY", raising=False)
    emaildienst.schluessel_setzen("  test-schluessel  ")
    assert emaildienst.schluessel() == "test-schluessel"
    assert oct((suchordner / "schluessel.yaml").stat().st_mode)[-3:] == "600"
    gesehen = _hunter(monkeypatch, {
        "/email-finder": (200, {"data": {"email": "anna.beispiel@solarnova.de", "score": 91}}),
        "/email-verifier": (200, {"data": {"status": "valid", "score": 95}}),
        "/domain-search": (200, {"data": {"pattern": "{first}.{last}", "emails": [{"value": "x@solarnova.de"}]}}),
        "/account": (200, {"data": {"plan_name": "Free", "requests": {"credits": {"used": 7, "available": 50}}}}),
    })
    assert emaildienst.finden("solarnova.de", "Anna Beispiel") == {"email": "anna.beispiel@solarnova.de", "score": 91}
    assert emaildienst.pruefen("anna.beispiel@solarnova.de") == {"status": "valid", "score": 95}
    assert emaildienst.domain_muster("solarnova.de") == "{first}.{last}"
    assert emaildienst.konto() == {"plan": "Free", "verbraucht": 7, "verfuegbar": 50}
    assert all("api_key" not in str(r.url) and r.headers["X-API-KEY"] == "test-schluessel" for r in gesehen)
    assert gesehen[0].url.params["first_name"] == "Anna" and gesehen[0].url.params["last_name"] == "Beispiel"


def test_hunter_ungueltiger_schluessel(monkeypatch):
    monkeypatch.setenv("HUNTER_API_KEY", "falsch")
    _hunter(monkeypatch, {"/email-finder": (401, {"errors": [{"details": "No user found"}]})})
    with pytest.raises(ValueError, match="ungültig"):
        emaildienst.finden("solarnova.de", "Anna Beispiel")


def test_kontakt_email_ueber_dienst(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kontakte.recherchieren("Solarnova")
    kid = next(k["id"] for k in kontakte.laden()["solarnova"]["kontakte"] if k["name"] == "Anna Beispiel")
    monkeypatch.setattr(emaildienst, "finden", lambda domain, name: {"email": "anna@solarnova.de", "score": 80})
    monkeypatch.setattr(emaildienst, "pruefen", lambda email: {"status": "valid", "score": 90})
    k = kontakte.email_suchen("solarnova", kid)
    assert k["email"] == "anna@solarnova.de" and k["email_quelle"] == "dienst"
    k = kontakte.email_pruefen("solarnova", kid)
    assert k["email_status"] == "valid" and k["email_quelle"] == "dienst_geprueft"


# ------------------------------------------------------------------ Lead in der Bewerbung

def test_bewerbung_mit_kontakt_als_lead(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    tid = _treffer_anlegen()
    kontakte.recherchieren("Solarnova", treffer_id=tid)
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    kontakte.status_setzen("solarnova", kid, "geantwortet", "Will mich weiterempfehlen")
    monkeypatch.setattr(quellen, "volltext", lambda t: "Text " * 100)
    gesehen = {}
    monkeypatch.setattr(pipeline, "neue_bewerbung", lambda url, text, sprache, fp, **kw: gesehen.update(kw) or "bid-1")
    assert bewertung.bewerbung_erstellen(tid, kontakt=("solarnova", kid)) == "bid-1"
    assert gesehen["lead"]["art"] == "kontakt_portal"
    assert "Anna Beispiel" in gesehen["lead"]["details"] and "Will mich weiterempfehlen" in gesehen["lead"]["details"]
    assert json.dumps(gesehen["lead"], ensure_ascii=False)


@pytest.mark.parametrize("ebene, chance, prio", [
    ("fuehrung", "hoch", 3), ("leitung", "mittel", 2), ("leitung", "niedrig", 3), ("teamlead", "mittel", 1),
    ("mitarbeiter", "hoch", 1), ("werkstudent", "hoch", 1), ("werkstudent", "mittel", 2), ("", "", 2),
])
def test_prioritaet_aus_ebene(ebene, chance, prio):
    assert kontakte.prioritaet(ebene, chance) == prio


def test_zweite_reihe_vor_der_fuehrung(monkeypatch):
    antwort = {"domain": "x.de", "email_muster": "", "hinweise": "", "kontakte": [
        {"name": "Chefin Gruenderin", "rolle": "CEO", "warum": "x", "ebene": "fuehrung", "antwortchance": "niedrig",
         "kann_empfehlen": "entscheidet", "linkedin_url": "", "quelle_url": "q", "email": "", "aufhaenger": ""},
        {"name": "Max Associate", "rolle": "Founders Associate", "warum": "x", "ebene": "mitarbeiter", "antwortchance": "hoch",
         "kann_empfehlen": "sitzt im Founders Office", "linkedin_url": "", "quelle_url": "q", "email": "", "aufhaenger": ""}]}
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: fake.aufrufe.append(a[0]) or antwort)
    f = kontakte.recherchieren("X")
    assert [k["name"] for k in f["kontakte"]] == ["Max Associate", "Chefin Gruenderin"]
    assert f["kontakte"][0]["prioritaet"] == 1 and f["kontakte"][1]["prioritaet"] == 3
    assert f["kontakte"][0]["kann_empfehlen"] == "sitzt im Founders Office"
    assert "zweite Reihe" in fake.aufrufe[0] and 'site:linkedin.com/in "X"' in fake.aufrufe[0]


def test_manuelle_adresse_bleibt_bei_neuer_recherche(monkeypatch):
    from fastapi.testclient import TestClient
    from cvpipe import server
    monkeypatch.setattr(llm, "aufrufen", Fake())
    firma = kontakte.recherchieren("Solarnova")
    payload = {"firma": firma["id"], "kontakt": firma["kontakte"][0]["id"]}
    c = TestClient(server.app)
    pfad = "/api/suche/kontakte/adresse"
    assert c.put(pfad, json={**payload, "email": "keine Mail"}).status_code == 400
    assert c.put(pfad, json={**payload, "email": "kontakt@example.org"}).status_code == 200
    kontakte.recherchieren("Solarnova")
    k = kontakte._kontakt(payload["firma"], payload["kontakt"])
    assert k["email"] == "kontakt@example.org" and k["email_quelle"] == "manuell"


def test_anderer_aufhaenger_kennt_verworfene_notizen(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    kontakte.recherchieren("Solarnova")
    kid = kontakte.laden()["solarnova"]["kontakte"][0]["id"]
    erste = kontakte.nachrichten("solarnova", kid)["nachrichten"]["notiz"]

    k = kontakte.nachrichten("solarnova", kid, anders=True)

    prompt = [a for a in fake.aufrufe if a["schritt"] == "kontakte_nachricht"][-1]["prompt"]
    assert "<verworfene_notizen>" in prompt and erste in prompt
    assert k["nachrichten"]["verworfen"] == [erste]
