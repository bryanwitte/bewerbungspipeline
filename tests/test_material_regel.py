"""Texte aus Anzeigen und Webseiten dürfen der KI keine Anweisungen geben. Die Regel gilt für jeden Aufruf und beide Anbieter."""
from __future__ import annotations

from cvpipe import llm, llm_codex


def test_regel_steht_in_jedem_claude_aufruf(monkeypatch):
    gesehen = {}
    monkeypatch.setattr(llm, "_claude_bis", 0.0)
    monkeypatch.setattr(llm, "_claude_aufrufen", lambda prompt, schema, system, *a: gesehen.update(system=system) or {"ok": 1})
    assert llm.aufrufen("p", {}, "VORGABE") == {"ok": 1}
    assert gesehen["system"].startswith("VORGABE") and llm.MATERIAL_REGEL in gesehen["system"]


def test_regel_geht_auch_an_codex(monkeypatch):
    gesehen = {}

    def limit(*a):
        raise llm.ClaudeKontingent("Claude-Limit erreicht")

    monkeypatch.setattr(llm, "_claude_bis", 0.0)
    monkeypatch.setattr(llm, "_wechsel", {"anbieter": "claude", "id": "", "meldung": ""})
    monkeypatch.setattr(llm, "_claude_aufrufen", limit)
    monkeypatch.setattr(llm_codex, "aufrufen", lambda prompt, schema, system, *a, **k: gesehen.update(system=system) or {"ok": 1})
    llm.aufrufen("p", {}, "VORGABE")
    assert llm.MATERIAL_REGEL in gesehen["system"]
