"""Initiativbewerbungen aus der Warteschlange: Zeilen erkennen, Bewerbungsweg (Formular oder Mail), Empfänger wählen,
Mail-Entwurf als .eml mit Bewerbungsmappe. Kein Netz, kein Claude."""
from __future__ import annotations

import json
from email import policy
from email.parser import BytesParser

import pytest

from cvpipe import (ablauf, anschreiben, firmen, firmenprofile, initiativ, initiativ_ablauf, kontakte, llm, mailentwurf, pipeline,
                    stelle, suchprofil, treffer, warteschlange)

PROFIL = {
    "zusammenfassung": "Max schließt den Bachelor ab. Er startet am 1. Oktober 2027 den Master. Er sucht Startups.",
    "hart": {"start_fruehestens": "2027-01", "dauer_monate": 3, "umfang": "vollzeit", "arten": ["praktikum"]},
    "kategorien": [{"id": "fa", "name": "Founders Associate", "suchbegriffe": ["Founders Associate"]}],
}


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(db_mod(), "BEWERBUNGEN", tmp_path / "bewerbungen")
    monkeypatch.setattr(db_mod(), "ROOT", tmp_path)
    (tmp_path / "bewerbungen").mkdir()
    return tmp_path


def db_mod():
    from cvpipe import db
    return db


# ------------------------------------------------------------------ Warteschlange

def test_initiativ_zeilen_werden_erkannt(ordner):
    r = warteschlange.hinzufuegen("initiativ: Nordbot https://www.nordbot.ai # verfügbar ab Februar 2027 für 6 Monate\n"
                                  "Initiativ https://beispielbot.ai/\nhttps://jobs.ashbyhq.com/x/1")
    assert r["neu"] == 3
    e = warteschlange.laden()["eintraege"]
    assert (e[0]["art"], e[0]["firma"], e[0]["url"]) == ("initiativ", "Nordbot", "https://www.nordbot.ai")
    assert (e[1]["art"], e[1]["firma"]) == ("initiativ", "Beispielbot")
    assert e[2]["art"] == "stelle"


def test_abarbeiten_schickt_initiativ_in_eigenen_ablauf(ordner, monkeypatch):
    monkeypatch.setattr("cvpipe.ablauf.ablauf_aus_warteschlange", lambda: False)  # alter Weg: sofort Bewerbung und Mail
    warteschlange.hinzufuegen("initiativ: Nordbot https://www.nordbot.ai # verfügbar ab Februar 2027 für 6 Monate")
    gesehen = []

    def ablauf(name, website, fp, verfuegbarkeit=""):
        gesehen.append((name, website, verfuegbarkeit))
        o = ordner / "bewerbungen" / "2026-12-14_1000_Nordbot_Initiativ"
        o.mkdir()
        (o / "meta.json").write_text(json.dumps({"id": o.name, "firma": "Nordbot", "rolle": "Initiativ"}), encoding="utf-8")
        return o.name, "Mail-Entwurf an Ana (Talent) liegt bereit."
    monkeypatch.setattr(initiativ_ablauf, "ablauf", ablauf)
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", lambda *a, **k: pytest.fail("kein Stellen-Ablauf"))
    assert warteschlange.abarbeiten()["fertig"] == 1
    assert gesehen == [("Nordbot", "https://www.nordbot.ai", "ab Februar 2027 für 6 Monate")]
    e = warteschlange.laden()["eintraege"][0]
    assert e["status"] == "fertig" and "Mail-Entwurf" in e["hinweis"]


# ------------------------------------------------------------------ Bausteine

def test_formular_aus_stellen():
    stellen = [{"titel": "Robotics Engineer", "url": "https://a/1"}, {"titel": "General Interest", "url": "https://a/2"}]
    assert initiativ_ablauf.formular_aus_stellen(stellen) == "https://a/2"
    assert initiativ_ablauf.formular_aus_stellen(stellen[:1]) == ""


