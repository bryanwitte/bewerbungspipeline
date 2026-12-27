"""Punkte 2, 3 und 5: Firmensuche für Initiativbewerbungen, Firmenprofile, Kontaktschritte im Bewerbungsverlauf."""
from __future__ import annotations

import re
from typing import Any, Dict, List

import pytest

from cvpipe import bewertung, firmenprofile, initiativ, kontakte, llm, pipeline, quellen, suchprofil, treffer

PROFIL = {
    "zusammenfassung": "Praktikum vor dem Master.",
    "hart": {"start_fruehestens": "2027-01", "dauer_monate": 3, "umfang": "vollzeit", "arten": ["praktikum"]},
    "kategorien": [{"id": "fa", "name": "Founders Associate", "suchbegriffe": ["Founders Associate"]}],
    "firmensuchen": [{"name": "KI-Startups Aachen", "beschreibung": "KI- und Robotik-Startups in Aachen, Seed bis Series A"}],
}
ROBOWERK = {"name": "RoboWerk", "website": "https://robowerk.de", "kurz": "Baut KI für Roboter in der Fertigung.",
            "ort": "Aachen", "standorte": ["Berlin"], "gegruendet": "2023, Aachen", "themen": ["Robotik", "KI"],
            "phase": "Seed", "finanzierung": "2 Mio. Euro Seed", "mitarbeiter": "15", "firmentyp": "startup",
            "passung": 88, "warum": "Kleines Gründerteam aus der Uni."}


@pytest.fixture(autouse=True)
def profil(monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "paket_groesse": 25})


class Fake:
    def __init__(self, antworten: Dict[str, Any]):
        self.antworten = antworten
        self.aufrufe: List[Dict[str, Any]] = []

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.aufrufe.append({"prompt": prompt, **kw})
        return self.antworten[kw.get("schritt")](prompt) if callable(self.antworten[kw.get("schritt")]) else self.antworten[kw.get("schritt")]


# ------------------------------------------------------------------ Suchprofil

def test_firmensuchen_im_profil():
    p = suchprofil.profil()
    assert p["firmensuchen"][0]["id"] == "firmen-ki-startups-aachen" and p["firmensuchen"][0]["aktiv"] is True
    neu = suchprofil.firmensuche_setzen("VC-Portfolios", "Portfoliofirmen von Earlybird und Cherry")
    assert neu["id"] == "firmen-vc-portfolios" and len(suchprofil.profil()["firmensuchen"]) == 2
    geaendert = suchprofil.firmensuche_setzen("VC-Portfolios", "nur Berlin", neu["id"])
    assert geaendert["beschreibung"] == "nur Berlin" and len(suchprofil.profil()["firmensuchen"]) == 2
    assert suchprofil.suchrichtung(neu["id"])["art"] == "firmen" and suchprofil.suchrichtung("fa")["art"] == "stellen"
    with pytest.raises(ValueError):
        suchprofil.firmensuche_setzen("leer", " ")


# ------------------------------------------------------------------ Firmenprofile

def test_firmenprofile_rang_und_schluessel():
    firmenprofile.setzen("RoboWerk GmbH", {"kurz": "geraten"}, "modellwissen")
    firmenprofile.setzen("robowerk", ROBOWERK, "websuche")
    firmenprofile.setzen("RoboWerk", {"kurz": "schlechter"}, "bewertung")
    p = firmenprofile.finden("RoboWerk GmbH")
    assert p["kurz"] == ROBOWERK["kurz"] and p["quelle"] == "websuche" and p["themen"] == ["Robotik", "KI"]
    assert firmenprofile.setzen("Leer", {"kurz": ""}, "bewertung") is None


