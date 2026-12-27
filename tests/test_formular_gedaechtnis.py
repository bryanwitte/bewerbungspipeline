"""Antwortgedächtnis der Formulare: was gelernt wird, wann eine Antwort passt und wie Dropdowns gelesen werden."""
from __future__ import annotations

import json

import pytest

from cvpipe import formular, formular_fenster, formular_gedaechtnis as g, formular_js

VISUM = "Will you now or in the future require sponsorship for employment?"


@pytest.fixture(autouse=True)
def datei(tmp_path, monkeypatch):
    monkeypatch.setattr(g, "DATEI", tmp_path / "antworten.json")
    return g.DATEI


def feld(label, art="text", **mehr):
    return {"id": "f1", "label": label, "art": art, **mehr}


def antwort(label, wert, art="text"):
    return {"label": label, "art": art, "wert": wert}


@pytest.mark.parametrize("label, art, wert", [
    ("Other", "haken", "false"), ("Referral", "haken", "false"), ("Other", "haken", "true"),  # Option ohne ihre Frage
    ("Earliest starting date", "text", "12/17/2026"), ("What is the earliest you could join us?", "text", "February"),
    ("Wann ist dein frühestes Startdatum?", "text", "bald"), ("Irgendein Tag", "text", "2027-02-01"),
    ("cards[34e32f7d-6c20][field0]", "eins", "C2"), ("v4C2Lb7E-U", "input", "x"), ("sms_opt_in", "eins", "false"),
    ("Suchen", "suche", "+49 DE"), ("Select...", "input", "x"), ("Country", "suche", "+49"), ("Skills", "suche", "A|B"),
    ("Where would you like to work from?", "suche", "Berlin"),
])
def test_nicht_wiederverwendbares_wird_nicht_gelernt(label, art, wert):
    assert not g.lernbar(antwort(label, wert, art))


@pytest.mark.parametrize("label, art, wert", [
    ("I agree to the privacy policy", "haken", "true"), ("Gender", "suche", "Male"), ("Date of birth", "text", "2000-01-01"),
    ("School", "suche", "TU Musterstadt University"), ("LinkedIn", "url", "https://linkedin.com/in/x"),
])
def test_wiederkehrende_fragen_werden_gelernt(label, art, wert):
    assert g.lernbar(antwort(label, wert, art))


@pytest.mark.parametrize("ort, gebiet", [
    ("München (onsite)", "EU"), ("Paris, Frankreich", "EU"), ("Mountain View, CA", "USA"), ("New York, NY", "USA"),
    ("London, UK", "UK"), ("Zürich", "Schweiz"), ("Berlin (Büros auch in New York)", ""), ("", ""), (None, ""),
])
def test_gebiet_aus_dem_ort(ort, gebiet):
    assert g.gebiet(ort) == gebiet


def test_visum_gilt_nur_im_gleichen_gebiet():
    g.lernen([antwort(VISUM, "Yes", "suche")], "Firma A", "USA")
    assert g.passende([feld(VISUM, "suche")], "Firma B", g.laden(), "USA") == {"f1": "Yes"}
    assert g.passende([feld(VISUM, "suche")], "Einkaufio", g.laden(), "EU") == {}
    assert g.passende([feld(VISUM, "suche")], "Einkaufio", g.laden()) == {}


def test_visum_ohne_bekannten_ort_nur_wenn_die_frage_das_land_nennt():
    mit_land = "Are you authorized to work in the United States?"
    assert g.lernen([antwort(VISUM, "Yes", "suche"), antwort(mit_land, "No", "knopf")], "X") == 1
    assert g.passende([feld(mit_land, "knopf", optionen=["Yes", "No"])], "Y", g.laden(), "EU") == {"f1": "No"}


def test_gleiche_frage_in_anderer_feldart():
    g.lernen([antwort("LinkedIn Profile (optional)", "linkedin.com/in/x"), antwort("Gender", "Male", "suche")], "X")
    assert g.passende([feld("LinkedIn Profile ✱", "url")], "Y", g.laden()) == {"f1": "https://linkedin.com/in/x"}
    assert g.passende([feld("Gender", "liste", optionen=["Female", "Male"])], "Y", g.laden()) == {"f1": "Male"}


