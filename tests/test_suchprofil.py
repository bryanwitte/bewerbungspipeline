"""Offline-Tests für das Suchprofil (ohne echte Claude-Aufrufe)."""
from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List

import pytest
import yaml

from cvpipe import llm, suchprofil




def _profil_roh() -> Dict[str, Any]:
    return {
        "zusammenfassung": "Praktikum vor dem Master.",
        "hart": {
            "start_fruehestens": "2027-01", "start_spaetestens": dt.date(2027, 2, 15), "dauer_monate": 3,
            "umfang": "vollzeit", "arten": ["praktikum"], "orte": ["Berlin", " München "], "remote": "egal",
            "sprachen": ["de", "en"], "ausschluss": ["Zeitarbeit"],
        },
        "weich": [{"text": "Nähe zu Gründern", "gewicht": "hoch"}, {"text": "Übernahme möglich"}],
        "kategorien": [
            {"name": "Founders Associate", "beschreibung": "rechte Hand", "suchbegriffe": ["Founders Associate", ""]},
            {"id": "vc", "name": "VC", "suchbegriffe": ["VC Intern"], "aktiv": False},
            {"id": "vc", "name": "VC Analyst", "suchbegriffe": ["VC Analyst"]},
        ],
    }


# ------------------------------------------------------------------ normalisieren

def test_normalisieren_vervollstaendigt_und_bereinigt():
    p = suchprofil.normalisieren(_profil_roh())
    assert p["hart"]["start_spaetestens"] == "2027-02"
    assert p["hart"]["orte"] == ["Berlin", "München"]
    assert p["weich"][1]["gewicht"] == "mittel"
    assert [k["id"] for k in p["kategorien"]] == ["founders-associate", "vc", "vc-2"]
    assert p["kategorien"][0]["suchbegriffe"] == ["Founders Associate"]
    assert p["kategorien"][0]["aktiv"] is True and p["kategorien"][1]["aktiv"] is False


def test_normalisieren_veraendert_eingabe_nicht():
    roh = _profil_roh()
    vorher = yaml.safe_dump(roh)
    suchprofil.normalisieren(roh)
    assert yaml.safe_dump(roh) == vorher


def test_normalisieren_leeres_profil_hat_standardwerte():
    p = suchprofil.normalisieren({})
    assert p["hart"]["umfang"] == "egal" and p["hart"]["remote"] == "egal"
    assert p["hart"]["dauer_monate"] == 0 and p["kategorien"] == [] and p["weich"] == []


@pytest.mark.parametrize("hart, teil", [
    ({"umfang": "halbtags"}, "umfang"),
    ({"arten": ["praktikum", "hobby"]}, "arten"),
    ({"start_fruehestens": "Januar"}, "start_fruehestens"),
    ({"dauer_monate": -1}, "dauer_monate"),
    ({"start_fruehestens": "2027-03", "start_spaetestens": "2027-01"}, "start"),
])
def test_normalisieren_meldet_fehler_verstaendlich(hart, teil):
    with pytest.raises(ValueError, match=teil):
        suchprofil.normalisieren({"hart": hart})


def test_normalisieren_lehnt_nicht_objekt_ab():
    with pytest.raises(ValueError):
        suchprofil.normalisieren(["kein", "objekt"])


# ------------------------------------------------------------------ Speichern

def test_profil_speichern_und_laden(suchordner):
    suchprofil.profil_speichern(_profil_roh())
    geladen = suchprofil.profil()
    assert geladen["hart"]["start_fruehestens"] == "2027-01"
    assert geladen["stand"]
    assert (suchordner / "profil.yaml").exists()


def test_profil_ohne_datei_ist_none():
    assert suchprofil.profil() is None


def test_profil_yaml_speichern_meldet_yaml_fehler():
    with pytest.raises(ValueError, match="YAML"):
        suchprofil.profil_yaml_speichern("hart: [unvollständig")


# ------------------------------------------------------------------ Interview

