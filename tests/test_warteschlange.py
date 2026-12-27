"""Warteschlange: Links einfügen (Oberfläche und Datei), Doppelte erkennen, abarbeiten mit Lebenslauf-Übernahme."""
from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import pytest

from cvpipe import ablauf, anschreiben, db, llm, llm_codex, pipeline, prompts, warteschlange


@pytest.fixture
def ordner(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path / "bewerbungen")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    (tmp_path / "bewerbungen").mkdir()
    return tmp_path


def _bew(root, bid, sprache="en", quelle="", keywords=("supply", "chain"), version=2):
    o = root / "bewerbungen" / bid
    o.mkdir(parents=True)
    (o / "meta.json").write_text(json.dumps({"id": bid, "firma": bid.split("_")[2], "rolle": "Supply Chain Intern",
                                             "sprache": sprache, "version": version, "quelle": quelle, "status": "abgeschickt"}), encoding="utf-8")
    (o / "stelle.json").write_text(json.dumps({"rolle": "Supply Chain Intern", "keywords": list(keywords), "art": "Praktikum"}), encoding="utf-8")
    (o / f"v{version}.json").write_text(json.dumps({"headline": "X", "abschnitte": []}), encoding="utf-8")
    return o


def test_hinzufuegen_doppelte_und_datei(ordner):
    _bew(ordner, "2026-12-01_1000_Apple_GSM", quelle="https://jobs.apple.com/x?team=OPMFG")
    r = warteschlange.hinzufuegen("https://www.jobs.apple.com/x/?team=OPMFG&utm_source=li\nhttps://a.io/job/1 # Notiz\nkein link\nhttps://a.io/job/1/")
    assert r["neu"] == 1 and len(r["doppelt"]) == 2
    (ordner / "warteschlange.txt").write_text("https://b.io/jobs/7\n", encoding="utf-8")
    d = warteschlange.laden()
    assert [e["url"] for e in d["eintraege"]] == ["https://a.io/job/1", "https://b.io/jobs/7"]
    assert d["eintraege"][0]["notiz"] == "Notiz" and d["eintraege"][1]["quelle"] == "datei"
    assert (ordner / "warteschlange.txt").read_text(encoding="utf-8") == ""


def test_abarbeiten_mit_fehler_laeuft_weiter(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        if url.endswith("1"):
            raise ValueError("Seite nicht ladbar")
        _bew(ordner, "2026-12-11_1700_Neu_X")
        return "2026-12-11_1700_Neu_X"
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    assert warteschlange.abarbeiten() == {"fertig": 1, "fehler": 1, "angehalten": ""}
    e = {x["url"]: x for x in warteschlange.laden()["eintraege"]}
    assert e["https://a.io/1"]["status"] == "fehler" and "ladbar" in e["https://a.io/1"]["fehler"]
    assert e["https://a.io/2"]["status"] == "fertig" and e["https://a.io/2"]["bewerbung"] == "2026-12-11_1700_Neu_X"
    a = ablauf.laden()["firmen"]["neu"]  # fertige Bewerbung bekommt einen Ablauf
    assert a["bewerbung_id"] == "2026-12-11_1700_Neu_X" and a["weg"] == "parallel"


def test_15_links_parallel_und_kontingentstopp(ordner, monkeypatch):
    (ordner / "config.yaml").write_text("warteschlange:\n  parallel_links: 15\n", encoding="utf-8")
    urls = [f"https://a.io/{i}" for i in range(17)]
    warteschlange.hinzufuegen("\n".join(urls))
    vorhanden = warteschlange.laden()["eintraege"]
    warteschlange._aendern(vorhanden[-1]["id"], status="fehler", fehler="Vorheriger Fehler")
    parallel = threading.Barrier(16)
    weiter = threading.Event()
    limit_behandelt = threading.Event()
    alter_limit_handler = warteschlange._limit_behandeln

    def limit_handler(eintrag, fehler):
        fertig = alter_limit_handler(eintrag, fehler)
        limit_behandelt.set()
        return fertig

    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        parallel.wait(timeout=5)
        assert weiter.wait(timeout=5)
        if url == urls[0]:
            raise llm.LimitErreicht("Kontingent erschöpft")
        assert limit_behandelt.wait(timeout=5)
        bid, _, _, _ = pipeline._anlegen(url, "Teststelle " * 20, "en", fp)
        return bid

    class FesteZeit(datetime):
        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 15, 12, tzinfo=tz)

    monkeypatch.setattr(pipeline, "_llm", lambda *a, **k: {"firma": "Acme", "rolle": "Analyst", "sprache": "en"})
    monkeypatch.setattr(pipeline, "datetime", FesteZeit)
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    monkeypatch.setattr(warteschlange, "_limit_behandeln", limit_handler)
    with ThreadPoolExecutor(max_workers=1) as pool:
        lauf = pool.submit(warteschlange.abarbeiten)
        try:
            parallel.wait(timeout=5)
            warteschlange.erneut(vorhanden[0]["id"])
            aktiv = warteschlange.laden()["eintraege"]
            assert [e["url"] for e in aktiv if e["status"] == "laeuft"] == urls[:15]
        finally:
            weiter.set()
        assert lauf.result(timeout=10) == {"fertig": 14, "fehler": 0, "angehalten": "Kontingent erschöpft"}

    eintraege = warteschlange.laden()["eintraege"]
    assert eintraege[0]["status"] == eintraege[15]["status"] == "wartet"
    assert eintraege[16]["fehler"] == "Vorheriger Fehler" and eintraege[16]["status"] == "fehler"
    bewerbungen = {e["bewerbung"] for e in eintraege if e["status"] == "fertig"}
    assert len(bewerbungen) == 14
    assert {pipeline.meta(bid)["quelle"] for bid in bewerbungen} == set(urls[1:15])


