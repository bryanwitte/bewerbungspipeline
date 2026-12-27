"""Formulare vorausfüllen: reine Hilfen ohne Browser, dazu ein echter Durchlauf in Chromium (headless) an einer
Beispielseite. Abgeschickt wird nichts."""
from __future__ import annotations

import pytest

from cvpipe import formular, formular_js


def test_ziel_und_formularadresse():
    assert formular.ziel_url({"formular": "", "quelle": "https://a.io/job"}) == "https://a.io/job"
    assert formular.ziel_url({"formular": "https://f.io/x", "quelle": "https://a.io"}) == "https://f.io/x"
    assert formular.ziel_url({"quelle": "kein link"}) == ""
    assert formular.formular_adresse("https://jobs.ashbyhq.com/firma/123?src=li") == "https://jobs.ashbyhq.com/firma/123/application"
    assert formular.formular_adresse("https://jobs.ashbyhq.com/firma/123/application") == "https://jobs.ashbyhq.com/firma/123/application"
    assert formular.formular_adresse("https://jobs.lever.co/firma/abc") == "https://jobs.lever.co/firma/abc/apply"
    assert formular.formular_adresse("https://ats.rippling.com/de-DE/firma/jobs/x1") == "https://ats.rippling.com/de-DE/firma/jobs/x1/apply"
    assert formular.formular_adresse("https://firma.jobs.personio.de/job/1") == "https://firma.jobs.personio.de/job/1"


def test_passende_option():
    opt = ["Germany", "United States", "Prefer not to say"]
    assert formular.passende_option("germany", opt) == "Germany"
    assert formular.passende_option("I prefer not to say", opt) == "Prefer not to say"
    assert formular.passende_option("United Stats", opt) == "United States"
    assert formular.passende_option("Mars", opt) is None
    assert formular.passende_option("", opt) is None


def test_zuordnung_prueft_ids_dateien_und_pflicht():
    felder = [{"id": "f0", "art": "text", "label": "Name", "pflicht": True},
              {"id": "f1", "art": "datei", "label": "CV", "pflicht": True},
              {"id": "f2", "art": "datei", "label": "Cover letter", "pflicht": False},
              {"id": "f3", "art": "langtext", "label": "Why us", "pflicht": True, "max": 10},
              {"id": "f4", "art": "text", "label": "Salary", "pflicht": True}]
    antwort = [{"id": "f0", "wert": "Max", "sicher": True}, {"id": "f1", "wert": "", "datei": "lebenslauf", "sicher": True},
               {"id": "f2", "wert": "", "datei": "anschreiben", "sicher": True},
               {"id": "f3", "wert": "Weil ihr super seid", "sicher": True}, {"id": "zz", "wert": "x", "sicher": True}]
    werte = {w["id"]: w for w in formular.zuordnung(antwort, felder, {"lebenslauf": formular.Path("cv.pdf")})}
    assert set(werte) == {"f0", "f1", "f3", "f4"}  # kein Anschreiben vorhanden, unbekannte ID weg
    assert werte["f3"]["wert"] == "Weil ihr s"  # Zeichenlimit
    assert werte["f4"]["wert"] == "" and werte["f4"]["sicher"] is False  # Pflicht ohne Antwort


SEITE = """<!doctype html><html><body><form>
<label for="n">Full name *</label><input id="n" name="name" required>
<label>Email <input type="email" name="email"></label>
<fieldset><legend>Are you authorized to work in the EU?</legend>
  <label><input type="radio" name="auth" value="y"> Yes</label><label><input type="radio" name="auth" value="n"> No</label></fieldset>
<label for="land">Country</label><select id="land"><option>Please select</option><option>Germany</option><option>France</option></select>
<label for="m">Motivation</label><textarea id="m"></textarea>
<label><input type="checkbox" name="privacy"> I agree to the privacy policy</label>
<label for="cv">Resume/CV</label><input type="file" id="cv" style="display:none">
<input type="hidden" name="token" value="x"><button type="submit">Submit application</button>
</form></body></html>"""


