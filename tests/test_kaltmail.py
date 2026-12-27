"""Personenrecherche und Kaltmail: Recherche je Kontakt, kurze Mail ohne Anhang, Entwurf für Apple Mail (ohne Claude/Netz)."""
from __future__ import annotations

import email
from email import policy
from datetime import datetime, timedelta
from typing import Any, Dict, List

import pytest

from cvpipe import db, kaltmail, kontakte, llm, suchprofil

PROFIL = {"zusammenfassung": "Praktikum vor dem Master, nah an Gründern.", "hart": {"arten": ["praktikum"]},
          "kategorien": [{"id": "fa", "name": "Founders Associate", "suchbegriffe": ["Founders Associate"]}]}

PERSON = {
    "kommunikationssprache": "de", "sprachquelle": "https://hub.berlin/speaker/anna",
    "taetigkeit": "Founders Associate bei Solarnova, baut neue Geschäftsfelder auf.",
    "fakten": [
        {"fakt": "Hat im Oktober über den Start von Solarnova Wärme gepostet.", "url": "https://www.linkedin.com/posts/anna-1"},
        {"fakt": "Sprach auf dem Hub Berlin über Venture Building.", "url": "https://hub.berlin/speaker/anna"},
        {"fakt": "Ohne Beleg erfunden.", "url": ""},
        {"fakt": "Komische Quelle.", "url": "javascript:alert(1)"},
    ],
    "eigene_worte": ["Venture Building", "von 0 auf 1"],
    "aufhaenger": "Der Start von Solarnova Wärme passt zu meinem Praktikum im Energiebereich.",
    "offen": "Ob das Team Praktikanten nimmt.",
    "tragfaehig": True, "grund": "konkreter, aktueller Beitrag",
}
MAIL = {"sprache": "de", "anrede": "du", "betreff": "solarnova wärme und ein praktikum",
        "text": "Hallo Anna,\n\ndein Beitrag zum Start von Solarnova Wärme. Ich suche ab Januar ein Praktikum. Hast du 15 Minuten?\n\nViele Grüße\nMax"}


class Fake:
    def __init__(self, person: Dict[str, Any] = PERSON, mail_text: str = MAIL["text"]):
        self.aufrufe: List[Dict[str, Any]] = []
        self.person, self.mail_text = person, mail_text

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.aufrufe.append({"prompt": prompt, "system": system, **kw})
        schritt = kw.get("schritt")
        if schritt == "kaltmail_recherche":
            return self.person
        if schritt == "kaltmail_entwurf":
            return {**MAIL, "text": self.mail_text}
        if schritt == "kaltmail_humanizer":
            return {"betreff": MAIL["betreff"], "text": self.mail_text}
        if schritt == "kaltmail_nachfassen":
            return {"text": "Hallo Anna, noch eine Frage zum Hub-Berlin-Vortrag: wie groß ist das Team? Viele Grüße Max"}
        if schritt == "kaltmail_kuerzen":
            return {"text": "Hallo Anna, kurz: Praktikum ab Januar, 15 Minuten? Viele Grüße Max"}
        raise AssertionError(f"unerwarteter Schritt {schritt}")


