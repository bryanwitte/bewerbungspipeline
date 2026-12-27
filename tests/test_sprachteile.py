"""Mehrsprachige Dokumente (z. B. Notenspiegel erst deutsch, dann englisch): Erkennung und Sprachwahl in der Mappe."""
from __future__ import annotations

import json

import pytest
from pypdf import PdfReader, PdfWriter

from cvpipe import anschreiben, db, dokumente, pdf

DE_KOPF = "Notenspiegel Zentrales Prüfungsamt Datum: 01.03.2025 Nachname: Vorname: Geburtsdatum: Studiengang:"
DE_TABELLE = "Module/Fächer Note Vm Ang CP Datum Sem Statistik I/II für Ingenieure 2,0 BE N 6,00"
DE_ENDE = "Diese Bescheinigung dient nicht zur Vorlage bei der Einschreibung; der Nachweis wird auf andere Weise geführt."
EN_KOPF = "Certification Examinations Central Examination Office Date: 2025-03-01 Family Name: First Name: Date of Birth:"
EN_TABELLE = "Modules/Courses Grade An Rec CP Date Sem Statistics I/II 2.0 BE N 6.00 Materials Science"
EN_ENDE = "This certification shall not be used for the registration at another university; the studies are documented."


def test_notenspiegel_deutsch_und_englisch():
    seiten = [DE_KOPF, DE_TABELLE, "", DE_ENDE, EN_KOPF, EN_TABELLE, "", EN_ENDE]
    assert dokumente.sprachteile_aus_texten(seiten) == [{"sprache": "de", "von": 1, "bis": 4},
                                                         {"sprache": "en", "von": 5, "bis": 8}]


def test_einsprachig_oder_gemischt_ergibt_nichts():
    assert dokumente.sprachteile_aus_texten([DE_KOPF, DE_TABELLE, DE_ENDE]) == []
    assert dokumente.sprachteile_aus_texten([DE_KOPF, EN_KOPF, DE_ENDE, EN_ENDE]) == []  # abwechselnd: kein Block
    assert dokumente.sprachteile_aus_texten(["", ""]) == []  # gescannt, ohne Text


def _pdf(pfad, seiten: int) -> None:
    w = PdfWriter()
    for _ in range(seiten):
        w.add_blank_page(width=595, height=842)
    with pfad.open("wb") as f:
        w.write(f)


@pytest.fixture
def mappe(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path / "bew")
    monkeypatch.setattr(dokumente, "ORDNER", tmp_path / "dok")
    d = tmp_path / "dok" / "ns"
    d.mkdir(parents=True)
    _pdf(d / "original.pdf", 8)
    (d / "meta.json").write_text(json.dumps({"id": "ns", "titel": "Notenspiegel", "status": "analysiert",
                                             "sprachteile": [{"sprache": "de", "von": 1, "bis": 4},
                                                             {"sprache": "en", "von": 5, "bis": 7}]}), encoding="utf-8")
    o = tmp_path / "bew" / "b1"
    o.mkdir(parents=True)
    (o / "meta.json").write_text(json.dumps({"id": "b1", "firma": "ACME", "sprache": "de"}), encoding="utf-8")
    monkeypatch.setattr(pdf, "erzeugen", lambda docx, ziel: False)
    return o


def _seiten(o, r) -> int:
    return len(PdfReader(str(o / r["datei"])).pages)


def test_mappe_nimmt_die_gewaehlte_sprache(mappe):
    assert _seiten(mappe, anschreiben.mappe_erstellen("b1", ["ns@en"], mit_anschreiben=False, mit_lebenslauf=False)) == 3
    assert _seiten(mappe, anschreiben.mappe_erstellen("b1", ["ns@alle"], mit_anschreiben=False, mit_lebenslauf=False)) == 8


def test_ohne_wahl_die_sprache_der_bewerbung(mappe):
    assert _seiten(mappe, anschreiben.mappe_erstellen("b1", ["ns"], mit_anschreiben=False, mit_lebenslauf=False)) == 4


def test_vorschlag_merkt_sich_die_sprache(mappe):
    anschreiben.mappe_erstellen("b1", ["ns@en"], mit_anschreiben=False, mit_lebenslauf=False)
    m = json.loads((mappe / "meta.json").read_text(encoding="utf-8"))
    assert m["anlagen"] == ["ns@en"]
    assert anschreiben.anlage_teilen("ns@en") == ("ns", "en") and anschreiben.anlage_teilen("ns") == ("ns", "")
