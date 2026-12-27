"""Allgemeine Entscheidungen aus Anmerkungen werden ohne Rückfrage als Regeln gemerkt (Testdateien, echte Regeln bleiben)."""
from __future__ import annotations

import pytest

from cvpipe import db, pipeline, prompts

KOPF = "# Regeln\n\n## Grundregeln\n- Maximal eine Seite.\n\n## Gelernte Regeln (aus Feedback)\n"


@pytest.fixture
def regeln(tmp_path, monkeypatch):
    cv, an = tmp_path / "regeln.md", tmp_path / "regeln_anschreiben.md"
    cv.write_text(KOPF + "- Abkürzungen ausschreiben.  <!-- 2026-10-19 -->\n", encoding="utf-8")
    an.write_text(KOPF, encoding="utf-8")
    monkeypatch.setattr(db, "REGELN", cv)
    monkeypatch.setattr(db, "REGELN_ANSCHREIBEN", an)
    monkeypatch.setattr(db, "VERLAUF", tmp_path / "verlauf.jsonl")
    monkeypatch.setattr(db, "config", lambda: {})
    return cv, an, tmp_path / "verlauf.jsonl"


def test_regel_landet_in_der_richtigen_datei(regeln):
    cv, an, verlauf = regeln
    gemerkt = pipeline.regeln_merken([{"text": "Betreff immer kurz.", "gilt_fuer": "anschreiben"},
                                      {"text": "Tool-Neuschreiben nie erwähnen.", "gilt_fuer": "beide"}], "b1", "anschreiben")
    assert gemerkt == ["Betreff immer kurz.", "Tool-Neuschreiben nie erwähnen."]
    assert "Betreff immer kurz." in an.read_text(encoding="utf-8") and "Betreff" not in cv.read_text(encoding="utf-8")
    assert "Tool-Neuschreiben" in an.read_text(encoding="utf-8") and "Tool-Neuschreiben" in cv.read_text(encoding="utf-8")
    assert verlauf.read_text(encoding="utf-8").count('"umfang": "regel"') == 2


def test_doppelte_regeln_werden_nicht_angehaengt(regeln):
    cv, _, _ = regeln
    assert pipeline.regeln_merken([{"text": "abkürzungen  AUSSCHREIBEN", "gilt_fuer": "lebenslauf"}], "b1", "cv") == []
    assert cv.read_text(encoding="utf-8").count("usschreiben") == 1


def test_hoechstens_zwei_je_runde_und_unsinn_wird_ignoriert(regeln):
    gemerkt = pipeline.regeln_merken([{"text": "  ", "gilt_fuer": "beide"}, {"text": "Regel A", "gilt_fuer": "egal"},
                                      "kein Objekt", {"text": "Regel B\nzweite Zeile", "gilt_fuer": "lebenslauf"},
                                      {"text": "Regel C", "gilt_fuer": "lebenslauf"},
                                      {"text": "Regel D", "gilt_fuer": "lebenslauf"}], "b1", "cv")
    assert gemerkt == ["Regel B zweite Zeile", "Regel C"]


def test_abschaltbar(regeln, monkeypatch):
    cv, _, _ = regeln
    monkeypatch.setattr(db, "config", lambda: {"regeln_lernen": False})
    assert pipeline.regeln_merken([{"text": "Regel", "gilt_fuer": "lebenslauf"}], "b1", "cv") == []
    assert "Regel\n" not in cv.read_text(encoding="utf-8")


def test_schreibfehler_stoppt_die_runde_nicht(regeln, monkeypatch):
    def kaputt(*a):
        raise OSError("voll")
    monkeypatch.setattr(db, "regel_anhaengen", kaputt)
    assert pipeline.regeln_merken([{"text": "Regel", "gilt_fuer": "lebenslauf"}], "b1", "cv") == []


def test_prompts_und_schemas_fragen_danach(regeln):
    gemerkt = db.gelernte_regeln()
    assert "Abkürzungen ausschreiben." in gemerkt and "Maximal eine Seite" not in gemerkt and "<!--" not in gemerkt
    f = prompts.feedback({}, {}, [{"bezug": "x", "text": "y"}], {}, "", "", [], 1, gemerkt=gemerkt)
    a = prompts.anschreiben_feedback("kontext", {}, [{"bezug": "x", "text": "y"}], [], gemerkt=gemerkt)
    assert all('"neue_regeln"' in p and "Abkürzungen ausschreiben." in p for p in (f, a))
    assert "neue_regeln" in prompts.FEEDBACK_SCHEMA["properties"] and "neue_regeln" in prompts.ANSCHREIBEN_FEEDBACK_SCHEMA["properties"]


def test_feedback_antwort_ohne_unnoetige_reparatur(monkeypatch):
    aufrufe = []
    cv = {"sprache": "de", "abschnitte": []}
    monkeypatch.setattr(pipeline, "_llm", lambda schritt, *a, **k: aufrufe.append(schritt) or {"cv": cv, "aenderungen": "x"})
    monkeypatch.setattr(db, "fuer_prompt", lambda st: "")
    monkeypatch.setattr(pipeline, "validieren", lambda c, st, sprache, lesart=None: ([] if c.get("sprache") == sprache else ["Sprache"], []))
    neu, _, roh = pipeline._erstellen_mit_pruefung("p", prompts.FEEDBACK_SCHEMA, {}, "de", "feedback", lambda s: None,
                                                   schritt="feedback")
    assert neu == cv and roh["aenderungen"] == "x" and aufrufe == ["feedback"]
