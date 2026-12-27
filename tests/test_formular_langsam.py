"""Langsame Formularseiten: warten, bis das Formular da ist, und einen fertigen Stand nie durch einen Fehlversuch ersetzen."""
from __future__ import annotations

import pytest

from cvpipe import formular, formular_fenster as ff, pipeline

FELD = {"id": "f0", "art": "text", "label": "Name"}
DREI = [FELD, {**FELD, "id": "f1"}, {**FELD, "id": "f2"}]


class Seite:
    """Seite, deren Formular erst nach `leer` Blicken erscheint. Zählt die Wartezeit statt wirklich zu warten."""
    url = "https://jobs.x/application"

    def __init__(self, leer: int, knopf=None):
        self.leer, self.knopf, self.ms = leer, knopf, 0

    def goto(self, *_, **__):
        pass

    def wait_for_timeout(self, ms):
        self.ms += ms

    def evaluate(self, _):
        return self.knopf


@pytest.fixture
def browser(monkeypatch):
    def lesen(page):
        page.leer -= 1
        return "frame", ([] if page.leer >= 0 else DREI)
    monkeypatch.setattr(formular, "_warten", lambda page: None)
    monkeypatch.setattr(formular, "_bestes_frame", lesen)
    monkeypatch.setattr(formular, "hindernis", lambda page: "")


def test_wartet_auf_spaetes_formular(browser):
    assert len(formular.formular_laden(Seite(leer=8), "https://jobs.x")["felder"]) == 3


def test_gibt_ohne_formular_irgendwann_auf(browser):
    seite = Seite(leer=10**6)
    assert formular.formular_laden(seite, "https://jobs.x")["felder"] == []
    assert seite.ms <= formular.FORMULAR_MS


def test_wartet_nicht_bei_anmeldung(browser, monkeypatch):
    monkeypatch.setattr(formular, "hindernis", lambda page: "login")
    seite = Seite(leer=10**6)
    assert formular.formular_laden(seite, "https://jobs.x")["hindernis"] == "login" and seite.ms == 0


def test_bewerben_link_sofort_und_danach_wieder_warten(browser):
    assert len(formular.formular_laden(Seite(leer=5, knopf="https://jobs.x/apply"), "https://jobs.x")["felder"]) == 3


FERTIG = {"status": "bereit", "felder": 25, "ausgefuellt": 22, "werte": [{"art": "datei", "datei": "lebenslauf"}]}


@pytest.fixture
def bewerbung(monkeypatch):
    meta = {"firma": "Firma B", "quelle": "https://jobs.x/1", "formular_stand": FERTIG}
    monkeypatch.setattr(pipeline, "meta", lambda bid: dict(meta))
    monkeypatch.setattr(formular, "dateien", lambda bid: {"lebenslauf": "cv.pdf"})
    monkeypatch.setattr(formular, "_stand_speichern", lambda bid, s: meta.update(formular_stand=s) or s)
    monkeypatch.setattr(ff, "_waechter_starten", lambda: None)
    return meta


@pytest.mark.parametrize("hindernis, status", [("", "kein_formular"), ("login", "login"), ("pruefung", "pruefung")])
@pytest.mark.parametrize("modul, oeffnen", [(ff, ff.oeffnen), (formular, formular.ausfuellen)])
def test_fehlversuch_laesst_fertigen_stand_stehen(bewerbung, monkeypatch, modul, oeffnen, hindernis, status):
    lage = {"url": "https://jobs.x/application", "felder": [], "hindernis": hindernis}
    monkeypatch.setattr(modul, "_im_browser", lambda fn, *a: lage)
    r = oeffnen("b1")
    assert r["status"] == status and r["hinweis"]  # der Bewerber erfährt, was los war
    assert bewerbung["formular_stand"] == FERTIG  # bleibt unter „Formular ausgefüllt“


def test_fehlversuch_ohne_fertigen_stand_wird_gespeichert(bewerbung, monkeypatch):
    bewerbung["formular_stand"] = {"status": "wartet"}
    monkeypatch.setattr(ff, "_im_browser", lambda fn, *a: {"url": "u", "felder": [], "hindernis": ""})
    ff.oeffnen("b1")
    assert bewerbung["formular_stand"]["status"] == "kein_formular"
