"""Topfirmen: mehr Personen anschreiben, Teamleads vor Head-of-Leuten, breitere Suche nur einmal (ohne KI)."""
from __future__ import annotations

from typing import Any, Dict

import pytest
from fastapi import HTTPException

from cvpipe import ablauf, ablauf_lauf, kontakte, llm, server_ablauf, suchprofil, topfirmen
from test_ablauf import C, JETZT, PERSON_NEIN, PERSON_OK, arten, eintrag, firma, k

TOP = {**C, "max_kontakte_top": 4, "gleichzeitig_top": 2, "top": True}
GESUCHT = {"recherche_top": "2026-12-14T09:00:00"}


def fertig(kid: str, ebene: str = "teamlead", **extra: Any) -> Dict[str, Any]:
    return {**k(kid, person=PERSON_OK, **extra), "ebene": ebene, "nachrichten": {"notiz": f"Hi {kid}"}}


def wer(r: Dict[str, Any], art: str = "linkedin_vernetzen") -> list:
    return [s["kontakt"] for s in r["schritte"] if s["art"] == art]


def test_name_ohne_klammer_und_rechtsform():
    topfirmen.setzen("NVIDIA", True)
    assert topfirmen.ist_top("NVIDIA (NVIDIA France)") and topfirmen.ist_top("nvidia GmbH")
    assert not topfirmen.ist_top("Nvidious") and not topfirmen.ist_top("")
    topfirmen.setzen("Nvidia", True)
    assert topfirmen.liste() == ["Nvidia"]  # nicht doppelt
    topfirmen.setzen("NVIDIA (NVIDIA France)", False)
    assert topfirmen.liste() == []


def test_kaputte_datei_meldet_sich():
    suchprofil.SUCHE.mkdir(parents=True, exist_ok=True)
    (suchprofil.SUCHE / "topfirmen.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError):
        topfirmen.liste()


def test_zwei_personen_gleichzeitig_bei_normalen_nur_eine():
    f = {**firma(fertig("anna"), fertig("ben"), fertig("cem"), fertig("dana")), **GESUCHT}
    assert wer(ablauf.schritte(eintrag(), f, None, JETZT, TOP)) == ["anna", "ben"]
    assert wer(ablauf.schritte(eintrag(), f, None, JETZT, {**TOP, "top": False})) == ["anna"]


def test_naechste_erst_wenn_ein_platz_frei_ist_und_hoechstens_vier():
    rest = [fertig("cem"), fertig("dana"), fertig("emil")]
    laeuft = {**firma(k("anna", "angefragt", 2), k("ben", "angefragt", 2), *rest), **GESUCHT}
    assert wer(ablauf.schritte(eintrag(), laeuft, None, JETZT, TOP)) == []
    einer = {**firma(k("anna", "angefragt", 8), k("ben", "angefragt", 2), *rest), **GESUCHT}
    assert wer(ablauf.schritte(eintrag(), einer, None, JETZT, TOP)) == ["cem"]
    vier = {**firma(*[k(n, "angefragt", 8) for n in ("anna", "ben", "cem", "dana")], fertig("emil")), **GESUCHT}
    assert wer(ablauf.schritte(eintrag(), vier, None, JETZT, TOP)) == []


def test_head_of_nur_als_reserve():
    f = {**firma(fertig("hanna", "leitung"), fertig("ceo", "fuehrung"), k("teo", prio=2, person=PERSON_OK)), **GESUCHT}
    r = ablauf.schritte(eintrag("kontakt_zuerst"), f, None, JETZT, TOP)
    assert r["schritte"][0]["kontakt"] == "teo" and wer(r) == ["hanna"]


def test_fertige_firma_sucht_einmal_weitere_leute():
    alt = firma(fertig("anna"), fertig("hanna", "leitung"))
    r = ablauf.schritte(eintrag("initiativ"), alt, None, JETZT, TOP)
    assert arten(r) == ["linkedin_vernetzen", "kontakte_ergaenzen"] and wer(r) == ["anna"]
    r = ablauf.schritte(eintrag("initiativ"), {**alt, **GESUCHT}, None, JETZT, TOP)
    assert "kontakte_ergaenzen" not in arten(r) and wer(r) == ["anna", "hanna"]


def test_vor_der_weiteren_suche_keine_bewerbung_ohne_kontakt():
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(k("anna", person=PERSON_NEIN)), None, JETZT, TOP)
    assert arten(r) == ["kontakte_ergaenzen"]