def test_empfaenger_talent_vor_ceo_vor_werkstudent():
    ks = [{"id": "ceo", "name": "C", "rolle": "CEO", "ebene": "fuehrung", "email": "c@x.ai", "email_quelle": "oeffentlich", "prioritaet": 3},
          {"id": "ws", "name": "W", "rolle": "Working Student", "ebene": "werkstudent", "email": "w@x.ai", "email_quelle": "muster", "prioritaet": 1},
          {"id": "tl", "name": "T", "rolle": "Head of Talent", "ebene": "leitung", "email": "t@x.ai", "email_quelle": "muster", "prioritaet": 2},
          {"id": "ohne", "name": "O", "rolle": "Recruiter", "ebene": "mitarbeiter", "email": "", "prioritaet": 1}]
    assert initiativ_ablauf.empfaenger_waehlen(ks)["id"] == "tl"
    assert initiativ_ablauf.empfaenger_waehlen(ks[:2])["id"] == "ceo"  # Bewerbung lieber an die Führung als an Werkstudenten
    assert initiativ_ablauf.empfaenger_waehlen([ks[3]]) is None


def test_name_aus_url():
    assert initiativ_ablauf.name_aus_url("https://www.muster-robotik.de/jobs") == "Muster Robotik"


def test_bewerbungstext_nutzt_eigene_verfuegbarkeit():
    suchprofil.profil_speichern(PROFIL)
    t = {"firma": "Nordbot", "url": "https://nordbot.ai", "kurztext": "Daten für Robotik."}
    text = initiativ.bewerbungstext(t, verfuegbarkeit="ab Februar 2027 für 6 Monate")
    assert "ab Februar 2027 für 6 Monate" in text and "Er sucht Startups" in text
    assert "1. Oktober 2027" not in text and "2027-01" not in text
    ohne = initiativ.bewerbungstext(t)
    assert "1. Oktober 2027" not in ohne and "2027-01" in ohne  # Zeitraum weiter aus den harten Kriterien


# ------------------------------------------------------------------ Mail-Entwurf

def test_eml_ist_entwurf_mit_anhang(tmp_path):
    pdf = tmp_path / "Application_MaxMustermann_Nordbot.pdf"
    pdf.write_bytes(b"%PDF-1.4 test")
    roh = mailentwurf.eml_bauen({"name": "Ana Silva", "email": "ana@nordbot.ai"}, "Internship application", "Hi Ana,\n\nÜber mich …", pdf)
    msg = BytesParser(policy=policy.default).parsebytes(roh)
    assert msg["To"] == "Ana Silva <ana@nordbot.ai>" and msg["Subject"] == "Internship application" and msg["X-Unsent"] == "1"
    teile = list(msg.iter_attachments())
    assert [t.get_filename() for t in teile] == [pdf.name] and teile[0].get_content() == b"%PDF-1.4 test"
    assert "Über mich" in msg.get_body(("plain",)).get_content()
    ohne = BytesParser(policy=policy.default).parsebytes(mailentwurf.eml_bauen({}, "B", "T", pdf))
    assert ohne["To"] is None


def _bewerbung_mit_anschreiben(ordner):
    o = ordner / "bewerbungen" / "2026-12-14_1000_Nordbot_Initiativ"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": o.name, "firma": "Nordbot", "rolle": "Initiativ", "sprache": "en",
                                             "anschreiben_version": 1, "anlagen": ["zeugnis"]}), encoding="utf-8")
    (o / "anschreiben_v1.json").write_text(json.dumps({"email": {"betreff": "Internship Nordbot", "text": "Hi Ana"}}), encoding="utf-8")
    return o


