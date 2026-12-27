"""Treffer: Normalisieren, Entdoppeln, harte Filter, Speicher und Suchlauf (Quellen ersetzt)."""
from __future__ import annotations

from datetime import date
from typing import Any, Dict

import pytest

from cvpipe import firmen, quellen, suchprofil, treffer

HEUTE = date(2026, 10, 19)

PROFIL = {
    "zusammenfassung": "", "weich": [],
    "hart": {"start_fruehestens": "2027-01", "start_spaetestens": "2027-02", "dauer_monate": 3, "umfang": "vollzeit",
             "arten": ["praktikum"], "orte": ["Berlin", "München"], "remote": "egal", "sprachen": [], "ausschluss": ["Zeitarbeit"]},
    "kategorien": [{"id": "fa", "name": "Founders Associate", "suchbegriffe": ["Founders Associate", "CEO Office Intern"]}],
}


def _t(**k: Any) -> Dict[str, Any]:
    basis = {"quelle": "test", "extern_id": k.get("titel", "x"), "titel": "Founders Associate", "firma": "ACME",
             "ort": "Berlin", "url": "https://x", "veroeffentlicht": "2026-10-10"}
    return quellen.neu_treffer(**{**basis, **k})


# ------------------------------------------------------------------ Hilfen

def test_schluessel_ignoriert_gender_und_zeichen():
    a = treffer.schluessel("Founder's Associate (m/w/d)", "ACME GmbH")
    b = treffer.schluessel("Founders Associate (all genders)", "acme")
    assert a == b


@pytest.mark.parametrize("titel, passt", [
    ("Founder's Associate (m/w/d)", True),
    ("Founders Associate Intern", True),
    ("Associate to the Founders", True),
    ("Intern, CEO Office", True),
    ("Senior Associate", False),
    ("Office Manager", False),
])
def test_passt_begriff(titel, passt):
    assert treffer.passt_begriff(titel, ["Founders Associate", "CEO Office Intern"]) is passt


# ------------------------------------------------------------------ Filter

@pytest.mark.parametrize("felder, grund", [
    ({}, None),
    ({"titel": "Founders Associate Zeitarbeit"}, "ausschluss"),
    ({"firma": "Zeitarbeit Müller"}, "ausschluss"),
    ({"art": "werkstudent"}, "art"),
    ({"art": ""}, None),
    ({"titel": "Senior Founders Associate"}, "erfahrung"),
    ({"umfang": "teilzeit"}, "umfang"),
    ({"ort": "Hamburg"}, "ort"),
    ({"ort": "Munich, Bavaria, Germany"}, None),
    ({"ort": "Hamburg", "remote": True}, None),
    ({"ort": ""}, None),
    ({"eintritt": "2027-05"}, "eintritt"),
    ({"eintritt": "2026-08"}, None),
    ({"veroeffentlicht": "2026-07-01"}, "alter"),
    ({"veroeffentlicht": ""}, None),
    ({"veroeffentlicht": "2021-09-14", "quelle": "personio"}, None),
    ({"veroeffentlicht": "2021-09-14", "quelle": "getro"}, None),  # VC-Boards zeigen nur offene Stellen
])
def test_filtern(felder, grund):
    p = suchprofil.normalisieren(PROFIL)
    assert treffer.filtern(_t(**felder), p, HEUTE, 45) == grund


def test_filtern_nur_remote():
    p = suchprofil.normalisieren({**PROFIL, "hart": {**PROFIL["hart"], "remote": "nur"}})
    assert treffer.filtern(_t(remote=None), p, HEUTE, 45) == "ort"
    assert treffer.filtern(_t(remote=True, ort="Lissabon"), p, HEUTE, 45) is None


def test_filtern_ohne_artvorgabe_laesst_senior_durch():
    p = suchprofil.normalisieren({**PROFIL, "hart": {**PROFIL["hart"], "arten": []}})
    assert treffer.filtern(_t(titel="Senior Associate"), p, HEUTE, 45) is None


# ------------------------------------------------------------------ Suchlauf

