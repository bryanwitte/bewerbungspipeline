"""Bietet ein Formular ein Feld fürs Anschreiben, wird eins geschrieben (falls es fehlt) und angehängt."""
from __future__ import annotations

from pathlib import Path

import pytest

from cvpipe import formular_anschreiben as fa

LEBENSLAUF = {"id": "f1", "art": "datei", "label": "Resume"}
COVER = {"id": "f2", "art": "datei", "label": "Cover Letter"}
NAME = {"id": "f3", "art": "text", "label": "Name"}


def test_gefragt():
    assert fa.gefragt([LEBENSLAUF, COVER])
    assert fa.gefragt([{"id": "x", "art": "datei", "label": "Anschreiben (optional)"}])
    assert fa.gefragt([{"id": "x", "art": "langtext", "label": "Motivation letter"}])
    assert not fa.gefragt([LEBENSLAUF, NAME])
    assert not fa.gefragt([{"id": "x", "art": "text", "label": "Cover letter"}])  # einzeilig: kein Anschreiben


def test_sicherstellen_schreibt_nur_wenn_noetig(monkeypatch):
    erstellt = []
    monkeypatch.setattr(fa.anschreiben, "erstellen", lambda bid, fp=None: erstellt.append(bid))
    monkeypatch.setattr(fa.db, "einstellung", lambda pfad: "auto")
    assert fa.sicherstellen("b1", [LEBENSLAUF, COVER], {"lebenslauf": Path("cv.pdf")})
    assert erstellt == ["b1"]
    assert not fa.sicherstellen("b1", [LEBENSLAUF, COVER], {"lebenslauf": Path("cv.pdf"), "anschreiben": Path("a.pdf")})
    assert not fa.sicherstellen("b1", [LEBENSLAUF, NAME], {"lebenslauf": Path("cv.pdf")})
    monkeypatch.setattr(fa.db, "einstellung", lambda pfad: "nie")
    assert not fa.sicherstellen("b1", [LEBENSLAUF, COVER], {"lebenslauf": Path("cv.pdf")})
    assert erstellt == ["b1"]


def test_zuordnen_haengt_anschreiben_an():
    werte = [{**LEBENSLAUF, "wert": "", "datei": "lebenslauf", "sicher": True}]
    vorhanden = {"lebenslauf": Path("cv.pdf"), "anschreiben": Path("a.pdf")}
    neu = fa.zuordnen(werte, [LEBENSLAUF, COVER, NAME], vorhanden)
    assert {w["id"]: w["datei"] for w in neu} == {"f1": "lebenslauf", "f2": "anschreiben"}
    assert werte == [{**LEBENSLAUF, "wert": "", "datei": "lebenslauf", "sicher": True}]  # Eingabe unverändert
    # leer zugeordnetes Feld wird belegt, schon belegtes bleibt
    leer = [*werte, {**COVER, "wert": "", "datei": "", "sicher": False}]
    assert [w["datei"] for w in fa.zuordnen(leer, [LEBENSLAUF, COVER], vorhanden)] == ["lebenslauf", "anschreiben"]
    # ohne Anschreiben-PDF nichts ändern
    assert fa.zuordnen(werte, [LEBENSLAUF, COVER], {"lebenslauf": Path("cv.pdf")}) == werte


TEXTFELD = {"id": "f4", "art": "langtext", "label": "Cover letter(optional)", "max": 0}
FRAGE = {"id": "f5", "art": "langtext", "label": "Why do you want to join us?"}


def test_textfeld_bekommt_den_brief():
    alt = [{**TEXTFELD, "wert": "kurzer alter Text", "datei": "", "sicher": True}, {**FRAGE, "wert": "", "datei": "", "sicher": False}]
    neu = fa.zuordnen(alt, [TEXTFELD, FRAGE], {"lebenslauf": Path("cv.pdf")}, "Hi Felix,\n\nText.\n\nBest,\nMax")
    assert neu[0]["wert"] == "Hi Felix,\n\nText.\n\nBest,\nMax" and neu[0]["sicher"] is False  # gelb zum Prüfen
    assert neu[1]["wert"] == ""  # allgemeine Frage bleibt, wie sie ist
    gekuerzt = fa.zuordnen([], [{**TEXTFELD, "max": 10}], {}, "0123456789ABC")
    assert gekuerzt[0]["wert"] == "0123456789"
    assert fa.zuordnen(alt, [TEXTFELD], {}, "") == alt  # ohne Anschreiben nichts ändern