def test_antwort_ohne_passende_option_ueberschreibt_nicht():
    g.lernen([antwort("How did you hear about us?", "External job portal", "eins"), antwort("Relocate?", "No", "eins")], "X")
    woher = feld("How did you hear about us?", "eins", optionen=["LinkedIn", "Friend"])
    werte = [{**woher, "wert": "LinkedIn", "sicher": False}]
    assert g.anwenden(werte, [woher], "Y", g.laden()) == werte
    assert g.passende([feld("Relocate?", "eins", optionen=["I do not know", "Yes"])], "Y", g.laden()) == {}


def test_alte_eintraege_werden_uebernommen_und_unbrauchbare_ignoriert(datei):
    alt = {"text|full name ✱": {"frage": "Full name ✱", "art": "text", "wert": "Max", "zeit": "2026-12-21", "anzahl": 1},
           "url|linkedin": {"frage": "LinkedIn", "art": "url", "wert": "https://neu", "zeit": "2026-12-22", "anzahl": 1},
           "text|linkedin": {"frage": "LinkedIn", "art": "text", "wert": "alt", "zeit": "2026-12-20", "anzahl": 1},
           "haken|other": {"frage": "Other", "art": "haken", "wert": "false", "zeit": "2026-12-22", "anzahl": 1},
           "knopf|visa": {"frage": "Do you need a visa?", "art": "knopf", "wert": "No", "zeit": "2026-12-22", "anzahl": 1}}
    datei.write_text(json.dumps(alt), encoding="utf-8")
    assert {k: v["wert"] for k, v in g.laden().items()} == {"text|full name": "Max", "text|linkedin": "https://neu"}


def test_fruehere_antworten_fuer_aehnliche_fragen():
    g.lernen([antwort(VISUM, "Yes", "suche"), antwort("Gender", "Male", "suche")], "X", "USA")
    assert {"frage": VISUM, "antwort": "Yes", "gilt_fuer": "USA"} in g.fruehere(g.laden(), "USA")
    assert g.fruehere(g.laden(), "EU") == [{"frage": "Gender", "antwort": "Male"}]


# ------------------------------------------------------------------ im Browser

DROPDOWN = """<form><label id="l1">Gender*</label>
 <div class="select__control css-1-control"><div class="select__value-container">
  <div class="select__single-value css-2-singleValue">Male</div>
  <input id="g" role="combobox" aria-autocomplete="list" aria-labelledby="l1" value=""></div></div>
 <input required tabindex="-1" aria-hidden="true" class="css-3-requiredInput" value="">
 <label for="ort">City</label><input id="ort" role="combobox" value="Aachen">
 <ul><li class="application-question"><div class="application-label"><div class="text">Speak German?<span>✱</span></div></div>
  <ul><li><label><input type="radio" name="cards[a1][field0]" value="Yes">Yes</label></li>
      <li><label><input type="radio" name="cards[a1][field0]" value="No" checked>No</label></li></ul></li></ul></form>"""


@pytest.fixture(scope="module")
def seite():
    sync = pytest.importorskip("playwright.sync_api")
    try:
        pw = sync.sync_playwright().start()
        browser = pw.chromium.launch(headless=True)
    except Exception as e:  # noqa: BLE001 – ohne installiertes Chromium den Test überspringen
        pytest.skip(f"Chromium fehlt: {e}")
    yield browser.new_page()
    browser.close()
    pw.stop()


def test_dropdown_auswahl_und_echte_frage_werden_gelesen(seite):
    seite.set_content(DROPDOWN)
    felder = seite.evaluate(formular_js.FELDER)
    werte = seite.evaluate(formular_js.WERTE)
    assert {f["label"].rstrip("✱"): werte[f["id"]] for f in felder} == {"Gender": "Male", "City": "Aachen", "Speak German?": "No"}