@pytest.fixture(scope="module")
def seite():
    sync = pytest.importorskip("playwright.sync_api")
    try:
        pw = sync.sync_playwright().start()
        browser = pw.chromium.launch(headless=True)
    except Exception as e:  # noqa: BLE001 – ohne installiertes Chromium den Test überspringen
        pytest.skip(f"Chromium fehlt: {e}")
    page = browser.new_page()
    yield page
    browser.close()
    pw.stop()


def test_felder_lesen_fuellen_und_markieren(seite, tmp_path):
    seite.set_content(SEITE)
    felder = {f["label"]: f for f in seite.evaluate(formular_js.FELDER)}
    assert {"Full name", "Email", "Are you authorized to work in the EU?", "Country", "Motivation",
            "I agree to the privacy policy", "Resume/CV"} <= set(felder)
    assert felder["Full name"]["pflicht"] is True
    assert felder["Are you authorized to work in the EU?"]["art"] == "eins"
    assert felder["Are you authorized to work in the EU?"]["optionen"] == ["Yes", "No"]
    assert felder["Country"]["optionen"] == ["Germany", "France"]
    assert felder["Resume/CV"]["art"] == "datei"
    assert seite.evaluate(formular_js.HINDERNIS) == ""

    cv = tmp_path / "CV.pdf"
    cv.write_bytes(b"%PDF-1.4\n")
    werte = [{**felder["Full name"], "wert": "Max Muster", "sicher": True},
             {**felder["Are you authorized to work in the EU?"], "wert": "Yes", "sicher": True},
             {**felder["Country"], "wert": "germany", "sicher": True},
             {**felder["I agree to the privacy policy"], "wert": "true", "sicher": False},
             {**felder["Resume/CV"], "wert": "", "datei": "lebenslauf", "sicher": True}]
    for w in werte:
        assert formular._ein_feld(seite.main_frame, w, {"lebenslauf": cv})
    assert seite.input_value("#n") == "Max Muster"
    assert seite.is_checked("input[name=auth][value=y]")
    assert seite.eval_on_selector("#land", "el => el.value") == "Germany"
    assert seite.is_checked("input[name=privacy]")
    assert seite.eval_on_selector("#cv", "el => el.files[0].name") == "CV.pdf"

    seite.evaluate(formular_js.MARKIEREN, [[felder["Full name"]["id"], "ok"], [felder["I agree to the privacy policy"]["id"], "pruefen"]])
    assert seite.get_attribute("#n", "data-cvpipe-mark") == "ok"
    assert seite.locator("[data-cvpipe-mark=pruefen]").count() == 1


def test_hindernisse_und_bewerben_knopf(seite):
    seite.set_content('<a href="https://x.io/apply/1">Apply now</a><p>Job text</p>')
    assert seite.evaluate(formular_js.BEWERBEN_KNOPF) == "https://x.io/apply/1"
    seite.set_content('<form><input type="email"><input type="password"></form>')
    assert seite.evaluate(formular_js.HINDERNIS) == "login"


def test_aus_speicher_nimmt_gleiche_felder_und_merkt_aenderungen():
    gemerkt = [{"art": "text", "label": "Name", "wert": "Max", "datei": "", "sicher": True},
               {"art": "datei", "label": "Resume", "wert": "", "datei": "lebenslauf", "sicher": True}]
    neu = [{"id": "f3", "art": "text", "label": "Name", "pflicht": True},
           {"id": "f4", "art": "datei", "label": "Resume", "pflicht": True}]
    werte = formular.aus_speicher(gemerkt, neu)
    assert [(w["id"], w["wert"], w["datei"]) for w in werte] == [("f3", "Max", ""), ("f4", "", "lebenslauf")]
    neu_pflicht = neu + [{"id": "f5", "art": "text", "label": "Salary", "pflicht": True}]
    assert formular.aus_speicher(gemerkt, neu_pflicht) is None  # neue Pflichtfrage: Claude muss ran
    assert formular.aus_speicher([], neu) is None


