"""Alte Vernetzungsnotizen neu schreiben: nur vorgeschlagene, nur ältere Regeln, nach einem Limit weiter."""
from __future__ import annotations

from cvpipe import kontakte, llm, notizen_neu, prompts_kontakte

AKTUELL = prompts_kontakte.NOTIZ_REGELN


def _daten():
    return {"a": {"name": "A", "kontakte": [
        {"id": "k1", "name": "Alt", "status": "vorgeschlagen", "nachrichten": {"notiz": "x"}},
        {"id": "k2", "name": "Neu", "status": "vorgeschlagen", "nachrichten": {"notiz": "x", "regeln": AKTUELL}},
        {"id": "k3", "name": "Verschickt", "status": "angefragt", "nachrichten": {"notiz": "x"}},
        {"id": "k4", "name": "Ohne", "status": "vorgeschlagen"},
    ]}}


def test_nur_alte_unverschickte_notizen(monkeypatch):
    monkeypatch.setattr(kontakte, "laden", _daten)
    assert [(f, k) for f, k, _ in notizen_neu.offen()] == [("a", "k1")]


def test_limit_wartet_und_macht_weiter(monkeypatch):
    daten = _daten()
    monkeypatch.setattr(kontakte, "laden", lambda: daten)
    versuche = []

    def schreiben(fid, kid, fp):
        versuche.append(kid)
        if len(versuche) == 1:
            raise llm.LimitErreicht("weg", grund="Claude- und Codex-Limit erreicht")
        daten["a"]["kontakte"][0]["nachrichten"]["regeln"] = AKTUELL
    monkeypatch.setattr(kontakte, "nachrichten", schreiben)
    monkeypatch.setattr(notizen_neu.time, "sleep", lambda s: None)
    r = notizen_neu.neu_schreiben()
    assert versuche == ["k1", "k1"] and r == {"neu": 1, "fehler": 0, "uebrig": 0}