def test_mail_entwurf_baut_mappe_und_merkt_empfaenger(ordner, monkeypatch):
    o = _bewerbung_mit_anschreiben(ordner)
    gesehen = []

    def mappe(bid, anlagen, *a, **k):
        gesehen.append(anlagen)
        m = pipeline.meta(bid)
        m["anlagen_auswahl_manuell"] = True
        pipeline._meta_speichern(o, m)
        (o / "Application_X_Nordbot.pdf").write_bytes(b"%PDF")
        return {"datei": "Application_X_Nordbot.pdf", "groesse": 4, "fehlend": []}
    monkeypatch.setattr(anschreiben, "mappe_erstellen", mappe)
    r = mailentwurf.erstellen(o.name, an={"name": "Ana", "email": "ana@nordbot.ai", "quelle": "muster", "rolle": "Talent"})
    assert gesehen == [["zeugnis"]] and (o / r["datei"]).exists()
    m = pipeline.meta(o.name)
    assert m["mail"]["an"]["email"] == "ana@nordbot.ai" and not m.get("anlagen_auswahl_manuell")
    # neu bauen ohne Angabe: Empfänger bleibt
    r2 = mailentwurf.erstellen(o.name)
    msg = BytesParser(policy=policy.default).parsebytes((o / r2["datei"]).read_bytes())
    assert msg["To"] == "Ana <ana@nordbot.ai>"


def test_mail_entwurf_ohne_anschreiben(ordner):
    o = ordner / "bewerbungen" / "b"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": "b", "firma": "X"}), encoding="utf-8")
    with pytest.raises(ValueError):
        mailentwurf.erstellen("b")


# ------------------------------------------------------------------ Ablauf

def _fakes(monkeypatch, ordner, formular=""):
    aufrufe = {}
    monkeypatch.setattr(stelle, "laden", lambda url: {"text": "Nordbot builds data for robots. " * 20})
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: {"firmen": [{"nr": 1, "kurz": "Daten für Robotik.", "ort": "Kiel",
                                                                      "phase": "Series B", "themen": ["Robotik"]}]})
    monkeypatch.setattr(initiativ_ablauf, "_karriere", lambda name, website, fp: {"id": "nordbot", "ats": "ashby", "kennung": "nordbot.ai"})
    monkeypatch.setattr(initiativ_ablauf, "_stellen", lambda merk: [{"titel": "General Application", "url": formular}] if formular else [])

    def recherche(name, fp, treffer_id=None):
        aufrufe["recherche"] = treffer_id
        firma = {"id": "nordbot", "name": name, "kontakte": [{"id": "ana", "name": "Ana", "rolle": "Talent Partner", "ebene": "mitarbeiter",
                                                            "email": "ana@nordbot.ai", "email_quelle": "muster", "prioritaet": 1,
                                                            "status": "vorgeschlagen", "verlauf": []}]}
        kontakte._schreiben({"nordbot": firma})
        return firma
    monkeypatch.setattr(kontakte, "recherchieren", recherche)

    def bewerbung(url="", text="", fp=None, anschreiben="auto", verfuegbarkeit="", lead=None, sprache="auto"):
        aufrufe["bewerbung"] = {"url": url, "text": text, "anschreiben": anschreiben, "verfuegbarkeit": verfuegbarkeit, "lead": lead}
        o = ordner / "bewerbungen" / "2026-12-14_1000_Nordbot_Initiativ"
        o.mkdir(exist_ok=True)
        (o / "meta.json").write_text(json.dumps({"id": o.name, "firma": "Nordbot", "rolle": "Initiativ"}), encoding="utf-8")
        return o.name
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    def mail(bid, fp=None, an=None):
        aufrufe["mail"] = an
        return {"datei": "Mail.eml"}
    monkeypatch.setattr(mailentwurf, "erstellen", mail)
    return aufrufe