def test_vormerken_nur_einmal_und_nur_mit_einstellung(tmp_path, monkeypatch):
    import json
    from cvpipe import db, formular_auto
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b1"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": "b1", "quelle": "https://jobs.ashbyhq.com/x/1", "datei": "CV"}), encoding="utf-8")
    (o / "CV.pdf").write_bytes(b"%PDF")
    gestartet = []
    monkeypatch.setattr(formular_auto.threading, "Thread", lambda **kw: type("T", (), {"start": lambda s: gestartet.append(1), "is_alive": lambda s: True})())
    monkeypatch.setattr(formular_auto, "_ARBEITER", {"thread": None})
    monkeypatch.setattr(db, "einstellung", lambda pfad: False)
    assert formular_auto.vormerken(["b1"]) == 0
    monkeypatch.setattr(db, "einstellung", lambda pfad: True)
    assert formular_auto.vormerken(["b1", "b1"]) == 1
    assert json.loads((o / "meta.json").read_text())["formular_stand"]["status"] == "wartet"
    formular_auto._VORGEMERKT.clear()
    m = json.loads((o / "meta.json").read_text())
    (o / "meta.json").write_text(json.dumps({**m, "formular_stand": {"status": "bereit"}}), encoding="utf-8")
    assert formular_auto.vormerken(["b1"]) == 0  # schon ausgefüllt
    assert gestartet == [1]


def test_liegengebliebener_stand_wird_neu_vorgemerkt(tmp_path, monkeypatch):
    import json
    from cvpipe import db, formular_auto
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    o = tmp_path / "b2"
    o.mkdir()
    (o / "meta.json").write_text(json.dumps({"id": "b2", "quelle": "https://a.io/job", "datei": "CV",
                                             "formular_stand": {"status": "laeuft"}}), encoding="utf-8")
    (o / "CV.pdf").write_bytes(b"%PDF")
    assert formular_auto._geeignet("b2")
    (o / "meta.json").write_text(json.dumps({"id": "b2", "quelle": "https://a.io/job", "datei": "CV",
                                             "formular_stand": {"status": "fehler"}}), encoding="utf-8")
    assert not formular_auto._geeignet("b2")


def test_fenster_fuellt_aus_speicher_ohne_ki(seite, tmp_path, monkeypatch):
    from cvpipe import formular_fenster, formular_gedaechtnis, pipeline
    seite.set_content(SEITE)
    monkeypatch.setattr(formular_gedaechtnis, "DATEI", tmp_path / "antworten.json")
    felder = seite.evaluate(formular_js.FELDER)
    gemerkt = [{"art": f["art"], "label": f["label"], "wert": "Max Muster" if f["label"] == "Full name" else "",
                "datei": "lebenslauf" if f["art"] == "datei" else "", "sicher": True} for f in felder]
    cv = tmp_path / "CV.pdf"
    cv.write_bytes(b"%PDF-1.4\n")
    gespeichert = {}
    monkeypatch.setattr(pipeline, "meta", lambda bid: {"firma": "X", "quelle": "https://x.io/job", "formular_stand": {"werte": gemerkt}})
    monkeypatch.setattr(formular, "dateien", lambda bid: {"lebenslauf": cv})
    monkeypatch.setattr(pipeline, "ordner", lambda bid: tmp_path)
    monkeypatch.setattr(formular, "_stand_speichern", lambda bid, st: gespeichert.update(st) or st)
    monkeypatch.setattr(formular_fenster, "_im_browser", lambda fn, *a: fn(*a))
    monkeypatch.setattr(formular_fenster, "_waechter_starten", lambda: None)
    monkeypatch.setitem(formular_fenster._FENSTER, "ctx", object())
    monkeypatch.setitem(formular_fenster._FENSTER, "seiten", {"t": {"page": seite, "frame": seite.main_frame, "felder": [], "endstand": []}})
    r = formular_fenster.oeffnen("t")  # schon offen: liest das Formular im Tab neu und füllt aus dem Speicher
    assert r["status"] == "bereit" and gespeichert["status"] == "bereit"
    assert seite.input_value("#n") == "Max Muster"
    assert seite.eval_on_selector("#cv", "el => el.files[0].name") == "CV.pdf"


