"""Ablauf je Firma: Weg wählen, nächster Schritt aus Kontakt- und Bewerbungsstatus, Fristen, Vorbereiten (ohne Claude)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import pytest

from cvpipe import ablauf, ablauf_lauf, bewertung, initiativ_ablauf, kaltmail, kontakte, llm, pipeline, quellen, sperrliste, suchprofil, treffer

JETZT = datetime(2026, 12, 14, 10, 0, 0)
C = {"kontakt_zuerst_tage": 4, "initiativ_tage": 14, "max_kontakte": 2, "nachfassen_tage": 7, "hunter": False}
PERSON_OK = {"tragfaehig": True, "fakten": [{"fakt": "x", "url": "https://x.de"}]}
PERSON_NEIN = {"tragfaehig": False, "fakten": [], "grund": "nichts Belegtes"}


def iso(tage: float) -> str:
    return (JETZT - timedelta(days=tage)).isoformat(timespec="seconds")


def k(kid: str, status: str = "vorgeschlagen", tage: float = 0, prio: int = 1, person: Optional[Dict[str, Any]] = None,
      mail: Optional[Dict[str, Any]] = None, email: str = "a@firma.de", erst: Optional[float] = None) -> Dict[str, Any]:
    verlauf = [{"status": "vorgeschlagen", "zeit": iso(30), "notiz": ""}]
    if erst is not None:
        verlauf.append({"status": "gemailt", "zeit": iso(erst), "notiz": ""})
    if status != "vorgeschlagen":
        verlauf.append({"status": status, "zeit": iso(tage), "notiz": ""})
    out = {"id": kid, "name": kid.capitalize(), "status": status, "prioritaet": prio, "email": email, "verlauf": verlauf,
           "email_quelle": "muster"}
    if person:
        out["person"] = person
    if mail:
        out["kaltmail"] = mail
    return out


def firma(*kontakte_: Dict[str, Any]) -> Dict[str, Any]:
    return {"id": "acme", "name": "ACME", "kontakte": list(kontakte_), "treffer_ids": ["t1"]}


def eintrag(weg: str = "parallel", gestartet: float = 0, **extra: Any) -> Dict[str, Any]:
    return {"id": "acme", "name": "ACME", "weg": weg, "treffer_id": "t1", "bewerbung_id": "", "gestartet": iso(gestartet),
            "beendet": "", **extra}


def arten(r: Dict[str, Any]) -> List[str]:
    return [s["art"] for s in r["schritte"]]


# ------------------------------------------------------------------ Weg

@pytest.mark.parametrize("typ, initiativ, weg", [
    ("startup", False, "parallel"), ("mittelstand", False, "parallel"), ("forschung", False, "parallel"),
    ("unklar", False, "parallel"), ("", False, "parallel"), ("scaleup", False, "kontakt_zuerst"),
    ("konzern", False, "kontakt_zuerst"), ("big_tech", False, "kontakt_zuerst"), ("beratung", False, "kontakt_zuerst"),
    ("startup", True, "initiativ"), ("konzern", True, "initiativ"),
])
def test_weg_waehlen(typ, initiativ, weg):
    assert ablauf.weg_waehlen(typ, initiativ)[0] == weg


# ------------------------------------------------------------------ Schritte

def test_parallel_ohne_kontakte_beides_sofort():
    r = ablauf.schritte(eintrag(), None, None, JETZT, C)
    assert r["zustand"] == "aktiv" and arten(r) == ["kontakte_finden", "bewerbung_erstellen"]
    assert all(s["auto"] for s in r["schritte"])


def test_kontakt_zuerst_wartet_mit_bewerbung():
    r = ablauf.schritte(eintrag("kontakt_zuerst"), None, None, JETZT, C)
    assert arten(r) == ["kontakte_finden"] and r["frist"] == (JETZT + timedelta(days=4)).date().isoformat()
    r = ablauf.schritte(eintrag("kontakt_zuerst", gestartet=5), None, None, JETZT, C)
    assert "bewerbung_erstellen" in arten(r)


@pytest.mark.parametrize("kontakt, art, auto", [
    (k("anna"), "person_recherchieren", True),
    (k("anna", person=PERSON_OK), "linkedin_entwerfen", True),
    (k("anna", person=PERSON_OK, mail={"text": "x"}), "linkedin_entwerfen", True),
    ({**k("anna", person=PERSON_OK, email=""), "nachrichten": {"notiz": "Hi Anna"}}, "linkedin_vernetzen", False),
])
def test_kette_je_person(kontakt, art, auto):
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(kontakt), None, JETZT, C)
    s = r["schritte"][0]
    assert s["art"] == art and s["auto"] is auto and s["kontakt"] == "anna"


@pytest.mark.parametrize("weg", ["initiativ", "parallel", "kontakt_zuerst"])
def test_immer_linkedin_auch_mit_hunter_und_alter_mail(weg):
    kontakt = k("anna", person=PERSON_OK, mail={"text": "x"}, email="")
    r = ablauf.schritte(eintrag(weg), firma(kontakt), None, JETZT, {**C, "hunter": True})
    assert r["schritte"][0]["art"] == "linkedin_entwerfen" and r["schritte"][0]["auto"]


def test_ohne_aufhaenger_naechste_person_dann_direkt_bewerben():
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", person=PERSON_NEIN), k("ben", prio=2)), None, JETZT, C)
    assert r["schritte"][0]["art"] == "person_recherchieren" and r["schritte"][0]["kontakt"] == "ben"
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", person=PERSON_NEIN), k("ben", prio=2, person=PERSON_NEIN)),
                        None, JETZT, C)
    assert arten(r) == ["bewerbung_erstellen"]  # Kontaktweg zu, also gleich bewerben


def test_abgelegte_und_gesperrte_personen_zaehlen_nicht():
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(k("anna", "abgelegt"), k("ben", prio=2)), None, JETZT, C)
    assert r["schritte"][0]["kontakt"] == "ben"


def test_gemailt_wartet_bis_nachfassen():
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(k("anna", "gemailt", 2), k("ben", prio=2)), None, JETZT, C)
    assert arten(r) == [] and r["frist"] == (JETZT + timedelta(days=4)).date().isoformat()  # Bewerbung vor dem Nachfassen


def test_nachfassen_entwerfen_dann_schicken():
    mail = {"text": "x"}
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", "gemailt", 8, mail=mail)), None, JETZT, C)
    assert r["schritte"][0]["art"] == "nachfassen_entwerfen" and r["schritte"][0]["auto"]
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", "gemailt", 8, mail={**mail, "nachfassen": {"text": "y"}})),
                        None, JETZT, C)
    assert r["schritte"][0]["art"] == "nachfassen_schicken" and not r["schritte"][0]["auto"]


def test_linkedin_kontakt_nachfassen_von_hand():
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", "vernetzt", 8, mail={"text": "alte Mail"})), None, JETZT, C)
    assert r["schritte"][0]["art"] == "linkedin_nachfassen" and not r["schritte"][0]["auto"]


def test_nach_annahme_erst_fehlenden_folgetext_vorbereiten():
    kontakt = {**k("anna", "vernetzt", 8), "nachrichten": {"notiz": "Hi Anna"}}
    r = ablauf.schritte(eintrag("initiativ"), firma(kontakt), None, JETZT, C)
    assert r["schritte"][0]["art"] == "linkedin_entwerfen" and r["schritte"][0]["auto"]
    kontakt["nachrichten"]["nachfassen"] = "Danke fürs Vernetzen!"
    r = ablauf.schritte(eintrag("initiativ"), firma(kontakt), None, JETZT, C)
    assert r["schritte"][0]["art"] == "linkedin_nachfassen" and not r["schritte"][0]["auto"]


def test_ausstehende_anfrage_ohne_nachricht_an_unvernetzte():
    f = firma(k("anna", "angefragt", 8), k("ben", prio=2))
    r = ablauf.schritte(eintrag("initiativ"), f, None, JETZT, C)
    assert arten(r) == ["person_recherchieren"] and r["schritte"][0]["kontakt"] == "ben"


def test_zweite_person_erst_nach_nachfassen():
    r = ablauf.schritte(eintrag("initiativ"), firma(k("anna", "geschrieben", 1, erst=9), k("ben", prio=2)), None, JETZT, C)
    assert r["schritte"][0]["kontakt"] == "ben"


def test_hoechstens_zwei_personen():
    f = firma(k("anna", "geschrieben", 10, erst=20), k("ben", "geschrieben", 9, prio=2, erst=18), k("cem", prio=3))
    r = ablauf.schritte(eintrag("parallel", bewerbung_id="b1"), f, {"status": "abgeschickt"}, JETZT, C)
    assert arten(r) == [] and r["frist"] is None and "Antwort" in r["hinweis"]


def test_antwort_pausiert():
    r = ablauf.schritte(eintrag(), firma(k("anna", "geantwortet", 1)), None, JETZT, C)
    assert r["zustand"] == "pausiert" and arten(r) == ["antwort"]
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), None, {"status": "gespraech"}, JETZT, C)
    assert r["zustand"] == "pausiert"


@pytest.mark.parametrize("status, zustand, art", [
    ("entwurf", "aktiv", "bewerbung_abschicken"), ("abgeschickt", "aktiv", None), ("abgelehnt", "fertig", None),
    ("angebot", "fertig", None), ("zurueckgezogen", "fertig", None),
])
def test_bewerbungsstatus(status, zustand, art):
    f = firma(k("anna", "gemailt", 1))
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), f, {"status": status, "formular": "https://jobs.x/apply"}, JETZT, C)
    assert r["zustand"] == zustand
    assert ([s["art"] for s in r["schritte"] if s["art"].startswith("bewerbung")] or [None])[0] == art
    if art:
        s = next(s for s in r["schritte"] if s["art"] == art)
        assert s["bewerbung"] == "b1" and s["formular"] == "https://jobs.x/apply"


def test_initiativ_bewerbung_nach_frist():
    f = firma(k("anna", "gemailt", 3, erst=3))
    r = ablauf.schritte(eintrag("initiativ", gestartet=3), f, None, JETZT, C)
    assert "bewerbung_erstellen" not in arten(r) and r["frist"] == (JETZT + timedelta(days=4)).date().isoformat()
    f = firma(k("anna", "geschrieben", 7, erst=15))
    r = ablauf.schritte(eintrag("initiativ", gestartet=15), f, None, JETZT, C)
    assert "bewerbung_erstellen" in arten(r)


def test_nach_bewerbung_keine_neuen_personen_ausser_parallel():
    f = firma(k("anna", "geschrieben", 10, erst=20), k("ben", prio=2))
    r = ablauf.schritte(eintrag("initiativ", bewerbung_id="b1"), f, {"status": "abgeschickt"}, JETZT, C)
    assert arten(r) == []
    r = ablauf.schritte(eintrag("parallel", bewerbung_id="b1"), f, {"status": "abgeschickt"}, JETZT, C)
    assert r["schritte"][0]["kontakt"] == "ben"


def test_beendet_und_gesperrt():
    assert ablauf.schritte(eintrag(beendet="von Hand"), None, None, JETZT, C)["zustand"] == "fertig"
    r = ablauf.schritte(eintrag(), None, None, JETZT, {**C, "gesperrt": "aktueller Arbeitgeber"})
    assert r["zustand"] == "gesperrt" and arten(r) == []


# ------------------------------------------------------------------ Speichern, Starten, Sperrliste

def _treffer(typ: str = "", firmentyp: str = "startup") -> str:
    t = quellen.neu_treffer(quelle="ashby", extern_id="acme:1", titel="Founders Associate Intern", firma="ACME",
                            url="https://jobs.ashbyhq.com/acme/1", ort="Berlin")
    t = {**t, "typ": typ} if typ else t
    treffer._schreiben({"treffer": {"k": {**t, "quellen": [], "kategorien": [], "status": "gemerkt", "gefunden": "",
                                          "gesehen": "", "bewertung": {"passung": 80, "firmentyp": firmentyp}}},
                        "laeufe": []})
    return t["id"]


def test_starten_waehlt_weg_und_ist_wiederholbar():
    tid = _treffer(firmentyp="scaleup")
    e = ablauf.starten("ACME", treffer_id=tid)
    assert e["id"] == "acme" and e["weg"] == "kontakt_zuerst" and "Empfehlung" in e["weg_grund"]
    e2 = ablauf.starten("ACME", bewerbung_id="b9")
    assert e2["gestartet"] == e["gestartet"] and e2["bewerbung_id"] == "b9" and e2["treffer_id"] == tid
    assert ablauf.weg_setzen("acme", "parallel")["weg"] == "parallel"
    with pytest.raises(ValueError):
        ablauf.weg_setzen("acme", "irgendwie")


def test_starten_initiativ_aus_firmentreffer():
    tid = _treffer(typ="firma", firmentyp="konzern")
    assert ablauf.starten("ACME", treffer_id=tid)["weg"] == "initiativ"


def test_sperrliste():
    sperrliste.sperren("ACME GmbH", "aktueller Arbeitgeber")
    assert sperrliste.grund("acme") == "aktueller Arbeitgeber"
    with pytest.raises(ValueError, match="gesperrt"):
        ablauf.starten("ACME GmbH")
    sperrliste.entsperren("ACME GmbH")
    assert sperrliste.grund("ACME GmbH") == ""
    with pytest.raises(ValueError):
        sperrliste.sperren(" ", "")


def test_beenden_und_fortsetzen():
    ablauf.starten("ACME")
    assert ablauf.beenden("acme", "kein Interesse")["beendet"] == "kein Interesse"
    assert ablauf.fortsetzen("acme")["beendet"] == ""
    with pytest.raises(KeyError):
        ablauf.beenden("gibtsnicht")


# ------------------------------------------------------------------ Vorbereiten

class Welt:
    """Ersetzt Recherche, Kaltmail und Bewerbung durch schnelle Fakes, die kontakte.json wie echt fortschreiben."""

    def __init__(self, monkeypatch, limit_bei: str = "", fehler_bei: str = ""):
        self.log: List[str] = []
        self.limit_bei, self.fehler_bei = limit_bei, fehler_bei
        monkeypatch.setattr(kontakte, "recherchieren", self.recherchieren)
        monkeypatch.setattr(kaltmail, "recherchieren", self.person)
        monkeypatch.setattr(kontakte, "nachrichten", self.entwerfen)
        monkeypatch.setattr(bewertung, "bewerbung_erstellen", self.bewerbung)
        monkeypatch.setattr(pipeline, "meta", lambda bid: {"status": "entwurf", "firma": "ACME"})

    def _pruefen(self, was: str, name: str) -> None:
        self.log.append(f"{was}:{name}")
        if self.limit_bei == was:
            raise llm.LimitErreicht("Limit")
        if self.fehler_bei == f"{was}:{name}":
            raise ValueError("kaputt")

    def recherchieren(self, name, fp=lambda _: None, treffer_id=None):
        self._pruefen("kontakte", name)
        fid = name.lower()
        kontakte._schreiben({**kontakte.laden(), fid: {"id": fid, "name": name, "domain": "x.de", "treffer_ids": [treffer_id],
                                                        "kontakte": [k("anna"), k("ben", prio=2)]}})
        return kontakte.laden()[fid]

    def person(self, fid, kid, fp=lambda _: None):
        self._pruefen("person", fid)
        return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "person": PERSON_OK})

    def entwerfen(self, fid, kid, fp=lambda _: None):
        self._pruefen("linkedin", fid)
        return kontakte._kontakt_aendern(fid, kid, lambda x: {**x, "nachrichten": {"notiz": "hallo"}})

    def bewerbung(self, tid, fp=lambda _: None, kontakt=None):
        self._pruefen("bewerbung", tid)
        return "b-" + tid[:4]


def test_vorbereiten_laeuft_bis_zu_den_handgriffen(monkeypatch):
    w = Welt(monkeypatch)
    tid = _treffer(firmentyp="startup")
    ablauf.starten("ACME", treffer_id=tid)
    r = ablauf_lauf.vorbereiten()
    assert w.log == ["kontakte:ACME", "person:acme", "linkedin:acme", "person:acme", "linkedin:acme", f"bewerbung:{tid}"]
    assert r["erledigt"] == 6 and not r["angehalten"]
    e = ablauf.laden()["firmen"]["acme"]
    assert e["bewerbung_id"] == "b-" + tid[:4]
    offen = arten(ablauf.uebersicht(JETZT)["firmen"][0])
    assert offen == ["linkedin_vernetzen", "bewerbung_abschicken"]


def test_vorbereiten_haelt_beim_limit_an(monkeypatch):
    w = Welt(monkeypatch, limit_bei="person")
    ablauf.starten("ACME", treffer_id=_treffer())
    r = ablauf_lauf.vorbereiten()
    assert r["angehalten"] and w.log == ["kontakte:ACME", "person:acme"]


def test_vorbereiten_fehler_trifft_nur_eine_firma(monkeypatch):
    w = Welt(monkeypatch, fehler_bei="kontakte:ACME")
    ablauf.starten("ACME", treffer_id=_treffer())
    ablauf.starten("Beta", weg="initiativ")
    r = ablauf_lauf.vorbereiten()
    assert "kontakte:Beta" in w.log and r["fehler"] == 1
    assert "kaputt" in ablauf.laden()["firmen"]["acme"]["fehler"]


def test_initiativ_bewerbung_ueber_initiativ_ablauf(monkeypatch):
    aufrufe = []
    monkeypatch.setattr(initiativ_ablauf, "ablauf", lambda name, website, fp=None, verfuegbarkeit="", ausser=():
                        aufrufe.append((name, website, tuple(ausser))) or ("b-init", "Mail-Entwurf liegt bereit."))
    monkeypatch.setattr(pipeline, "meta", lambda bid: {"status": "entwurf", "firma": "ACME"})
    tid = _treffer(typ="firma")
    ablauf.starten("ACME", treffer_id=tid)
    kontakte._schreiben({"acme": {"id": "acme", "name": "ACME", "kontakte": [k("anna", "geschrieben", 7, erst=15)]}})
    ablauf._aendern("acme", lambda e: {**e, "gestartet": iso(15)})
    ablauf_lauf.vorbereiten()
    assert aufrufe == [("ACME", "https://jobs.ashbyhq.com/acme/1", ("anna",))]
    assert ablauf.laden()["firmen"]["acme"]["bewerbung_id"] == "b-init"


def test_kaltmail_verweigert_gesperrte_firma(monkeypatch):
    kontakte._schreiben({"acme": {"id": "acme", "name": "ACME", "kontakte": [k("anna", person=PERSON_OK)]}})
    sperrliste.sperren("ACME", "Arbeitgeber")
    with pytest.raises(ValueError, match="gesperrt"):
        kaltmail.entwerfen("acme", "anna", "coffee")


# ------------------------------------------------------------------ Endpunkte

def test_endpunkte(monkeypatch):
    import time

    from fastapi.testclient import TestClient

    from cvpipe import jobs, server
    w = Welt(monkeypatch)
    c = TestClient(server.app)
    assert c.get("/api/ablauf").json()["firmen"] == []
    assert c.post("/api/ablauf/start", json={"firma": " "}).status_code == 400
    tid = _treffer(firmentyp="startup")
    e = c.post("/api/ablauf/start", json={"firma": "ACME", "treffer_id": tid}).json()
    assert e["weg"] == "parallel"
    assert c.put("/api/ablauf/weg", json={"firma": "acme", "weg": "quer"}).status_code == 400
    assert c.put("/api/ablauf/weg", json={"firma": "nix", "weg": "parallel"}).status_code == 404
    jid = c.post("/api/ablauf/vorbereiten", json={"firma": "acme"}).json()["job"]
    for _ in range(200):
        if jobs.JOBS[jid]["status"] != "laeuft":
            break
        time.sleep(0.02)
    assert jobs.JOBS[jid]["ergebnis"]["erledigt"] == 6 and len(w.log) == 6
    u = c.get("/api/ablauf").json()
    assert u["heute"] == 2 and u["firmen"][0]["schritte"][0]["art"] == "linkedin_vernetzen"
    assert c.post("/api/ablauf/beenden", json={"firma": "acme", "grund": "passt nicht"}).json()["beendet"] == "passt nicht"
    assert c.post("/api/ablauf/sperren", json={"name": "Beta AG", "grund": "Arbeitgeber"}).json()["gesperrt"][0]["name"] == "Beta AG"
    assert c.post("/api/ablauf/start", json={"firma": "Beta"}).status_code == 400
    assert c.post("/api/ablauf/entsperren", json={"name": "Beta"}).json()["gesperrt"] == []


def test_fertige_bewerbung_wartet_bei_kontakt_zuerst():
    r = ablauf.schritte(eintrag("kontakt_zuerst", bewerbung_id="b1"), None, {"status": "entwurf"}, JETZT, C)
    assert arten(r) == ["kontakte_finden"] and r["frist"] == (JETZT + timedelta(days=4)).date().isoformat()
    r = ablauf.schritte(eintrag("kontakt_zuerst", gestartet=4, bewerbung_id="b1"), None, {"status": "entwurf"}, JETZT, C)
    assert "bewerbung_abschicken" in arten(r)


def test_starten_merkt_verfuegbarkeit():
    e = ablauf.starten("ACME", weg="initiativ", verfuegbarkeit="ab Februar 2027 für 6 Monate")
    assert e["verfuegbarkeit"] == "ab Februar 2027 für 6 Monate"
    assert ablauf.starten("ACME")["verfuegbarkeit"] == "ab Februar 2027 für 6 Monate"


def test_sperrliste_falsches_format_meldet_sich():
    suchprofil.SUCHE.mkdir(parents=True, exist_ok=True)
    (suchprofil.SUCHE / "sperrliste.json").write_text("[]", encoding="utf-8")
    with pytest.raises(ValueError, match="falsche Format"):
        sperrliste.liste()
    (suchprofil.SUCHE / "sperrliste.json").write_text('{"firmen": [{"name": "Beta AG"}]}', encoding="utf-8")
    assert sperrliste.grund("Beta") == "gesperrt"  # Eintrag ohne Schlüssel, von Hand ergänzt


def test_zwei_entwuerfe_aus_reserve_ohne_zweite_sendeaufgabe(monkeypatch):
    w = Welt(monkeypatch)
    ablauf.starten("ACME", weg="kontakt_zuerst")
    kontakte._schreiben({"acme": firma(k("anna", person=PERSON_NEIN), k("ben", prio=2),
                                       k("cara", prio=3), k("dan", prio=3))})
    assert ablauf_lauf.vorbereiten()["erledigt"] == 4
    personen = kontakte.laden()["acme"]["kontakte"]
    assert [p["id"] for p in personen if p.get("nachrichten")] == ["ben", "cara"]
    assert "person" not in personen[-1]
    assert len(w.log) == 4
    assert ablauf_lauf.vorbereiten()["erledigt"] == 0
    assert arten(ablauf.uebersicht()["firmen"][0]) == ["linkedin_vernetzen"]


@pytest.mark.parametrize("konfiguriert, parallel_firmen", [(None, 2), (15, 15)])
def test_vorbereitung_zeigt_laufende_firmen_und_stoppt_bei_limit(monkeypatch, konfiguriert, parallel_firmen):
    import threading
    import time

    from fastapi.testclient import TestClient
    from cvpipe import jobs, server

    konfig = {} if konfiguriert is None else {"ablauf": {"parallel_firmen": konfiguriert}}
    monkeypatch.setattr(ablauf_lauf.db, "config", lambda: konfig)
    start = threading.Barrier(parallel_firmen + 1)
    weiter = threading.Event()
    namen = []

    def recherche(name, fp, treffer_id=None):
        namen.append(name)
        fp("Quellen prüfen")
        start.wait(timeout=5)
        weiter.wait(timeout=5)
        raise llm.LimitErreicht("Kontingent erschöpft")

    monkeypatch.setattr(kontakte, "recherchieren", recherche)
    firmen = [f"Firma {i:02}" for i in range(parallel_firmen + 1)]
    for name in firmen:
        ablauf.starten(name)
    c = TestClient(server.app)
    jid = c.post("/api/ablauf/vorbereiten", json={"firma": ""}).json()["job"]
    try:
        start.wait(timeout=5)
        status = c.get("/api/ki/anbieter").json()
        assert {f["name"] for f in status["firmen"]} == set(firmen[:parallel_firmen])
        assert all(f["text"] == "Quellen prüfen" for f in status["firmen"])
        assert any(j["id"] == jid and j["art"] == "vorbereiten" for j in status["jobs"])
        assert c.post("/api/ablauf/vorbereiten", json={"firma": ""}).status_code == 409
    finally:
        weiter.set()
    for _ in range(100):
        if jobs.JOBS[jid]["status"] != "laeuft":
            break
        time.sleep(0.02)
    assert jobs.JOBS[jid]["ergebnis"]["angehalten"] == "Kontingent erschöpft"
    assert sorted(namen) == firmen[:parallel_firmen]
    assert not ablauf_lauf.aktiv() and not any(j["id"] == jid for j in jobs.aktiv())


def test_verfuegbarkeit_aus_der_ausschreibung(monkeypatch, tmp_path):
    import json
    from cvpipe import prompts_kontakte, warteschlange
    monkeypatch.setattr(pipeline, "meta", lambda bid: {"rolle": "Robotics Intern (Winter 2027)"})
    monkeypatch.setattr(pipeline, "ordner", lambda bid: tmp_path)
    (tmp_path / "stelle.json").write_text(json.dumps({"ort": "Boston", "rahmen": "Januar bis April"}))
    stelle = kontakte.stelle_im_ablauf({"bewerbung_id": "b1"})
    text = prompts_kontakte._stellen_text([stelle])
    assert "Winter 2027" in text and "Boston" in text and "Januar bis April" in text
    assert warteschlange.verfuegbarkeit_aus_notiz("Praktikum, verfügbar Winter 2027") == "Winter 2027"


def test_fertige_notiz_ohne_aufhaenger_wird_trotzdem_eingeladen():
    """Ohne belegten Aufhänger schreibt der Ablauf selbst keine Notiz. Liegt aber eine Notiz vor (von Hand oder per Knopf
    „Notiz schreiben“), ist das eine bewusste Entscheidung: dann steht die Einladung in Heute."""
    ohne = {**k("anna", person=PERSON_NEIN, email=""), "nachrichten": {"notiz": "Hi Anna, ich interessiere mich für ACME."}}
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(ohne), None, JETZT, C)
    assert arten(r) == ["linkedin_vernetzen"]
    # ohne Notiz bleibt es bei der Regel: direkt zur Bewerbung
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(k("anna", person=PERSON_NEIN, email="")), None, JETZT, C)
    assert arten(r) == ["bewerbung_erstellen"]


def test_fertige_kaltmail_hat_vorrang_vor_linkedin():
    """Adresse und Kaltmail haben schon Hunter-Credits und KI gekostet: dann die Mail schicken statt auf LinkedIn
    einzuladen, auch wenn LinkedIn wieder frei ist."""
    mail = {"betreff": "x", "text": "y", "datei": "acme_anna.eml"}
    anna = {**k("anna", person=PERSON_NEIN, mail=mail), "email_quelle": "dienst"}
    ben = {**k("ben", prio=2, person=PERSON_OK, email=""), "nachrichten": {"notiz": "Hi Ben"}}
    r = ablauf.schritte(eintrag("kontakt_zuerst"), firma(ben, anna), None, JETZT, C)
    assert arten(r) == ["kaltmail_schicken"] and r["schritte"][0]["kontakt"] == "anna"
    # ohne Adresse oder ohne fertige Datei bleibt es bei LinkedIn
    ohne_adresse = {**anna, "email": ""}
    assert arten(ablauf.schritte(eintrag("kontakt_zuerst"), firma(ben, ohne_adresse), None, JETZT, C)) == ["linkedin_vernetzen"]
    ohne_datei = {**anna, "kaltmail": {"betreff": "x", "text": "y"}}
    assert arten(ablauf.schritte(eintrag("kontakt_zuerst"), firma(ben, ohne_datei), None, JETZT, C)) == ["linkedin_vernetzen"]
    # nach dem Abschicken: abwarten, keine zusätzliche LinkedIn-Einladung
    gemailt = {**anna, "status": "gemailt", "verlauf": [*anna["verlauf"], {"status": "gemailt", "zeit": iso(1), "notiz": ""}]}
    assert "linkedin_vernetzen" not in arten(ablauf.schritte(eintrag("kontakt_zuerst"), firma(ben, gemailt), None, JETZT, C))


def test_formular_in_arbeit_bleibt_bis_fertig_ausgeblendet():
    f = firma(k("anna", "gemailt", 1))
    bew = {"status": "entwurf", "formular": "https://jobs.x/apply", "formular_stand": {"status": "bereit", "in_arbeit": True}}
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), f, bew, JETZT, C)
    assert "bewerbung_abschicken" not in arten(r) and r["zustand"] == "aktiv"
    fertig = {**bew, "formular_stand": {"status": "bereit"}}
    assert "bewerbung_abschicken" in arten(ablauf.schritte(eintrag(bewerbung_id="b1"), f, fertig, JETZT, C))


@pytest.mark.parametrize("stand, fertig", [
    ({"status": "bereit", "werte": [{"art": "datei", "datei": "lebenslauf", "wert": ""}]}, True),
    ({"status": "bereit", "werte": [{"art": "langtext", "wert": "Weil ..."}]}, True),  # nur Fragen, kein Upload
    ({"status": "bereit", "werte": [{"art": "email", "wert": "a@b.de"}]}, False),  # nur die Anmeldung davor (join.com)
    ({"status": "bereit", "werte": [{"art": "langtext", "wert": ""}]}, False),
    ({"status": "pruefung", "werte": [{"art": "datei", "datei": "lebenslauf"}]}, False),
    ({"status": "kein_formular"}, False), ({}, False), (None, False),
])
def test_bewerbung_nennt_ausgefuelltes_formular(stand, fertig):
    bew = {"status": "entwurf", "quelle": "https://jobs.x/1", "formular_stand": stand}
    r = ablauf.schritte(eintrag(bewerbung_id="b1"), None, bew, JETZT, C)
    s = next(s for s in r["schritte"] if s["art"] == "bewerbung_abschicken")
    assert s["formular_fertig"] is fertig


def test_beendete_firma_faengt_beim_neuen_einreihen_neu_an():
    ablauf.starten("ACME", bewerbung_id="alt", weg="kontakt_zuerst")
    ablauf._aendern("acme", lambda e: {**e, "beendet": "Stelle aussortiert"})
    e = ablauf.starten("ACME", bewerbung_id="neu", verfuegbarkeit="ab sofort")
    assert e["beendet"] == "" and e["bewerbung_id"] == "neu"
    ablauf._aendern("acme", lambda e: {**e, "beendet": "Stelle aussortiert"})
    assert ablauf.starten("ACME", weg="initiativ")["bewerbung_id"] == ""  # sonst entstünde keine Initiativbewerbung
