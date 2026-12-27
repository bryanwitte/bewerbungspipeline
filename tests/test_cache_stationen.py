"""Stationen stehen im festen Systemteil (cachebar), nicht im wechselnden Prompt."""
from __future__ import annotations

from cvpipe import db, pipeline, prompts


def test_prompts_ohne_stationen_system_mit_stationen():
    daten = "station-a:\n  titel: Praktikum bei Musterfirma"
    p = prompts.lebenslauf_erstellen({"firma": "X"}, {}, daten, "Regel 1", "de", 1)
    f = prompts.feedback({"firma": "X"}, {}, [{"bezug": "x", "text": "y"}], {}, daten, "Regel 1", [], 1)
    a = prompts.auffuellen({}, {"firma": "X"}, daten, "Regel 1", 6)
    s = prompts.system_mit_daten({}, daten, "Regel 1")
    assert all("Praktikum bei Musterfirma" not in x and prompts.DATEN_IM_SYSTEM in x for x in (p, f, a))
    assert "Praktikum bei Musterfirma" in s and "Regel 1" in s and s.startswith(prompts.SYSTEM)


def test_erstellen_schickt_stationen_im_system(monkeypatch):
    gesehen = {}
    monkeypatch.setattr(pipeline, "_llm", lambda schritt, prompt, schema, rolle, o=None, system=None: gesehen.update(system=system) or {"x": 1})
    monkeypatch.setattr(pipeline, "validieren", lambda cv, st, sprache, lesart=None: ([], []))
    monkeypatch.setattr(db, "fuer_prompt", lambda st: "STATIONEN-BLOCK")
    pipeline._erstellen_mit_pruefung("p", {}, {}, "de", "lebenslauf", lambda s: None)
    assert "STATIONEN-BLOCK" in gesehen["system"]
    zweiter = pipeline._system_mit_daten({})
    assert zweiter == gesehen["system"]  # gleich bei jedem Aufruf, nur so greift der Cache