def test_gedaechtnis_lernt_und_macht_felder_gruen(tmp_path, monkeypatch):
    from cvpipe import formular_gedaechtnis as g
    monkeypatch.setattr(g, "DATEI", tmp_path / "antworten.json")
    n = g.lernen([
        {"label": "Are you legally authorized to work in the United States?*", "art": "knopf", "wert": "No"},
        {"label": "How did you hear about Wischbot?", "art": "text", "wert": "LinkedIn"},
        {"label": "Desired Start Date", "art": "text", "wert": "2027-02-01"},       # stellenabhängig
        {"label": "Why Wischbot?", "art": "langtext", "wert": "Weil …"},              # Freitext
        {"label": "Pronouns", "art": "text", "wert": ""},                          # leer
    ], "Wischbot")
    assert n == 2
    gemerkt = g.laden()
    assert set(gemerkt) == {"wahl|are you legally authorized to work in the united states", "text|how did you hear about {firma}"}
    felder = [{"id": "f1", "art": "knopf", "label": "Are you legally authorized to work in the United States?", "pflicht": True},
              {"id": "f2", "art": "text", "label": "How did you hear about Greifwerk?"},
              {"id": "f3", "art": "text", "label": "Desired start date"}]
    werte = [{**felder[0], "wert": "Yes", "sicher": False}, {**felder[2], "wert": "2027-01", "sicher": False}]
    neu = g.anwenden(werte, felder, "Greifwerk", gemerkt)
    nach_id = {w["id"]: w for w in neu}
    assert nach_id["f1"]["wert"] == "No" and nach_id["f1"]["sicher"] and nach_id["f1"]["gelernt"]
    assert nach_id["f2"]["wert"] == "LinkedIn" and nach_id["f2"]["sicher"]
    assert not nach_id["f3"]["sicher"]
    assert werte[0]["wert"] == "Yes"  # Eingabe unverändert
    g.lernen([{"label": "How did you hear about Greifwerk?", "art": "text", "wert": "LinkedIn"}], "Greifwerk")
    assert g.laden()["text|how did you hear about {firma}"]["anzahl"] == 2


def test_werte_lesen_und_endstand(seite, monkeypatch):
    from cvpipe import formular_fenster
    seite.set_content(SEITE)
    felder = seite.evaluate(formular_js.FELDER)
    monkeypatch.setitem(formular_fenster._FENSTER, "seiten", {"t": {"page": seite, "frame": seite.main_frame, "felder": felder, "endstand": []}})
    seite.fill('[data-cvpipe="%s"]' % next(f["id"] for f in felder if f["label"] == "Full name"), "Max Muster")
    formular_fenster._endstand_lesen("t")
    stand = {f["label"]: f["wert"] for f in formular_fenster._FENSTER["seiten"]["t"]["endstand"]}
    assert stand["Full name"] == "Max Muster"
    assert stand["I agree to the privacy policy"] in ("true", "false")


def test_leere_freitexte_werden_aus_dem_anschreiben_gefuellt():
    werte = [{"id": "f1", "art": "langtext", "label": "Anything else you'd like us to know?", "wert": "", "sicher": False, "max": 60},
             {"id": "f2", "art": "text", "label": "Referral name", "wert": "", "sicher": False},
             {"id": "f3", "art": "langtext", "label": "Why us?", "wert": "Weil.", "sicher": False}]
    neu = formular.freitext_auffuellen(werte, "Ich baue Roboter. Ich mag eure Mission sehr gern und komme im Februar.")
    assert neu[0]["wert"] == "Ich baue Roboter. Ich mag eure Mission sehr gern und komme." or len(neu[0]["wert"]) <= 60
    assert neu[0]["wert"].startswith("Ich baue Roboter.") and not neu[0]["sicher"]
    assert neu[1]["wert"] == "" and neu[2]["wert"] == "Weil."
    assert formular.freitext_auffuellen(werte, "") == werte


def test_hintergrund_schickt_nie_ab():
    from cvpipe import formular
    assert formular.sieht_nach_absenden("POST", "https://job-boards.greenhouse.io/acme/jobs/1/applications", "")
    assert formular.sieht_nach_absenden("POST", "https://jobs.ashbyhq.com/api/non-user-graphql", '{"query":"mutation ApiSubmit"}')
    assert not formular.sieht_nach_absenden("POST", "https://jobs.ashbyhq.com/api/non-user-graphql", '{"query":"query Job"}')
    assert not formular.sieht_nach_absenden("GET", "https://x.de/apply", "")
    assert "press(\"Enter\")" not in open(formular.__file__, encoding="utf-8").read()