def test_brief_aus_dem_anschreiben(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(fa.db, "person", lambda: {"name": "Max Muster"})
    (tmp_path / "anschreiben_v2.json").write_text(json.dumps(
        {"anrede": "Hi Felix,", "absaetze": [{"text": "Eins."}, "Zwei."], "gruss": "Best,"}), encoding="utf-8")
    assert fa.brief(tmp_path, {"anschreiben_version": 2}) == "Hi Felix,\n\nEins.\n\nZwei.\n\nBest,\nMax Muster"
    assert fa.brief(tmp_path, {}) == ""


def test_lebenslauf_feld_wird_nie_vergessen():
    cv = {"id": "f1", "art": "datei", "label": "Lebenslauf* Insgesamt 0 Datei(en) ausgewählt Ablegen oder auswählen"}
    resume = {"id": "f2", "art": "datei", "label": "Resume/CV* Attach"}
    cover = {"id": "f3", "art": "datei", "label": "Cover Letter Attach"}
    vorhanden = {"lebenslauf": Path("cv.pdf"), "anschreiben": Path("a.pdf")}
    werte = [{**cover, "wert": "", "datei": "anschreiben", "sicher": True}, {**resume, "wert": "", "datei": "mappe", "sicher": True}]
    neu = fa.lebenslauf_sichern(werte, [cv, resume, cover], vorhanden)
    assert {w["id"]: w["datei"] for w in neu} == {"f1": "lebenslauf", "f2": "mappe", "f3": "anschreiben"}  # belegtes bleibt
    assert fa.lebenslauf_sichern(werte, [cv], {}) == werte  # ohne Lebenslauf-PDF nichts ändern


def test_autofill_upload_bleibt_leer_wenn_es_ein_echtes_lebenslauf_feld_gibt(tmp_path):
    from cvpipe import formular_anschreiben as fa
    auto = {"id": "f1", "art": "datei", "label": "Autofill from resume Upload your resume here"}
    cv = {"id": "f2", "art": "datei", "label": "Resume"}
    vorhanden = {"lebenslauf": tmp_path / "CV.pdf"}
    assert [w["id"] for w in fa.lebenslauf_sichern([], [auto, cv], vorhanden)] == ["f2"]
    gemerkt = [{**auto, "datei": "lebenslauf"}, {**cv, "datei": "lebenslauf"}]  # aus einem älteren Stand
    assert [w["id"] for w in fa.lebenslauf_sichern(gemerkt, [auto, cv], vorhanden)] == ["f2"]
    assert [w["id"] for w in fa.lebenslauf_sichern([], [auto], vorhanden)] == ["f1"]  # einziges Feld: lieber dort


ZUSATZ = {"id": "f6", "art": "langtext", "label": "Additional info"}
MIT_HINWEIS = {**ZUSATZ, "hinweis": "Tell us why you are a good fit, add a cover letter or anything else you want to share."}


def test_hilfetext_mit_cover_letter_bekommt_den_ganzen_brief():
    assert fa.gefragt([LEBENSLAUF, MIT_HINWEIS]) and not fa.gefragt([LEBENSLAUF, ZUSATZ])
    kurz = [{**MIT_HINWEIS, "wert": "Zwei Sätze.", "sicher": False}]
    assert fa.zuordnen(kurz, [MIT_HINWEIS], {}, "Dear team,\n\nlang")[0]["wert"] == "Dear team,\n\nlang"


def _ausfuehrlich(*felder):
    return [f["id"] for f in fa.ausfuehrlich_markieren(list(felder)) if f.get("ausfuehrlich")]


def test_einziges_offenes_feld_wird_ausfuehrlich():
    assert _ausfuehrlich(LEBENSLAUF, ZUSATZ) == ["f6"]
    assert _ausfuehrlich({**ZUSATZ, "label": "Anything else you'd like to share"}) == ["f6"]
    assert _ausfuehrlich({**ZUSATZ, "label": "Was sollten wir noch über dich wissen?"}) == ["f6"]
    assert _ausfuehrlich(FRAGE) == ["f5"]
    assert "ausfuehrlich" not in ZUSATZ  # Eingabe bleibt unverändert


def test_kurz_bleibt_was_kurz_sein_soll():
    assert _ausfuehrlich(COVER, ZUSATZ) == []  # das Anschreiben sagt schon alles
    assert _ausfuehrlich(FRAGE, ZUSATZ) == []  # nicht die einzige Gelegenheit
    assert _ausfuehrlich({**ZUSATZ, "label": "Why us? (2-3 sentences)"}) == []
    assert _ausfuehrlich({**ZUSATZ, "hinweis": "Please keep it short."}) == []
    assert _ausfuehrlich({**ZUSATZ, "max": 300}) == []
    assert _ausfuehrlich({**ZUSATZ, "label": "If Other, please specify:"}) == []


@pytest.mark.parametrize("hinweis", [
    "Use this instead of a cover letter — 1–2 sentences are more than enough.",
    "Use this instead of a cover letter.", "No cover letter needed, just tell us what excites you.",
    "A cover letter is not required.", "Statt eines Anschreibens: Was reizt dich?", "Wir brauchen kein Anschreiben.",
    "Add a short cover letter (max. 100 words).", "We don't read cover letters.",
])
def test_hilfetext_der_kein_anschreiben_will(hinweis):
    feld = {**ZUSATZ, "label": "What motivates you to apply?", "hinweis": hinweis}
    werte = [{**feld, "wert": "Zwei Sätze.", "sicher": False}]
    assert not fa.gefragt([LEBENSLAUF, feld])
    assert fa.zuordnen(werte, [feld], {}, "Dear team, lang") == werte


@pytest.mark.parametrize("hinweis", ["Paste your cover letter here", "Feel free to include a cover letter.", "Füge hier dein Anschreiben ein."])
def test_hilfetext_der_ein_anschreiben_will(hinweis):
    assert fa.gefragt([{**ZUSATZ, "hinweis": hinweis}])


def test_laengenvorgabe_am_cover_letter_feld_zaehlt():
    assert not fa.gefragt([{**TEXTFELD, "label": "Cover letter (2-3 sentences)"}])
    assert fa.gefragt([{**COVER, "label": "Cover letter (short)"}])  # Upload: dort gehört die PDF hin


def test_warum_frage_neben_anderen_fragen_bleibt_kurz():
    andere = {"id": "f7", "art": "langtext", "label": "Tell us about a problem you solved."}
    assert _ausfuehrlich({**FRAGE, "label": "Are you different? If yes or no, why?"}, andere) == []
    assert _ausfuehrlich(ZUSATZ, {**andere, "label": "Export control: please list your citizenships."}) == ["f6"]