def test_nach_der_bewerbung_geht_es_nur_bei_topfirmen_weiter():
    f, bew = {**firma(fertig("anna")), **GESUCHT}, {"status": "abgeschickt"}
    e = eintrag("kontakt_zuerst", bewerbung_id="b1")
    assert wer(ablauf.schritte(e, f, bew, JETZT, TOP)) == ["anna"]
    assert wer(ablauf.schritte(e, f, bew, JETZT, {**TOP, "top": False})) == []


def test_linkedin_pause_gilt_auch_fuer_topfirmen():
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(fertig("anna")), None, JETZT, {**TOP, "linkedin_pause": True})
    assert not {"linkedin_vernetzen", "kontakte_ergaenzen"} & set(arten(r))


def _ki(monkeypatch, *namen: str) -> list:
    prompts = []

    def fake(prompt, *a, **kw):
        prompts.append(prompt)
        return {"domain": "acme.de", "email_muster": "", "hinweise": "", "kontakte": [
            {"name": n, "rolle": "Team Lead", "ebene": "teamlead", "antwortchance": "mittel"} for n in namen]}
    monkeypatch.setattr(llm, "aufrufen", fake)
    monkeypatch.setattr(kontakte, "_profil_kurz", lambda: "")
    return prompts


def test_recherche_behaelt_alte_kontakte_und_merkt_sich_die_suche(monkeypatch):
    prompts = _ki(monkeypatch, *[f"Neu {x}" for x in "abcdefgh"])
    kontakte._schreiben({"acme": {**firma(k("anna", "angefragt", 2)), "hinweise": "alt", "hunter_ersatz": "x"}})
    ablauf.starten("ACME")
    topfirmen.setzen("ACME", True)
    ablauf_lauf.ausfuehren(ablauf.laden()["firmen"]["acme"], {"art": "kontakte_ergaenzen"}, lambda _: None)
    f = kontakte.laden()["acme"]
    assert next(x for x in f["kontakte"] if x["id"] == "anna")["status"] == "angefragt"
    assert len(f["kontakte"]) == 7 and f["recherche_top"] and f["hinweise"] == "alt" and f["hunter_ersatz"] == "x"
    assert "die fünf geeignetsten" in prompts[0] and "keine Head-of-" in prompts[0] and "Anna" in prompts[0]


def test_normale_firma_sucht_wie_bisher(monkeypatch):
    prompts = _ki(monkeypatch, "Neu a")
    assert "recherche_top" not in kontakte.recherchieren("Beta")
    assert "die zwei geeignetsten" in prompts[0] and "sehr begehrt" not in prompts[0]


def test_uebersicht_zeigt_topfirmen_zuerst_und_schalter():
    for name in ("Alpha", "Zeta"):
        ablauf.starten(name)
    server_ablauf.top(server_ablauf.TopAnfrage(name="Zeta", top=True))
    assert [(f["name"], f["top"]) for f in ablauf.uebersicht(JETZT)["firmen"]] == [("Zeta", True), ("Alpha", False)]
    with pytest.raises(HTTPException):
        server_ablauf.top(server_ablauf.TopAnfrage(name=" ", top=True))


def test_leitung_nie_vor_teamlead():
    assert kontakte.prioritaet("leitung", "hoch") == 2 and kontakte.prioritaet("teamlead", "mittel") == 1