RIPPLING = """<form>
<div><span>Lebenslauf*</span><div><span>Insgesamt 0 Datei(en) ausgewählt</span>
  <label>Ablegen oder auswählen (.doc / .docx / .pdf)<input type="file"></label></div></div>
<div><span>Anschreiben</span><div><span>Insgesamt 0 Datei(en) ausgewählt</span>
  <label>Ablegen oder auswählen (.doc / .docx / .pdf)<input type="file"></label></div></div>
<div><div><label>Drop files here<input type="file"></label></div></div>
</form>"""


def test_upload_feld_nimmt_die_ueberschrift_statt_des_ablagetexts(seite):
    seite.set_content(RIPPLING)
    labels = [f["label"] for f in seite.evaluate(formular_js.FELDER) if f["art"] == "datei"]
    assert labels[0].startswith("Lebenslauf") and labels[1].startswith("Anschreiben")
    assert labels[2] == "Drop files here"  # ohne eigene Überschrift nicht ins ganze Formular greifen


GREENHOUSE = """<form>
<div class="file-upload"><label>Resume/CV*</label><div><div class="button-container"><div class="secondary-button">
  <label for="resume">Attach</label><input id="resume" type="file"></div><button>Dropbox</button></div></div></div>
<div class="file-upload"><label>Cover Letter</label><div><div class="button-container"><div class="secondary-button">
  <label for="cover">Attach</label><input id="cover" type="file"></div><button>Dropbox</button></div></div></div>
<label for="ok">Lebenslauf hochladen</label><input id="ok" type="file">
</form>"""


@pytest.mark.parametrize("knopf, titel", [("Anhängen", "Anschreiben"), ("Allega", "Lettera")])
def test_upload_gruppe_nennt_das_feld_in_jeder_sprache(seite, knopf, titel):
    seite.set_content(f"""<form><div role="group" aria-labelledby="u1"><div id="u1">Lebenslauf<span>*</span></div><div>
      <button>{knopf}</button><label for="resume">{knopf}</label><input id="resume" type="file"></div></div>
     <div role="group" aria-labelledby="u2"><div id="u2">{titel}</div><div>
      <button>{knopf}</button><label for="cover">{knopf}</label><input id="cover" type="file"></div></div></form>""")
    labels = [f["label"] for f in seite.evaluate(formular_js.FELDER) if f["art"] == "datei"]
    assert labels[0].startswith("Lebenslauf") and labels[1].startswith(titel)


def test_greenhouse_attach_knopf_nimmt_die_ueberschrift(seite):
    seite.set_content(GREENHOUSE)
    labels = [f["label"] for f in seite.evaluate(formular_js.FELDER) if f["art"] == "datei"]
    assert labels[0].startswith("Resume/CV") and labels[1].startswith("Cover Letter")
    assert labels[2] == "Lebenslauf hochladen"  # eine echte Beschriftung bleibt, wie sie ist


def test_hilfetext_am_freitextfeld_wird_gelesen(seite):
    seite.set_content("""<form><div><label for="n">Name</label><input id="n"></div>
      <div><label for="a">Additional info</label><div><textarea id="a" placeholder="Type here"></textarea></div>
        <p>Tell us why you fit or add a cover letter.</p></div>
      <div><label for="b">Why us?</label><textarea id="b"></textarea></div></form>""")
    felder = {f["label"]: f for f in seite.evaluate(formular_js.FELDER)}
    assert felder["Additional info"]["hinweis"] == "Type here Tell us why you fit or add a cover letter."
    assert not felder["Why us?"].get("hinweis") and "hinweis" not in felder["Name"]


def test_auffuellen_achtet_auf_die_laengenvorgabe():
    werte = [{"id": "f1", "art": "langtext", "label": "Why us?", "hinweis": "1–2 sentences are enough", "wert": "", "sicher": False}]
    assert formular.freitext_auffuellen(werte, "Eins. Zwei. Drei. Vier.")[0]["wert"] == "Eins. Zwei."