def test_firmeninfos_ergaenzen(monkeypatch):
    t = quellen.neu_treffer(quelle="x", extern_id="1", titel="Founders Associate", firma="Lio", url="u", kurztext="Lio baut KI-Agenten.")
    treffer.aufnehmen([t], "fa")
    assert [f["name"] for f in firmenprofile.fehlende()] == ["Lio"]
    fake = Fake({"suche_firmeninfo": {"firmen": [{"nr": 1, "kurz": "KI-Agenten für Logistik.", "ort": "München", "phase": "Seed", "themen": ["KI"]}]}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    assert firmenprofile.ergaenzen() == {"ergaenzt": 1, "offen": 0}
    assert "Lio baut KI-Agenten" in fake.aufrufe[0]["prompt"] and firmenprofile.finden("Lio")["quelle"] == "modellwissen"


def test_bewertung_speichert_firmenprofil(monkeypatch):
    t = quellen.neu_treffer(quelle="x", extern_id="1", titel="Founders Associate", firma="Lio", url="u")
    treffer.aufnehmen([t], "fa")

    def antwort(prompt):
        return {"bewertungen": [{"nr": 1, "passung": 70, "begruendung": "ok", "bereich": "x", "firmentyp": "startup",
                                 "zeitraum": "passt", "firma": {"kurz": "KI-Agenten.", "ort": "München", "phase": "Seed", "themen": []}}]}
    monkeypatch.setattr(llm, "aufrufen", Fake({"suche_bewertung": antwort}))
    bewertung.bewerten("fa")
    assert firmenprofile.finden("Lio")["ort"] == "München"


# ------------------------------------------------------------------ Firmensuche (Initiativ)

def test_initiativ_suche_legt_firmen_als_treffer_an(monkeypatch):
    fake = Fake({"suche_initiativ": {"firmen": [ROBOWERK, {**ROBOWERK, "name": ""}]}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    fsid = suchprofil.profil()["firmensuchen"][0]["id"]
    r = initiativ.suchen(fsid)
    assert r["neu_firmen"] == 1 and r["namen"] == ["RoboWerk"]
    t = treffer.liste(fsid)[0]
    assert t["typ"] == "firma" and t["firma"] == "RoboWerk" and t["status"] == "neu"
    assert t["bewertung"]["passung"] == 88 and t["bewertung"]["begruendung"].startswith("Kleines Gründerteam")
    assert firmenprofile.finden("RoboWerk")["finanzierung"] == "2 Mio. Euro Seed"
    aufruf = fake.aufrufe[0]
    assert aufruf["web"] is True and "Seed bis Series A" in aufruf["prompt"]
    assert initiativ.suchen(fsid)["neu_firmen"] == 0  # gleiche Firma nicht doppelt
    with pytest.raises(ValueError):
        initiativ.suchen("gibt-es-nicht")


def test_initiativbewerbung_ohne_anzeige(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake({"suche_initiativ": {"firmen": [ROBOWERK]}}))
    fsid = suchprofil.profil()["firmensuchen"][0]["id"]
    initiativ.suchen(fsid)
    tid = treffer.liste(fsid)[0]["id"]
    monkeypatch.setattr(quellen, "volltext", lambda t: (_ for _ in ()).throw(AssertionError("keine Anzeige laden")))
    gesehen: Dict[str, Any] = {}
    monkeypatch.setattr(pipeline, "neue_bewerbung", lambda url, text, sprache, fp, **kw: gesehen.update(text=text, **kw) or "bid-9")
    assert bewertung.bewerbung_erstellen(tid) == "bid-9"
    assert gesehen["lead"]["art"] == "initiativ" and "Initiativbewerbung bei RoboWerk" in gesehen["text"]
    assert "2 Mio. Euro Seed" in gesehen["text"] and "Founders Associate" in gesehen["text"] and gesehen["stil"]["typ"] == "startup"


# ------------------------------------------------------------------ Kontaktnachricht und Bewerbungsverlauf

def _kontakt_anlegen(monkeypatch, firma: str = "RoboWerk") -> None:
    monkeypatch.setattr(llm, "aufrufen", Fake({"kontakte_recherche": {"domain": "robowerk.de", "email_muster": "", "hinweise": "",
        "kontakte": [{"kommunikationssprache": "de", "sprachquelle": "https://robowerk.de/vortrag",
                      "name": "Anna Beispiel", "rolle": "COO", "warum": "x", "prioritaet": 1, "linkedin_url": "",
                      "quelle_url": "https://robowerk.de/team", "email": "", "aufhaenger": "Vortrag auf der Hannover Messe"}]}}))
    kontakte.recherchieren(firma)


def test_nachricht_hat_anliegen_und_grenze(monkeypatch):
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "notiz_max_zeichen": 280})
    _kontakt_anlegen(monkeypatch)
    fake = Fake({"kontakte_humanizer": lambda p: {"notiz": "Hi Anna, kurz und klar.", "nachfassen": "Hi", "email_betreff": "Praktikum ab Januar", "email_text": "Hallo"},
                 "kontakte_nachricht": {"sprache": "de", "anrede": "du", "notiz": "Hi Anna, kurz und klar.", "nachfassen": "Hi",
                                        "email_betreff": "Praktikum ab Januar", "email_text": "Hallo"}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    k = kontakte.nachrichten("robowerk", "anna-beispiel")
    p = fake.aufrufe[0]["prompt"]
    assert "Start 2027-01" in p and "3 Monate" in p and "warum gerade diese Person" in p and "anliegen_des_absenders" in p and "280 Zeichen" in p
    assert "Vortrag auf der Hannover Messe" in p
    assert k["nachrichten"]["nachfassen"] == "Hi" and kontakte.notiz_max() == 280


def test_kontaktschritt_landet_im_bewerbungsverlauf(monkeypatch):
    _kontakt_anlegen(monkeypatch)
    notizen: List[tuple] = []
    monkeypatch.setattr(pipeline, "liste", lambda: [{"id": "b1", "firma": "RoboWerk GmbH"}, {"id": "b2", "firma": "Andere"}])
    monkeypatch.setattr(pipeline, "verlauf_notiz", lambda bid, text: notizen.append((bid, text)))
    kontakte.status_setzen("robowerk", "anna-beispiel", "angefragt", "Notiz geschickt")
    assert notizen == [("b1", "Kontakt Anna Beispiel: Vernetzung angefragt (Notiz geschickt)")]


def test_fuer_bewerbung_sammelt_alles(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", Fake({"suche_initiativ": {"firmen": [ROBOWERK]}}))
    fsid = suchprofil.profil()["firmensuchen"][0]["id"]
    initiativ.suchen(fsid)
    tid = treffer.liste(fsid)[0]["id"]
    treffer.bewerbung_setzen(tid, "b1")
    _kontakt_anlegen(monkeypatch)
    monkeypatch.setattr(pipeline, "meta", lambda bid: {"id": bid, "firma": "RoboWerk GmbH"})
    r = kontakte.fuer_bewerbung("b1")
    assert r["firma"] == "RoboWerk" and r["stellen"][0]["id"] == tid
    assert r["firmenprofil"]["ort"] == "Aachen" and r["kontakte"]["kontakte"][0]["name"] == "Anna Beispiel"


def test_verlauf_notiz_aendert_status_nicht(tmp_path, monkeypatch):
    from cvpipe import db
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    (tmp_path / "b1").mkdir()
    (tmp_path / "b1" / "meta.json").write_text('{"id": "b1", "status": "abgeschickt", "status_verlauf": []}', encoding="utf-8")
    m = pipeline.verlauf_notiz("b1", "Kontakt Anna: vernetzt")
    assert m["status"] == "abgeschickt" and m["status_verlauf"][-1]["notiz"] == "Kontakt Anna: vernetzt"
    assert re.match(r"\d{4}-", m["status_verlauf"][-1]["zeit"])


def test_firmensuche_aus_suchrichtung_ohne_eingabe(monkeypatch):
    fake = Fake({"suche_initiativ": {"firmen": [ROBOWERK]}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    gemerkt = []
    from cvpipe import firmen
    monkeypatch.setattr(firmen, "hinzufuegen", lambda name, url, **kw: gemerkt.append((name, url, kw["kategorie"])) or {"ats": "ashby"})
    r = initiativ.suchen("fa")
    p = fake.aufrufe[0]["prompt"]
    assert "Initiativbewerbung für „Founders Associate“" in p and "Founders Associate" in p
    assert r["neu_firmen"] == 1 and r["mit_system"] == 1
    assert gemerkt == [("RoboWerk", "https://robowerk.de", "fa")]
    assert treffer.liste("fa")[0]["typ"] == "firma"


def test_aehnliche_firmen_nutzen_beispiel(monkeypatch):
    fake = Fake({"suche_initiativ": {"firmen": [ROBOWERK]}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    from cvpipe import firmen
    monkeypatch.setattr(firmen, "hinzufuegen", lambda name, url, **kw: {"ats": ""})
    initiativ.suchen("fa")
    tid = treffer.liste("fa")[0]["id"]
    initiativ.suchen("fa", beispiel_id=tid)
    p = fake.aufrufe[1]["prompt"]
    assert "ähnlich sind: RoboWerk" in p and "Robotik" in p


def test_firmensuche_mit_orten_und_wunsch(monkeypatch):
    berlin = {**ROBOWERK, "name": "BerlinBot", "ort": "Berlin", "standorte": []}
    fake = Fake({"suche_initiativ": {"firmen": [ROBOWERK, berlin]}})
    monkeypatch.setattr(llm, "aufrufen", fake)
    from cvpipe import firmen
    monkeypatch.setattr(firmen, "hinzufuegen", lambda name, url, **kw: {"ats": ""})
    r = initiativ.suchen("fa", wunsch="nur Hardware-Startups", orte=["Aachen"])
    p = fake.aufrufe[0]["prompt"]
    assert "Nur Firmen mit Sitz oder Standort in: Aachen." in p and "nur Hardware-Startups" in p and "Orte: Aachen" in p
    assert r["namen"] == ["RoboWerk"] and r["aussortiert_ort"] == 1