class FakeClaude:
    def __init__(self, antworten: List[Dict[str, Any]]):
        self.antworten = list(antworten)
        self.aufrufe: List[Dict[str, Any]] = []

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.aufrufe.append({"prompt": prompt, "schema": schema, "schritt": kw.get("schritt")})
        return self.antworten.pop(0)


def _frage(text: str, fertig: bool = False, fortschritt: int = 40) -> Dict[str, Any]:
    return {"frage": text, "art": "basis", "thema": "zeitraum", "begruendung": "", "fortschritt": fortschritt, "fertig": fertig}


def test_interview_vorlage_wird_nicht_gespeichert(suchordner):
    s = suchprofil.interview_laden()
    assert s["id"] is None and s["verlauf"][0]["antwort"] is None
    assert not (suchordner / "interview.json").exists()


def test_interview_antworten_holt_naechste_frage(monkeypatch, suchordner):
    fake = FakeClaude([_frage("Ab wann genau?"), _frage("Wo?", fortschritt=20)])
    monkeypatch.setattr(llm, "aufrufen", fake)
    s = suchprofil.antworten("Praktikum ab Januar, 3 Monate")
    assert s["id"] and s["verlauf"][0]["antwort"] == "Praktikum ab Januar, 3 Monate"
    assert s["verlauf"][-1]["frage"] == "Ab wann genau?"
    assert "Praktikum ab Januar" in fake.aufrufe[0]["prompt"]
    s = suchprofil.antworten("", ueberspringen=True)
    assert s["verlauf"][1]["uebersprungen"] is True
    assert s["fortschritt"] == 40  # sinkt nicht


def test_interview_leere_antwort_wird_abgelehnt():
    with pytest.raises(ValueError):
        suchprofil.antworten("   ")


def test_antwort_bleibt_gespeichert_wenn_claude_fehlschlaegt(monkeypatch):
    def kaputt(*a, **k):
        raise llm.LLMFehler("Limit erreicht")
    monkeypatch.setattr(llm, "aufrufen", kaputt)
    with pytest.raises(llm.LLMFehler):
        suchprofil.antworten("Startup-Praktikum")
    assert suchprofil.interview_laden()["verlauf"][0]["antwort"] == "Startup-Praktikum"


def test_frage_aendern(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", FakeClaude([_frage("Wo?")]))
    suchprofil.antworten("alt")
    s = suchprofil.frage_aendern(0, "neu")
    assert s["verlauf"][0]["antwort"] == "neu"
    with pytest.raises(ValueError):
        suchprofil.frage_aendern(1, "offene Frage darf nicht geändert werden")


def test_auswerten_und_uebernehmen(monkeypatch, suchordner):
    vorschlag = {**_profil_roh(), "rueckfragen": ["Gehalt?"]}
    vorschlag["hart"] = {**vorschlag["hart"], "start_spaetestens": "2027-02"}
    monkeypatch.setattr(llm, "aufrufen", FakeClaude([_frage("Wo?"), vorschlag]))
    suchprofil.antworten("Praktikum ab Januar")
    r = suchprofil.auswerten()
    assert r["vorschlag"]["kategorien"][0]["id"] == "founders-associate"
    assert r["rueckfragen"] == ["Gehalt?"]
    assert suchprofil.profil() is None  # erst nach Übernehmen gespeichert
    p = suchprofil.vorschlag_uebernehmen()
    assert suchprofil.profil()["zusammenfassung"] == p["zusammenfassung"]
    assert suchprofil.interview_laden()["uebernommen"] is True


def test_auswerten_ohne_antworten():
    with pytest.raises(ValueError):
        suchprofil.auswerten()


def test_neu_starten_archiviert(monkeypatch, suchordner):
    monkeypatch.setattr(llm, "aufrufen", FakeClaude([_frage("Wo?")]))
    suchprofil.antworten("erste Runde")
    s = suchprofil.neu_starten()
    assert s["id"] is None
    assert not (suchordner / "interview.json").exists()
    assert len(list((suchordner / "_alt").glob("interview-*.json"))) == 1
