"""LinkedIn-Wochenlimit: Schalter für eine Woche, und der Ablauf bewirbt ohne zu warten."""
from __future__ import annotations

from datetime import timedelta

import pytest

from cvpipe import ablauf, emaildienst, kontakte, linkedin_limit, mailweg

from test_ablauf import C, JETZT, PERSON_OK, arten, eintrag, firma, iso, k


def test_schalter_pausiert_eine_woche():
    s = linkedin_limit.schalten(True, JETZT)
    assert s["pause"] and s["frei_ab"] == (JETZT + timedelta(days=7)).isoformat(timespec="minutes")
    assert linkedin_limit.pausiert(JETZT + timedelta(days=6)) and not linkedin_limit.pausiert(JETZT + timedelta(days=8))
    assert not linkedin_limit.schalten(False, JETZT)["pause"]


def test_pause_bewirbt_sofort_ohne_neue_einladungen():
    pause = {**C, "linkedin_pause": True}
    r = ablauf.schritte(eintrag("kontakt_zuerst"), None, None, JETZT, pause)
    assert arten(r) == ["kontakte_finden", "bewerbung_erstellen"]  # Personen für die Kaltmail, Bewerbung sofort
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", person=PERSON_OK)), None, JETZT, pause)
    assert arten(r) == ["bewerbung_erstellen"]
    # schon vernetzt und fällig: Nachfassen läuft weiter
    r = ablauf.schritte(eintrag("parallel"), firma(k("anna", "vernetzt", tage=8, person=PERSON_OK)), None, JETZT, pause)
    assert "linkedin_vernetzen" not in arten(r) and "bewerbung_erstellen" in arten(r)


# ------------------------------------------------------------------ Mail-Weg statt LinkedIn

PAUSE = {**C, "linkedin_pause": True, "hunter": True}


def _f(*ks, **extra):
    return {**firma(*ks), "domain": "acme.de", **extra}


def test_mailweg_sucht_adresse_ueber_hunter():
    r = ablauf.schritte(eintrag(), _f(k("anna", person=PERSON_OK)), None, JETZT, PAUSE)
    assert arten(r)[0] == "email_finden" and r["schritte"][0]["kontakt"] == "anna"


def test_mailweg_naechste_person_dann_ersatz():
    nicht = k("anna", person=PERSON_OK)
    nicht["hunter_gesucht"] = iso(0)
    r = ablauf.schritte(eintrag(), _f(nicht, k("bob", prio=2)), None, JETZT, PAUSE)
    assert r["schritte"][0]["art"] == "email_finden" and r["schritte"][0]["kontakt"] == "bob"
    r = ablauf.schritte(eintrag(), _f(nicht), None, JETZT, PAUSE)
    assert arten(r)[0] == "ersatz_finden"
    r = ablauf.schritte(eintrag(), _f(nicht, hunter_ersatz=iso(0)), None, JETZT, PAUSE)
    assert arten(r) == ["bewerbung_erstellen"]


def test_mailweg_kaltmail_erst_nach_bewerbung_dann_abschicken():
    anna = {**k("anna", person=PERSON_OK), "email_quelle": "dienst"}
    r = ablauf.schritte(eintrag(), _f(anna), None, JETZT, PAUSE)
    assert "kaltmail_entwerfen" not in arten(r) and "bewerbung_erstellen" in arten(r)
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), _f(anna), {"status": "entwurf"}, JETZT, PAUSE)
    assert arten(r)[0] == "kaltmail_entwerfen"
    fertig = {**anna, "kaltmail": {"text": "x", "datei": "Kaltmail_acme_anna.eml"}}
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), _f(fertig), {"status": "entwurf"}, JETZT, PAUSE)
    assert arten(r)[0] == "kaltmail_schicken" and not r["schritte"][0]["auto"]


def test_mailweg_ohne_hunter_nimmt_musteradresse():
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), _f(k("anna", person=PERSON_OK)), {"status": "entwurf"}, JETZT,
                        {**PAUSE, "hunter": False})
    assert arten(r)[0] == "kaltmail_entwerfen"


def test_mailweg_nicht_bei_initiativ_oder_schon_kontaktiert():
    r = ablauf.schritte(eintrag("initiativ"), _f(k("anna", person=PERSON_OK)), None, JETZT, PAUSE)
    assert arten(r) == ["bewerbung_erstellen"]
    r = ablauf.schritte(eintrag(), _f(k("anna", "angefragt", tage=1), k("bob")), None, JETZT, PAUSE)
    assert not {"email_finden", "kaltmail_entwerfen", "linkedin_vernetzen"} & set(arten(r))


def test_ersatz_waehlt_aehnliche_rolle():
    personen = [
        {"value": "info@acme.de", "type": "generic", "first_name": "", "last_name": ""},
        {"value": "c.sales@acme.de", "type": "personal", "first_name": "Carl", "last_name": "Sales", "position": "Sales Manager",
         "department": "sales", "seniority": "senior", "confidence": 99},
        {"value": "d.rob@acme.de", "type": "personal", "first_name": "Dora", "last_name": "Rob", "position": "Head of Robotics Engineering",
         "department": "engineering", "seniority": "executive", "confidence": 80},
        {"value": "a@firma.de", "type": "personal", "first_name": "Anna", "last_name": "X", "position": "Robotics Engineer"},
    ]
    wahl = mailweg.ersatz_waehlen(personen, [{**k("anna"), "rolle": "Robotics Engineering Lead"}])
    assert wahl["value"] == "d.rob@acme.de"