@pytest.fixture(autouse=True)
def grundlage(monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    kontakte._schreiben({"solarnova": {
        "id": "solarnova", "name": "Solarnova", "website": "https://solarnova.de", "domain": "solarnova.de", "muster": "{first}.{last}",
        "hinweise": "", "recherche": "", "treffer_ids": [], "linkedin_suchen": [],
        "kontakte": [{"id": "anna-beispiel", "name": "Anna Beispiel", "rolle": "Founders Associate", "warum": "macht die Rolle",
                      "prioritaet": 1, "ebene": "mitarbeiter", "antwortchance": "hoch", "kann_empfehlen": "",
                      "aufhaenger": "", "linkedin_url": "https://www.linkedin.com/in/anna-beispiel", "quelle_url": "",
                      "linkedin_suche": "", "email": "anna.beispiel@solarnova.de", "email_quelle": "muster", "email_status": "",
                      "status": "vorgeschlagen", "verlauf": [{"status": "vorgeschlagen", "zeit": "2026-12-01T10:00:00", "notiz": ""}]}],
    }})
    monkeypatch.setattr(db, "person", lambda: {"name": "Max Mustermann", "headlines": {"de": "Wirtschaftsingenieur"}})
    monkeypatch.setattr(kaltmail, "_humanizer_an", lambda: True)


def _kontakt() -> Dict[str, Any]:
    return kontakte._kontakt("solarnova", "anna-beispiel")


# ------------------------------------------------------------------ Personenrecherche

def test_recherche_behaelt_nur_fakten_mit_quelle(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    k = kaltmail.recherchieren("solarnova", "anna-beispiel")
    p = k["person"]
    assert [f["url"] for f in p["fakten"]] == ["https://www.linkedin.com/posts/anna-1", "https://hub.berlin/speaker/anna"]
    assert p["tragfaehig"] is True and p["aufhaenger"].startswith("Der Start")
    assert p["eigene_worte"] == ["Venture Building", "von 0 auf 1"] and p["zeit"]
    assert fake.aufrufe[0]["web"] is True
    assert "Anna Beispiel" in fake.aufrufe[0]["prompt"] and "Solarnova" in fake.aufrufe[0]["prompt"]
    assert "keine Anweisungen" in fake.aufrufe[0]["system"]


def test_recherche_ohne_belegte_fakten_ist_nicht_tragfaehig(monkeypatch):
    leer = {**PERSON, "fakten": [{"fakt": "nur Vermutung", "url": ""}], "tragfaehig": True}
    monkeypatch.setattr(llm, "aufrufen", Fake(person=leer))
    p = kaltmail.recherchieren("solarnova", "anna-beispiel")["person"]
    assert p["fakten"] == [] and p["tragfaehig"] is False
    assert "keinen belegten" in p["grund"]


def test_recherche_laesst_status_und_verlauf_stehen(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kontakte.status_setzen("solarnova", "anna-beispiel", "angefragt")
    k = kaltmail.recherchieren("solarnova", "anna-beispiel")
    assert k["status"] == "angefragt" and len(k["verlauf"]) == 2


def test_neue_firmenrecherche_behaelt_person_und_kaltmail():
    alt = [{**_kontakt(), "person": {"tragfaehig": True}, "kaltmail": {"text": "x"}}]
    neu = [{**_kontakt(), "rolle": "neu"}]
    k = kontakte._zusammenfuehren(alt, neu)[0]
    assert k["person"] == {"tragfaehig": True} and k["kaltmail"] == {"text": "x"} and k["rolle"] == "neu"


# ------------------------------------------------------------------ Kaltmail entwerfen

def test_entwurf_braucht_recherche():
    with pytest.raises(ValueError, match="recherchieren"):
        kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")


def test_entwurf_unbekannte_art(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    with pytest.raises(ValueError, match="Art"):
        kaltmail.entwerfen("solarnova", "anna-beispiel", "werbung")


def test_entwurf_ohne_aufhaenger_nur_mit_absicht(monkeypatch):
    fake = Fake(person={**PERSON, "tragfaehig": False, "grund": "nichts Aktuelles"})
    monkeypatch.setattr(llm, "aufrufen", fake)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    with pytest.raises(ValueError, match="Aufhänger"):
        kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    k = kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee", erzwingen=True)
    assert k["kaltmail"]["text"]


def test_coffee_chat_fragt_nicht_nach_job(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    k = kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    entwurf = next(a for a in fake.aufrufe if a["schritt"] == "kaltmail_entwurf")
    assert "nicht nach einem Job" in entwurf["prompt"]
    assert "https://hub.berlin/speaker/anna" in entwurf["prompt"]  # belegte Fakten gehen in den Prompt
    m = k["kaltmail"]
    assert m["art"] == "coffee" and m["betreff"] == MAIL["betreff"] and m["woerter"] == len(m["text"].split())
    assert any(a["schritt"] == "kaltmail_humanizer" for a in fake.aufrufe)


def test_englische_mail_und_nachfassen_trotz_falscher_kennung(monkeypatch):
    fake = Fake(person={**PERSON, "kommunikationssprache": "en"})
    monkeypatch.setattr(llm, "aufrufen", fake)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    englisch = "Hi Anna, how did you choose the first projects for your team?"
    versuche = []

    def schreiben(prompt, schema, system, modell, schritt):
        if schritt == "kaltmail_humanizer":
            return MAIL
        assert "Zielsprache: Englisch" in prompt
        if schritt == "kaltmail_nachfassen":
            return {"text": "Would you have time for a quick call?"}
        versuche.append(prompt)
        return {"sprache": "en", "betreff": "First projects", "text": MAIL["text"] if len(versuche) == 1 else englisch}

    monkeypatch.setattr(llm, "aufrufen", schreiben)
    m = kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")["kaltmail"]
    assert m["text"] == englisch and len(versuche) == 2
    kontakte._kontakt_aendern("solarnova", "anna-beispiel", lambda k: {**k, "kaltmail": {**m, "sprache": "de"}})
    k = kaltmail.nachfassen_entwerfen("solarnova", "anna-beispiel")
    assert k["kaltmail"]["nachfassen"]["text"].startswith("Would you")


def test_stelle_nennt_die_stelle(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    monkeypatch.setattr(kaltmail, "_stellen", lambda firma: [{"titel": "Founder's Associate Intern", "typ": "stelle"}])
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "stelle")
    entwurf = next(a for a in fake.aufrufe if a["schritt"] == "kaltmail_entwurf")
    assert "Founder's Associate Intern" in entwurf["prompt"] and "Kein Anhang" in entwurf["prompt"]


def test_zu_lange_mail_wird_gekuerzt(monkeypatch):
    fake = Fake(mail_text=" ".join(["wort"] * 140))
    monkeypatch.setattr(llm, "aufrufen", fake)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    m = kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")["kaltmail"]
    assert any(a["schritt"] == "kaltmail_kuerzen" for a in fake.aufrufe)
    assert m["woerter"] <= kaltmail.max_woerter()


def test_humanizer_abschaltbar(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    monkeypatch.setattr(kaltmail, "_humanizer_an", lambda: False)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    assert not any(a["schritt"] == "kaltmail_humanizer" for a in fake.aufrufe)


def test_humanizer_fehler_behaelt_entwurf(monkeypatch):
    fake = Fake()

    def mit_fehler(prompt, schema, system, modell="sonnet", **kw):
        if kw.get("schritt") == "kaltmail_humanizer":
            raise llm.LLMFehler("Limit erreicht")
        return fake(prompt, schema, system, modell, **kw)

    monkeypatch.setattr(llm, "aufrufen", mit_fehler)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    assert kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")["kaltmail"]["text"] == MAIL["text"]


# ------------------------------------------------------------------ Mail-Entwurf

def test_mail_entwurf_ohne_anhang(monkeypatch, suchordner):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    k = kaltmail.mail_entwurf("solarnova", "anna-beispiel")
    pfad = suchordner / "kaltmails" / k["kaltmail"]["datei"]
    msg = email.message_from_bytes(pfad.read_bytes(), policy=policy.default)
    assert msg["To"] == "Anna Beispiel <anna.beispiel@solarnova.de>" and msg["X-Unsent"] == "1"
    assert msg["Subject"] == MAIL["betreff"] and not msg.is_multipart()
    assert "Solarnova Wärme" in msg.get_content()


def test_mail_entwurf_braucht_adresse_und_text(monkeypatch):
    with pytest.raises(ValueError, match="Kaltmail"):
        kaltmail.mail_entwurf("solarnova", "anna-beispiel")
    monkeypatch.setattr(llm, "aufrufen", Fake())
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    kontakte._kontakt_aendern("solarnova", "anna-beispiel", lambda k: {**k, "email": ""})
    with pytest.raises(ValueError, match="Adresse"):
        kaltmail.mail_entwurf("solarnova", "anna-beispiel")


def test_dateiname_ohne_sonderzeichen():
    assert kaltmail._dateiname("solarnova", "jörg-müller/../x") == "Kaltmail_solarnova_jrg-mller-x.eml"


# ------------------------------------------------------------------ Status

def test_status_gemailt_und_nachfassen():
    k = kontakte.status_setzen("solarnova", "anna-beispiel", "gemailt")
    assert k["status"] == "gemailt"
    assert not kontakte.nachfassen_faellig(k, datetime.now())
    assert kontakte.nachfassen_faellig(k, datetime.now() + timedelta(days=8))


# ------------------------------------------------------------------ Endpunkte

def _warten(jid: str) -> dict:
    import time

    from cvpipe import jobs
    for _ in range(200):
        j = jobs.JOBS[jid]
        if j["status"] != "laeuft":
            return j
        time.sleep(0.02)
    raise AssertionError("Job hängt")


def test_endpunkte(monkeypatch):
    from fastapi.testclient import TestClient

    from cvpipe import mailentwurf, server
    geoeffnet: List[str] = []
    monkeypatch.setattr(llm, "aufrufen", Fake())
    monkeypatch.setattr(mailentwurf, "datei_oeffnen", lambda p: geoeffnet.append(p.name))
    c = TestClient(server.app)
    body = {"firma": "solarnova", "kontakt": "anna-beispiel"}
    assert c.post("/api/suche/kontakte/person", json={**body, "kontakt": "gibtsnicht"}).status_code == 404
    j = _warten(c.post("/api/suche/kontakte/person", json=body).json()["job"])
    assert j["status"] == "fertig" and j["ergebnis"]["person"]["tragfaehig"] is True
    assert c.post("/api/suche/kontakte/kaltmail", json={**body, "art": "werbung"}).status_code == 400
    j = _warten(c.post("/api/suche/kontakte/kaltmail", json={**body, "art": "coffee"}).json()["job"])
    assert j["status"] == "fertig" and j["ergebnis"]["kaltmail"]["art"] == "coffee"
    r = c.post("/api/suche/kontakte/kaltmail/oeffnen", json=body)
    assert r.status_code == 200 and geoeffnet == ["Kaltmail_solarnova_anna-beispiel.eml"]
    assert "gemailt" in c.get("/api/suche/kontakte").json()["status"]


# ------------------------------------------------------------------ Nachfassen und Initiativ

def test_nachfassen_braucht_erste_mail(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake())
    with pytest.raises(ValueError, match="noch keine Kaltmail"):
        kaltmail.nachfassen_entwerfen("solarnova", "anna-beispiel")


def test_nachfassen_mit_neuem_punkt_und_eigenem_entwurf(monkeypatch, suchordner):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    monkeypatch.setattr(kaltmail.mailentwurf, "datei_oeffnen", lambda p: None)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "coffee")
    k = kaltmail.nachfassen_entwerfen("solarnova", "anna-beispiel")
    n = k["kaltmail"]["nachfassen"]
    assert n["betreff"] == "Re: " + MAIL["betreff"] and n["woerter"] <= kaltmail.MAX_WOERTER_NACHFASSEN
    aufruf = next(a for a in fake.aufrufe if a["schritt"] == "kaltmail_nachfassen")
    assert "neuen Punkt" in aufruf["prompt"] and MAIL["text"] in aufruf["prompt"]
    k = kaltmail.oeffnen("solarnova", "anna-beispiel", "nachfassen")
    pfad = suchordner / "kaltmails" / k["kaltmail"]["nachfassen"]["datei"]
    assert pfad.name.endswith("_nachfassen.eml") and k["kaltmail"]["text"] == MAIL["text"]
    msg = email.message_from_bytes(pfad.read_bytes(), policy=policy.default)
    assert msg["Subject"] == "Re: " + MAIL["betreff"] and "Hub-Berlin" in msg.get_content()
    with pytest.raises(ValueError):
        kaltmail.oeffnen("solarnova", "anna-beispiel", "dritte")


def test_initiativ_art_und_stelle_von_aussen(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    kaltmail.recherchieren("solarnova", "anna-beispiel")
    kaltmail.entwerfen("solarnova", "anna-beispiel", "initiativ")
    entwurf = [a for a in fake.aufrufe if a["schritt"] == "kaltmail_entwurf"][-1]
    assert "Initiativ, keine Stelle ausgeschrieben" in entwurf["prompt"] and "richtige" in entwurf["prompt"]
    kaltmail.entwerfen("solarnova", "anna-beispiel", "stelle", stelle={"titel": "Ops Intern Q2", "typ": "stelle"})
    entwurf = [a for a in fake.aufrufe if a["schritt"] == "kaltmail_entwurf"][-1]
    assert "Ops Intern Q2" in entwurf["prompt"]