def test_dropdown_nimmt_die_genaue_option(seite):
    seite.set_content("""<label for="g">Gender</label><input id="g" role="combobox" data-cvpipe="f1">
      <div role="option" onclick="g.dataset.w='Female'">Female</div><div role="option" onclick="g.dataset.w='Male'">Male</div>""")
    assert formular._ein_feld(seite.main_frame, {"id": "f1", "art": "suche", "wert": "Male"}, {})
    assert seite.eval_on_selector("#g", "el => el.dataset.w") == "Male"


def test_gemerktes_formular_ohne_hilfsfelder_bleibt_gueltig():
    echt = [{"art": "suche", "label": f"Frage {i}", "wert": "Yes", "datei": "", "sicher": True} for i in range(3)]
    hilfsfelder = [{"art": "input", "label": "Select...", "wert": "", "datei": "", "sicher": False},
                   {"art": "input", "label": "Frage 1", "wert": "Yes", "datei": "", "sicher": False}]
    felder = [{"id": f"f{i}", "art": "suche", "label": f"Frage {i}", "pflicht": True} for i in range(3)]
    assert len(formular.aus_speicher(echt + hilfsfelder, felder)) == 3


# ------------------------------------------------------------------ Verdrahtung

def test_lernen_beachtet_den_ort_der_stelle(tmp_path, monkeypatch):
    (tmp_path / "stelle.json").write_text(json.dumps({"ort": "Mountain View, CA"}), encoding="utf-8")
    monkeypatch.setattr(formular.pipeline, "ordner", lambda bid: tmp_path)
    monkeypatch.setattr(formular.pipeline, "meta", lambda bid: {"firma": "K", "formular_stand": {"endstand": [antwort(VISUM, "Yes", "suche")]}})
    assert formular_fenster.lernen("b1") == 1
    assert [e["gebiet"] for e in g.laden().values()] == ["USA"]


def test_endstand_wird_nach_neuem_ausfuellen_wieder_gesichert(monkeypatch):
    gespeichert = []
    monkeypatch.setattr(formular_fenster.pipeline, "meta", lambda bid: {"formular_stand": {"status": "bereit"}})
    monkeypatch.setattr(formular, "_stand_speichern", lambda bid, st: gespeichert.append(st))
    for _ in range(2):  # der zweite Stand kommt nach „Im Fenster ausfüllen“, das den alten Endstand verwirft
        formular_fenster._endstand_sichern("b1", [antwort("Name", "Max")])
    assert len(gespeichert) == 2
    monkeypatch.setattr(formular_fenster.pipeline, "meta", lambda bid: {"formular_stand": {"endstand": [antwort("Name", "Max")]}})
    formular_fenster._endstand_sichern("b1", [antwort("Name", "Max")])
    formular_fenster._endstand_sichern("b1", [])
    assert len(gespeichert) == 2


def test_getippt_aber_nicht_ausgewaehlt_zaehlt_nicht(seite):
    seite.set_content(DROPDOWN.replace('<div class="select__single-value css-2-singleValue">Male</div>', "")
                      .replace('aria-labelledby="l1" value=""', 'aria-labelledby="l1" value="Ma"'))
    felder = seite.evaluate(formular_js.FELDER)
    assert seite.evaluate(formular_js.WERTE)[next(f["id"] for f in felder if f["label"] == "Gender")] == ""


def test_gelernte_option_fehlt_dann_gilt_claudes_antwort(seite, monkeypatch):
    seite.set_content("""<label for="g">How did you hear about us?</label><input id="g" role="combobox" data-cvpipe="f1">
      <div role="option" onclick="g.dataset.w='Job Board'">Job Board</div>""")
    g.lernen([antwort("How did you hear about us?", "External portal", "eins")], "X")
    f = feld("How did you hear about us?", "suche")
    werte = g.anwenden([{**f, "wert": "Job Board", "sicher": True}], [f], "Y", g.laden())
    ablage = {"b": {"page": seite, "frame": seite.main_frame}}
    r = formular._fuellen("b", werte, {}, ablage)
    assert seite.eval_on_selector("#g", "el => el.dataset.w") == "Job Board"
    assert r == {"ausgefuellt": 1, "pruefen": ["How did you hear about us?"]}  # eingesetzt, aber gelb
    assert formular._merken(werte)[0]["wert"] == "Job Board"  # beim nächsten Öffnen noch da