def test_email_finden_und_hunter_leer(monkeypatch):
    gespeichert = {}
    monkeypatch.setattr(kontakte, "laden", lambda: {"acme": _f(k("anna"))})
    monkeypatch.setattr(kontakte, "_kontakt", lambda fid, kid: k("anna"))
    monkeypatch.setattr(kontakte, "_kontakt_aendern", lambda fid, kid, f: gespeichert.update(f(k("anna"))) or gespeichert)
    monkeypatch.setattr(emaildienst, "finden", lambda d, n: {"email": "anna.x@acme.de", "score": 91})
    r = mailweg.email_finden("acme", "anna")
    assert r["email"] == "anna.x@acme.de" and r["email_quelle"] == "dienst" and r["hunter_gesucht"]

    def leer(d, n):
        raise ValueError("Hunter: Kontingent oder Limit erreicht. Nächsten Monat geht es weiter.")
    monkeypatch.setattr(emaildienst, "finden", leer)
    monkeypatch.setattr(emaildienst, "schluessel", lambda: "x")
    with pytest.raises(ValueError):
        mailweg.email_finden("acme", "anna")
    assert not mailweg.bereit()


def test_mailweg_testliste():
    r = ablauf.schritte(eintrag(), _f(k("anna", person=PERSON_OK)), None, JETZT, {**PAUSE, "mail_nur": ["andere"]})
    assert "email_finden" not in arten(r)
    r = ablauf.schritte(eintrag(), _f(k("anna", person=PERSON_OK)), None, JETZT, {**PAUSE, "mail_nur": ["acme"]})
    assert arten(r)[0] == "email_finden"


def test_neu_geschrieben_behaelt_lebenslauf(monkeypatch):
    from cvpipe import kaltmail
    alt = {**k("anna", person=PERSON_OK), "email_quelle": "dienst",
           "kaltmail": {"text": "alt", "datei": "x.eml", "lebenslauf": "b1"}}
    speicher = {"k": alt}
    monkeypatch.setattr(kaltmail, "_firma", lambda fid: _f(alt))
    monkeypatch.setattr(kontakte, "_kontakt", lambda fid, kid: speicher["k"])
    monkeypatch.setattr(kontakte, "_kontakt_aendern", lambda fid, kid, f: speicher.update(k=f(speicher["k"])) or speicher["k"])
    monkeypatch.setattr(kontakte, "aktueller_ablauf", lambda fid: {"bewerbung_id": "b1"})
    monkeypatch.setattr(kontakte, "stelle_im_ablauf", lambda e: {"titel": "Intern", "typ": "stelle"})
    monkeypatch.setattr(kaltmail.firmenprofile, "finden", lambda n: {})
    gesehen = {}
    def schreiben(prompt, *a, **kw):
        gesehen["prompt"] = prompt
        return {"betreff": "Hallo", "text": "Hi Anna, kurz.", "anrede": "du"}
    monkeypatch.setattr(kaltmail.kontaktsprache, "schreiben", schreiben)
    monkeypatch.setattr(kaltmail, "_humanisieren", lambda b, t, m, fp: {"betreff": b, "text": t})
    monkeypatch.setattr(kaltmail, "_kuerzen", lambda t, m, fp, s: t)
    monkeypatch.setattr(kaltmail, "_anhang", lambda bid: None)
    k_neu = kaltmail.entwerfen("acme", "anna", "stelle", erzwingen=True)
    assert k_neu["kaltmail"]["lebenslauf"] == "b1" and k_neu["kaltmail"]["datei"] and "hängt als PDF an" in gesehen["prompt"]


@pytest.mark.parametrize("ort, url, sprache", [
    ("Palo Alto, USA", "https://www.1x.tech", "en"), ("München", "https://www.agile-robots.com", "de"),
    ("Hanoi", "https://vinmotion.net", "en"), ("", "https://www.robco.de/", "de"), ("Zürich", "https://anybotics.com", "en"),
])
def test_initiativ_sprache_nach_sitz(monkeypatch, ort, url, sprache):
    from cvpipe import firmenprofile, initiativ
    monkeypatch.setattr(firmenprofile, "finden", lambda n: {"ort": ort})
    assert initiativ.sprache({"firma": "X", "url": url}) == sprache


def test_mail_entwurf_als_neue_nachricht(monkeypatch, tmp_path):
    from cvpipe import mailentwurf
    p = tmp_path / "m.eml"
    p.write_bytes(mailentwurf.eml_bauen({"name": "Anna X", "email": "anna@acme.de"}, "Betreff", "Hallo Anna", None))
    aufrufe = []
    monkeypatch.setattr(mailentwurf.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(mailentwurf.subprocess, "run", lambda cmd, **kw: aufrufe.append(cmd))
    mailentwurf.datei_oeffnen(p)
    assert aufrufe[0][0] == "osascript" and aufrufe[0][3:] == ["anna@acme.de", "Anna X", "Betreff", "Hallo Anna\n", ""]