@pytest.fixture
def profil_gespeichert():
    suchprofil.profil_speichern(PROFIL)


@pytest.fixture
def quellen_ersetzt(monkeypatch):
    aufrufe = {"ba": 0, "li": 0, "gesperrt": False}

    def ba(begriff, arten, cfg):
        aufrufe["ba"] += 1
        return [_t(quelle="arbeitsagentur", extern_id="1", titel="Founders Associate (m/w/d)", url="https://ba/1"),
                _t(quelle="arbeitsagentur", extern_id="2", titel="Lagerhelfer", url="https://ba/2"),
                _t(quelle="arbeitsagentur", extern_id="3", titel="Founders Associate", ort="Hamburg")]

    def li(begriff, cfg):
        aufrufe["li"] += 1
        if aufrufe["gesperrt"]:
            raise quellen.QuelleGesperrt("LinkedIn blockt gerade (429).")
        return [_t(quelle="linkedin", extern_id="9", titel="Founder's Associate", url="https://li/9")]

    monkeypatch.setattr(quellen, "arbeitsagentur", ba)
    monkeypatch.setattr(quellen, "linkedin", li)
    monkeypatch.setattr(quellen, "arbeitnow", lambda cfg: [_t(quelle="arbeitnow", extern_id="a", titel="Kellner")])
    monkeypatch.setattr(treffer, "_cfg", lambda: {"quellen": ["arbeitsagentur", "arbeitnow", "linkedin", "firmen"],
                                                  "max_alter_tage": 45})
    monkeypatch.setattr(treffer, "_heute", lambda: HEUTE)
    return aufrufe


def test_suchlauf_entdoppelt_filtert_und_merkt_quellen(profil_gespeichert, quellen_ersetzt):
    r = treffer.suchlauf("fa")
    liste = treffer.liste("fa")
    assert len(liste) == 1
    t = liste[0]
    assert {q["quelle"] for q in t["quellen"]} == {"arbeitsagentur", "linkedin"}
    assert t["kategorien"] == ["fa"] and t["status"] == "neu"
    assert r["neu"] == 1 and r["gefiltert"]["ort"] == 1 and r["gefiltert"]["begriff"] == 2
    assert r["quellen"]["linkedin"]["fehler"] is None
    # zweiter Lauf: LinkedIn gesperrt, Treffer bleibt, nichts doppelt
    quellen_ersetzt["gesperrt"] = True
    r2 = treffer.suchlauf("fa")
    assert r2["neu"] == 0 and "429" in r2["quellen"]["linkedin"]["fehler"]
    assert len(treffer.liste("fa")) == 1


def test_status_bleibt_bei_neuem_lauf(profil_gespeichert, quellen_ersetzt):
    treffer.suchlauf("fa")
    tid = treffer.liste("fa")[0]["id"]
    treffer.status_setzen(tid, "ausgeblendet")
    treffer.suchlauf("fa")
    assert treffer.liste("fa", status="ausgeblendet")[0]["id"] == tid
    assert treffer.liste("fa", status="neu") == []
    with pytest.raises(ValueError):
        treffer.status_setzen(tid, "quatsch")
    with pytest.raises(KeyError):
        treffer.status_setzen("gibt-es-nicht", "gemerkt")


def test_suchlauf_ohne_profil_oder_kategorie(quellen_ersetzt):
    with pytest.raises(ValueError, match="Suchprofil"):
        treffer.suchlauf("fa")
    suchprofil.profil_speichern(PROFIL)
    with pytest.raises(ValueError, match="Kategorie"):
        treffer.suchlauf("gibt-es-nicht")


def test_suchlauf_nutzt_firmen_merkliste(profil_gespeichert, quellen_ersetzt, monkeypatch):
    monkeypatch.setattr(firmen, "liste", lambda: [{"id": "acme", "name": "ACME", "ats": "lever", "kennung": "acme"},
                                                   {"id": "x", "name": "X", "ats": "", "kennung": ""}])
    monkeypatch.setitem(quellen.FIRMEN_ADAPTER, "lever", lambda kennung, name: [
        _t(quelle="lever", extern_id="l1", titel="Strategy Intern", firma=name, art="praktikum"),
        _t(quelle="lever", extern_id="l2", titel="Account Executive", firma=name)])
    r = treffer.suchlauf("fa")
    titel = {t["titel"] for t in treffer.liste("fa")}
    assert "Strategy Intern" in titel and "Account Executive" not in titel
    assert r["quellen"]["firmen"]["roh"] == 2