def test_bewerbung_aus_vorlage_uebernimmt_lebenslauf(ordner, monkeypatch):
    _bew(ordner, "2026-12-01_1000_Apple_GSM")
    _bew(ordner, "2026-12-02_1000_Bosch_DE", sprache="de")
    monkeypatch.setattr(pipeline, "_llm", lambda schritt, *a, **k: {
        "analyse": {"firma": "Flugpost", "rolle": "Supply Chain Intern", "sprache": "en", "keywords": ["supply", "chain"],
                    "anschreiben_gefordert": "optional"},
        "abgleich": {"bewerbung": "2026-12-01_1000_Apple_GSM", "begruendung": "gleich", "passung": 70,
                     "empfehlung": "bewerben", "fazit": "passt"}}[schritt])
    gerendert, erstellt = [], []
    monkeypatch.setattr(pipeline, "_rendern_und_einpassen", lambda o, m, cv, st, fp: gerendert.append((m.get("cv_von"), cv["headline"])))
    monkeypatch.setattr(pipeline, "_cv_erstellen", lambda *a: erstellt.append(1))
    monkeypatch.setattr(anschreiben, "erstellen", lambda *a: erstellt.append("as"))
    monkeypatch.setattr(db, "stationen", lambda nur_aktiv=False: {})
    bid = pipeline.bewerbung_aus_vorlage(text="x" * 200)
    assert gerendert == [({"bewerbung": "2026-12-01_1000_Apple_GSM", "version": 2}, "X")]
    assert erstellt == []  # kein neuer Lebenslauf, kein Anschreiben (nur optional)
    assert pipeline.meta(bid)["passung"]["score"] == 70
    kand = pipeline.vorlagen_kandidaten({"keywords": ["supply"]}, "en")
    assert [k["bewerbung"] for k in kand] == ["2026-12-01_1000_Apple_GSM", bid] or kand[0]["bewerbung"] == "2026-12-01_1000_Apple_GSM"
    assert "Supply Chain" in prompts.vorlage_waehlen({"rolle": "R"}, kand)