def test_ablauf_mit_mail(ordner, monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    aufrufe = _fakes(monkeypatch, ordner)
    bid, hinweis = initiativ_ablauf.ablauf("Nordbot", "https://www.nordbot.ai", lambda _: None, "ab Februar 2027 für 6 Monate")
    b = aufrufe["bewerbung"]
    assert b["anschreiben"] == "immer" and b["verfuegbarkeit"] == "ab Februar 2027 für 6 Monate"
    assert b["lead"]["art"] == "initiativ" and "Ana" in b["lead"]["details"]
    assert "Daten für Robotik" in b["text"] and "ab Februar 2027 für 6 Monate" in b["text"]
    assert aufrufe["mail"]["email"] == "ana@nordbot.ai"
    assert "Ana" in hinweis and "vermutet" in hinweis
    t = next(x for x in treffer.liste() if x["firma"] == "Nordbot")
    assert t["typ"] == "firma" and t["bewerbung"] == bid and aufrufe["recherche"] == t["id"]
    assert firmenprofile.finden("Nordbot")["ort"] == "Kiel"
    # zweiter Lauf: Treffer, Steckbrief und Kontakte werden wiederverwendet, keine neue Recherche
    aufrufe.clear()
    monkeypatch.setattr(llm, "aufrufen", lambda *a, **k: pytest.fail("kein zweiter Steckbrief"))
    initiativ_ablauf.ablauf("Nordbot", "https://www.nordbot.ai", lambda _: None)
    assert "recherche" not in aufrufe and len([x for x in treffer.liste() if x["firma"] == "Nordbot"]) == 1


def test_ablauf_mit_formular_ohne_mail(ordner, monkeypatch):
    aufrufe = _fakes(monkeypatch, ordner, formular="https://jobs.ashbyhq.com/nordbot.ai/gen")
    bid, hinweis = initiativ_ablauf.ablauf("Nordbot", "https://www.nordbot.ai", lambda _: None)
    assert "recherche" not in aufrufe and "mail" not in aufrufe
    assert "https://jobs.ashbyhq.com/nordbot.ai/gen" in hinweis
    assert pipeline.meta(bid)["formular"] == "https://jobs.ashbyhq.com/nordbot.ai/gen"


def test_ablauf_ohne_empfaenger_baut_entwurf_ohne_adresse(ordner, monkeypatch):
    aufrufe = _fakes(monkeypatch, ordner)
    monkeypatch.setattr(kontakte, "recherchieren", lambda name, fp, treffer_id=None: {"id": "nordbot", "kontakte": []})
    _, hinweis = initiativ_ablauf.ablauf("Nordbot", "https://www.nordbot.ai", lambda _: None)
    assert aufrufe["bewerbung"]["lead"]["details"] == "" and "Empfänger" in hinweis


def test_kontakt_laesst_schon_angeschriebene_aus(monkeypatch):
    from cvpipe import kontakte
    ks = [{"id": "anna", "name": "Anna", "rolle": "Talent Partner", "email": "a@x.de", "email_quelle": "oeffentlich"},
          {"id": "ben", "name": "Ben", "rolle": "Teamlead", "ebene": "teamlead", "email": "b@x.de", "email_quelle": "muster"}]
    kontakte._schreiben({"acme": {"id": "acme", "name": "ACME", "kontakte": ks}})
    monkeypatch.setattr(kontakte, "recherchieren", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("keine neue Recherche")))
    assert initiativ_ablauf._kontakt("ACME", "t1", lambda _: None)[1]["id"] == "anna"
    assert initiativ_ablauf._kontakt("ACME", "t1", lambda _: None, ("anna",))[1]["id"] == "ben"


def test_abarbeiten_initiativ_kommt_in_den_ablauf(ordner, monkeypatch):
    warteschlange.hinzufuegen("initiativ: Nordbot https://www.nordbot.ai # verfügbar ab Februar 2027 für 6 Monate")
    monkeypatch.setattr(initiativ_ablauf, "_steckbrief", lambda name, website, fp: {"kurz": "Robotik"})
    monkeypatch.setattr(initiativ_ablauf, "_karriere", lambda name, website, fp: {})
    monkeypatch.setattr(initiativ_ablauf, "ablauf", lambda *a, **k: pytest.fail("Bewerbung erst nach der Frist"))
    assert warteschlange.abarbeiten()["fertig"] == 1
    e = warteschlange.laden()["eintraege"][0]
    assert e["status"] == "fertig" and not e["bewerbung"] and "Reiter Heute" in e["hinweis"]
    a = ablauf.laden()["firmen"]["nordbot"]
    assert a["weg"] == "initiativ" and a["treffer_id"] and a["verfuegbarkeit"] == "ab Februar 2027 für 6 Monate"