def test_suchlauf_mit_orten_nur_fuer_diesen_lauf(profil_gespeichert, quellen_ersetzt, monkeypatch):
    gesehen = {}

    def li(begriff, cfg):
        gesehen["linkedin_ort"] = cfg.get("linkedin_ort")
        return [_t(quelle="linkedin", extern_id="a", titel="Founders Associate", firma="Aachen GmbH", ort="Aachen"),
                _t(quelle="linkedin", extern_id="b", titel="Founders Associate", firma="Berlin GmbH", ort="Berlin")]
    monkeypatch.setattr(quellen, "linkedin", li)
    monkeypatch.setattr(treffer, "_cfg", lambda: {"quellen": ["linkedin"], "max_alter_tage": 45})
    r = treffer.suchlauf("fa", orte=["Aachen"])
    assert {t["firma"] for t in treffer.liste("fa")} == {"Aachen GmbH"} and r["orte"] == ["Aachen"]
    assert gesehen["linkedin_ort"] == "Aachen"
    assert suchprofil.profil()["hart"]["orte"] == ["Berlin", "München"]  # Profil bleibt unverändert


def test_ort_passt_zu():
    assert treffer.ort_passt_zu(["Munich, Bavaria"], ["München"]) is True
    assert treffer.ort_passt_zu(["Berlin", "Köln"], ["Aachen"]) is False


# ------------------------------------------------------------------ Gleiche Anzeige, neuer Firmenname

def test_umbenannte_firma_bleibt_ein_eintrag(profil_gespeichert, quellen_ersetzt, monkeypatch):
    """Stealth-Anzeige wird später unter echtem Namen gefunden: kein zweiter Eintrag, Urteil bleibt."""
    monkeypatch.setattr(quellen, "arbeitsagentur", lambda *a: [])
    firma = {"name": "Geheimes Robotik-Startup"}
    monkeypatch.setattr(quellen, "linkedin", lambda b, cfg: [_t(quelle="linkedin", extern_id="9", titel="Founders Associate",
                                                                 firma=firma["name"], url="https://li/9")])
    treffer.suchlauf("fa")
    tid = treffer.liste("fa")[0]["id"]
    treffer.urteil_setzen(tid, "like")
    firma["name"] = "Anton Robotics"
    treffer.suchlauf("fa")
    liste = treffer.liste("fa")
    assert len(liste) == 1
    assert liste[0]["firma"] == "Anton Robotics" and liste[0]["urteil"] == "like" and liste[0]["status"] == "gemerkt"


def test_entdoppeln_repariert_alte_doppel():
    q = {"quelle": "linkedin", "id": "linkedin:1", "url": "u"}
    alt = {"id": "linkedin:1", "titel": "FA", "firma": "Stealth", "quellen": [q], "kategorien": ["fa"], "status": "gemerkt",
           "urteil": "like", "urteil_zeit": "2026-12-06T17:00:00", "bewerbung": "b1", "gefunden": "2026-10-19", "gesehen": "2026-10-19"}
    neu = {"id": "linkedin:1", "titel": "FA", "firma": "Anton", "quellen": [q], "kategorien": ["fa", "x"], "status": "neu",
           "urteil": None, "gefunden": "2026-10-22", "gesehen": "2026-10-22"}
    erg = treffer.entdoppeln({"fa|stealth": alt, "fa|anton": neu})
    assert list(erg) == ["fa|anton"]
    t = erg["fa|anton"]
    assert t["firma"] == "Anton" and t["urteil"] == "like" and t["status"] == "gemerkt" and t["bewerbung"] == "b1"
    assert t["kategorien"] == ["fa", "x"] and len(t["quellen"]) == 1