def test_limit_haelt_an_und_raeumt_halbe_bewerbung_weg(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2\nhttps://a.io/3")
    aufgerufen = []
    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        aufgerufen.append(url)
        if url.endswith("1"):
            _bew(ordner, "2026-12-11_1700_Erst_X")
            return "2026-12-11_1700_Erst_X"
        _bew(ordner, "2026-12-11_1701_Halb_X")
        raise llm.LimitErreicht("Claude-Limit erreicht: resets 5pm", bewerbung="2026-12-11_1701_Halb_X")
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    r = warteschlange.abarbeiten()
    assert r["fertig"] == 1 and r["fehler"] == 0 and "5pm" in r["angehalten"]
    assert aufgerufen == ["https://a.io/1", "https://a.io/2"]  # Link 3 wird gar nicht erst versucht
    e = {x["url"]: x for x in warteschlange.laden()["eintraege"]}
    assert e["https://a.io/2"]["status"] == "wartet" and "Limit" in e["https://a.io/2"]["hinweis"]
    assert e["https://a.io/3"]["status"] == "wartet"
    assert not (ordner / "bewerbungen" / "2026-12-11_1701_Halb_X").exists()
    assert (ordner / "bewerbungen" / "_papierkorb" / "2026-12-11_1701_Halb_X").exists()
    assert not warteschlange.LAEUFT.is_set()


def test_limit_beim_anschreiben_behaelt_lebenslauf(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        _bew(ordner, "2026-12-11_1700_Neu_X")
        raise llm.LimitErreicht("Limit", bewerbung="2026-12-11_1700_Neu_X", cv_fertig=True)
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    r = warteschlange.abarbeiten()
    assert r["fertig"] == 1 and r["angehalten"]
    e = {x["url"]: x for x in warteschlange.laden()["eintraege"]}
    assert e["https://a.io/1"]["status"] == "fertig" and e["https://a.io/1"]["bewerbung"] == "2026-12-11_1700_Neu_X"
    assert "Anschreiben" in e["https://a.io/1"]["hinweis"]
    assert e["https://a.io/2"]["status"] == "wartet"
    assert (ordner / "bewerbungen" / "2026-12-11_1700_Neu_X").exists()


def test_codex_fuehrt_warteschlange_nach_limit_beim_anschreiben_fort(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    monkeypatch.setattr(llm, "_claude_bis", 0.0)
    monkeypatch.setattr(llm, "_wechsel", {"anbieter": "claude", "id": "", "meldung": ""})
    monkeypatch.setattr(warteschlange, "_ablauf_starten", lambda *a: None)
    monkeypatch.setattr(pipeline, "vorlagen_kandidaten", lambda *a, **k: [])
    schritte = []

    def anlegen(url, *args):
        nr = url[-1]
        bid = f"2026-12-11_170{nr}_Firma_X"
        ziel = _bew(ordner, bid)
        return bid, ziel, pipeline.meta(bid), {"anschreiben_gefordert": "pflicht"}

    def cv(ziel, *_):
        llm.aufrufen("Lebenslauf", {}, "")
        (ziel / "lebenslauf.txt").write_text("fertig")

    def anschreiben_erstellen(bid, *_):
        assert (pipeline.ordner(bid) / "lebenslauf.txt").read_text() == "fertig"
        llm.aufrufen("Anschreiben", {}, "")
        (pipeline.ordner(bid) / "anschreiben.txt").write_text("fertig")

    def claude(prompt, *_):
        schritte.append(("claude", prompt))
        if prompt == "Anschreiben":
            raise llm.ClaudeKontingent("Weekly limit reached")
        return {"ok": True}

    def codex(prompt, *args, **kwargs):
        schritte.append(("codex", prompt))
        args[-1]("test-modell")
        return {"ok": True}

    monkeypatch.setattr(pipeline, "_anlegen", anlegen)
    monkeypatch.setattr(pipeline, "_cv_erstellen", cv)
    monkeypatch.setattr(anschreiben, "erstellen", anschreiben_erstellen)
    monkeypatch.setattr(llm, "_claude_aufrufen", claude)
    monkeypatch.setattr(llm_codex, "aufrufen", codex)
    assert warteschlange.abarbeiten() == {"fertig": 2, "fehler": 0, "angehalten": ""}
    assert schritte == [("claude", "Lebenslauf"), ("claude", "Anschreiben"), ("codex", "Anschreiben"),
                        ("codex", "Lebenslauf"), ("codex", "Anschreiben")]
    assert len(list((ordner / "bewerbungen").glob("*/anschreiben.txt"))) == 2
    assert llm.anbieterstatus()["anbieter"] == "codex"


def _analyse_fake(monkeypatch, abgleich):
    def fake(schritt, *a, **k):
        if schritt == "analyse":
            return {"firma": "Flugpost", "rolle": "Supply Chain Intern", "sprache": "en", "keywords": ["supply", "chain"],
                    "anschreiben_gefordert": "pflicht"}
        return abgleich()
    monkeypatch.setattr(pipeline, "_llm", fake)
    monkeypatch.setattr(db, "stationen", lambda nur_aktiv=False: {})


def test_aus_vorlage_limit_im_abgleich_erstellt_nicht_neu(ordner, monkeypatch):
    _bew(ordner, "2026-12-01_1000_Apple_GSM")
    def abgleich():
        raise llm.LimitErreicht("Limit")
    _analyse_fake(monkeypatch, abgleich)
    erstellt = []
    monkeypatch.setattr(pipeline, "_cv_erstellen", lambda *a: erstellt.append(1))
    with pytest.raises(llm.LimitErreicht) as e:
        pipeline.bewerbung_aus_vorlage(text="x" * 200)
    assert erstellt == [] and e.value.bewerbung and not e.value.cv_fertig


def test_aus_vorlage_limit_im_anschreiben(ordner, monkeypatch):
    _analyse_fake(monkeypatch, lambda: {})
    monkeypatch.setattr(pipeline, "_cv_erstellen", lambda *a: None)
    def ans(*a):
        raise llm.LimitErreicht("Limit")
    monkeypatch.setattr(anschreiben, "erstellen", ans)
    with pytest.raises(llm.LimitErreicht) as e:
        pipeline.bewerbung_aus_vorlage(text="x" * 200)
    assert e.value.cv_fertig and e.value.bewerbung
    assert any("Anschreiben" in w for w in pipeline.meta(e.value.bewerbung)["warnungen"])


def test_verfuegbarkeit_aus_notiz():
    f = warteschlange.verfuegbarkeit_aus_notiz
    assert f("Greifwerk Strategy, verfügbar ab Februar 2027 für 6 Monate") == "ab Februar 2027 für 6 Monate"
    assert f("Verfügbar ab Juni 2027 für 3 Monate; Achtung Visum") == "ab Juni 2027 für 3 Monate"
    assert f("nur eine Notiz") == ""


def test_abarbeiten_gibt_verfuegbarkeit_weiter(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1 # Humanoid AG, verfügbar ab Februar 2027 für 6 Monate\nhttps://a.io/2")
    gesehen = []
    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        gesehen.append(verfuegbarkeit)
        bid = "2026-12-11_1700_Neu_X" + url[-1]
        _bew(ordner, bid)
        return bid
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    warteschlange.abarbeiten()
    assert gesehen == ["ab Februar 2027 für 6 Monate", ""]


def test_aus_vorlage_speichert_verfuegbarkeit(ordner, monkeypatch):
    _analyse_fake(monkeypatch, lambda: {})
    monkeypatch.setattr(pipeline, "_cv_erstellen", lambda *a: None)
    monkeypatch.setattr(anschreiben, "erstellen", lambda *a: None)
    bid = pipeline.bewerbung_aus_vorlage(text="x" * 200, verfuegbarkeit="ab Februar 2027 für 6 Monate")
    assert pipeline.meta(bid)["verfuegbarkeit"] == "ab Februar 2027 für 6 Monate"


def test_lead_aendern_setzt_verfuegbarkeit(ordner):
    _bew(ordner, "2026-12-01_1000_Apple_GSM")
    m = pipeline.lead_aendern("2026-12-01_1000_Apple_GSM", {"art": "portal", "details": ""}, "", verfuegbarkeit=" ab Mai 2027 für 3 Monate ")
    assert m["verfuegbarkeit"] == "ab Mai 2027 für 3 Monate"
    m = pipeline.lead_aendern("2026-12-01_1000_Apple_GSM", {"art": "portal", "details": ""}, "")
    assert m["verfuegbarkeit"] == "ab Mai 2027 für 3 Monate"  # ohne Angabe bleibt sie


def test_login_fehler_haelt_an_ohne_rote_eintraege(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        raise llm.LimitErreicht(llm.ANMELDUNG_TEXT + ": Failed to authenticate")
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    r = warteschlange.abarbeiten()
    assert r["fehler"] == 0 and r["angehalten"].startswith("Claude nicht angemeldet")
    e = warteschlange.laden()["eintraege"]
    assert [x["status"] for x in e] == ["wartet", "wartet"]
    assert "nicht angemeldet" in e[0]["hinweis"]


def test_alle_fehler_auf_einmal_erneut(ordner):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2\nhttps://a.io/3")
    ids = [x["id"] for x in warteschlange.laden()["eintraege"]]
    warteschlange._aendern(ids[0], status="fehler", fehler="kaputt")
    warteschlange._aendern(ids[1], status="fehler", fehler="kaputt")
    warteschlange._aendern(ids[2], status="fertig")
    assert warteschlange.alle_erneut() == 2
    status = [(x["status"], x["fehler"]) for x in warteschlange.laden()["eintraege"]]
    assert status == [("wartet", ""), ("wartet", ""), ("fertig", "")]
    assert warteschlange.alle_erneut() == 0


def test_einzeln_aus_dialog_ohne_ki_und_mit_kontakt(ordner, monkeypatch):
    monkeypatch.setattr(pipeline, "_llm", lambda *a, **k: pytest.fail("Einreihen darf keine KI aufrufen"))
    r = warteschlange.einzeln("https://a.io/job/9", lead={"art": "empfehlung", "details": "Anna Muster, anna@a.io"},
                              hinweise="Anna kennt mich vom Event", sprache="en", anschreiben="immer")
    assert r == {"neu": 1, "doppelt": []}
    assert warteschlange.einzeln("https://a.io/job/9/")["neu"] == 0
    assert warteschlange.einzeln(text="Stellentext " * 20)["neu"] == 1
    with pytest.raises(ValueError):
        warteschlange.einzeln(text="zu kurz")
    gesehen = []
    def bewerbung(url, fp, anschreiben, verfuegbarkeit="", **extra):
        gesehen.append((url, anschreiben, extra))
        bid = f"2026-12-17_1000_Neu_X{len(gesehen)}"
        _bew(ordner, bid)
        return bid
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    assert warteschlange.abarbeiten(anschreiben="auto")["fertig"] == 2
    assert gesehen[0] == ("https://a.io/job/9", "immer", {"lead": {"art": "empfehlung", "details": "Anna Muster, anna@a.io"},
                                                           "hinweise": "Anna kennt mich vom Event", "sprache": "en"})
    assert gesehen[1][0] == "" and gesehen[1][1] == "auto" and gesehen[1][2] == {"text": "Stellentext " * 20}


def test_aus_vorlage_uebernimmt_hinweise_und_sprache(ordner, monkeypatch):
    _analyse_fake(monkeypatch, lambda: {})
    monkeypatch.setattr(pipeline, "_cv_erstellen", lambda *a: None)
    bid = pipeline.bewerbung_aus_vorlage(text="x" * 200, anschreiben="nie", hinweise="über Anna", sprache="en",
                                         lead={"art": "empfehlung", "details": "Anna"})
    m = pipeline.meta(bid)
    assert m["hinweise"] == "über Anna" and m["sprache"] == "en" and m["lead"]["art"] == "empfehlung"


def test_firma_wird_direkt_nach_der_stelle_vorbereitet(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    def bewerbung(url, fp, anschreiben, verfuegbarkeit="", **extra):
        bid = "2026-12-11_1700_Neu_X" + url[-1]
        _bew(ordner, bid)
        return bid
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    reihenfolge = []
    monkeypatch.setattr(ablauf, "starten", lambda name, **k: reihenfolge.append(("ablauf", k["bewerbung_id"])) or {"id": "neu", "weg": "parallel"})
    from cvpipe import ablauf_lauf
    monkeypatch.setattr(ablauf_lauf, "firma_vorbereiten",
                        lambda fid, fp, stopp: reihenfolge.append(("vorbereiten", fid)) or {"erledigt": 3, "fehler": 0, "angehalten": ""})
    assert warteschlange.abarbeiten()["fertig"] == 2
    assert reihenfolge == [("ablauf", "2026-12-11_1700_Neu_X1"), ("vorbereiten", "neu"),
                           ("ablauf", "2026-12-11_1700_Neu_X2"), ("vorbereiten", "neu")]


def test_limit_beim_vorbereiten_haelt_die_warteschlange_an(ordner, monkeypatch):
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2")
    def bewerbung(url, fp, anschreiben, verfuegbarkeit="", **extra):
        bid = "2026-12-11_1700_Neu_X" + url[-1]
        _bew(ordner, bid)
        return bid
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    from cvpipe import ablauf_lauf
    monkeypatch.setattr(ablauf_lauf, "firma_vorbereiten", lambda fid, fp, stopp: {"erledigt": 0, "fehler": 0, "angehalten": "Limit"})
    r = warteschlange.abarbeiten()
    assert r == {"fertig": 1, "fehler": 0, "angehalten": "Limit"}
    status = {e["url"]: e["status"] for e in warteschlange.laden()["eintraege"]}
    assert status == {"https://a.io/1": "fertig", "https://a.io/2": "wartet"}


def test_pause_haelt_warteschlange_nach_dem_link_an(ordner, monkeypatch):
    from cvpipe import vorbereitung_pause
    warteschlange.hinzufuegen("https://a.io/1\nhttps://a.io/2\nhttps://a.io/3")
    monkeypatch.setattr(warteschlange, "_ablauf_starten", lambda *a: "")
    angelegt = []

    def bewerbung(url, fp, anschreiben, verfuegbarkeit=""):
        angelegt.append(url)
        vorbereitung_pause.schalten(True)  # Bewerber drückt Pause, während der erste Link läuft
        bid = f"2026-12-11_170{len(angelegt)}_Neu_X"
        _bew(ordner, bid)
        return bid
    monkeypatch.setattr(pipeline, "bewerbung_aus_vorlage", bewerbung)
    r = warteschlange.abarbeiten()
    assert angelegt == ["https://a.io/1"] and r["angehalten"] == vorbereitung_pause.GRUND
    assert [e["status"] for e in warteschlange.laden()["eintraege"]] == ["fertig", "wartet", "wartet"]
