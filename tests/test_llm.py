"""Aufruf von claude -p: Flags für normale Aufrufe und für Websuche (subprocess ersetzt, kein echter Aufruf)."""
from __future__ import annotations

import json
import subprocess
from datetime import datetime
from typing import Any, Dict, List
from zoneinfo import ZoneInfo

import pytest

from cvpipe import db, llm, llm_codex


@pytest.fixture(autouse=True)
def frischer_anbieterzustand(monkeypatch, tmp_path):
    monkeypatch.setattr(llm, "_wechsel", {"anbieter": "claude", "id": "", "meldung": ""})
    monkeypatch.setattr(llm, "_claude_bis", 0.0)
    monkeypatch.setattr(llm, "_claude_testet", False)
    monkeypatch.setattr(llm, "ARBEITSORDNER", tmp_path)
    monkeypatch.setattr(db, "config", lambda: {})


@pytest.fixture
def aufrufe(monkeypatch) -> List[Dict[str, Any]]:
    gesehen: List[Dict[str, Any]] = []

    def run(cmd, **kw):
        gesehen.append({"cmd": cmd, **kw})
        antwort = {"structured_output": {"ok": True}, "modelUsage": {"claude-sonnet-5-5": {"inputTokens": 10, "outputTokens": 2,
                                                                                          "webSearchRequests": 3}}}
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(antwort), stderr="")

    monkeypatch.setattr(llm, "claude_pfad", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", run)
    monkeypatch.setattr(db, "nutzung_loggen", lambda e: gesehen.append({"log": e}))
    return gesehen


def _wert(cmd: List[str], flag: str) -> str:
    return cmd[cmd.index(flag) + 1]


def test_normaler_aufruf_ohne_werkzeuge(aufrufe):
    assert llm.aufrufen("p", {"type": "object"}, "s") == {"ok": True}
    cmd = aufrufe[0]["cmd"]
    assert _wert(cmd, "--tools") == "" and "--allowedTools" not in cmd and "--max-turns" not in cmd


def test_websuche(aufrufe):
    llm.aufrufen("p", {"type": "object"}, "s", web=True, max_turns=7, schritt="entdecken")
    cmd = aufrufe[0]["cmd"]
    assert _wert(cmd, "--tools") == "WebSearch,WebFetch"
    assert _wert(cmd, "--allowedTools") == "WebSearch,WebFetch"
    assert _wert(cmd, "--max-turns") == "7"
    assert aufrufe[0]["cwd"] == str(llm.ARBEITSORDNER)
    assert aufrufe[1]["log"]["web"] == 3


def test_lesen_und_web_schliessen_sich_aus(aufrufe, tmp_path):
    with pytest.raises(ValueError):
        llm.aufrufen("p", {}, "s", lesen_in=tmp_path, web=True)


def test_websuche_ohne_seitenabruf(aufrufe):
    llm.aufrufen("p", {"type": "object"}, "s", web=True, max_turns=6, seiten_abrufen=False)
    cmd = aufrufe[0]["cmd"]
    assert _wert(cmd, "--tools") == "WebSearch" and _wert(cmd, "--allowedTools") == "WebSearch"


def _antwort(monkeypatch, stdout: str, stderr: str = "", code: int = 1) -> None:
    monkeypatch.setattr(llm, "claude_pfad", lambda: "/bin/claude")
    monkeypatch.setattr(llm.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, code, stdout=stdout, stderr=stderr))
    monkeypatch.setattr(db, "nutzung_loggen", lambda e: None)


@pytest.mark.parametrize("text", ["Claude AI usage limit reached|1765465200", "You've hit your limit · resets 5pm (Europe/Berlin)",
                                  "5-hour limit reached ∙ resets 3pm", "Weekly limit reached"])
def test_limit_wird_erkannt(monkeypatch, text):
    _antwort(monkeypatch, json.dumps({"is_error": True, "result": text}))
    with pytest.raises(llm.ClaudeKontingent):
        llm._claude_aufrufen("p", {}, "s", "sonnet", None, "", None, False, None, False)


def test_limit_ohne_json(monkeypatch):
    _antwort(monkeypatch, "", stderr="Error: Claude AI usage limit reached")
    with pytest.raises(llm.ClaudeKontingent):
        llm._claude_aufrufen("p", {}, "s", "sonnet", None, "", None, False, None, False)


@pytest.mark.parametrize("text", ["Overloaded, bitte später", "Rate limit reached", "Max turns limit reached"])
def test_anderer_fehler_ist_kein_limit(monkeypatch, text):
    _antwort(monkeypatch, json.dumps({"is_error": True, "result": text}))
    monkeypatch.setattr(llm_codex, "aufrufen", lambda *a: pytest.fail("Kein Wechsel bei allgemeinen Fehlern"))
    with pytest.raises(llm.LLMFehler) as e:
        llm.aufrufen("p", {}, "s")
    assert not isinstance(e.value, llm.LimitErreicht)


@pytest.mark.parametrize("text", ["Failed to authenticate: this login reached its time limit and cannot be renewed.",
                                  "Not logged in · Please run /login", "OAuth token has expired"])
def test_abgelaufener_login_haelt_an_wie_das_limit(monkeypatch, text):
    _antwort(monkeypatch, json.dumps({"is_error": True, "result": text}))
    monkeypatch.setattr(llm_codex, "aufrufen", lambda *a: pytest.fail("Kein Wechsel bei abgelaufenem Login"))
    with pytest.raises(llm.LimitErreicht) as e:
        llm.aufrufen("p", {}, "s")
    assert str(e.value).startswith("Claude nicht angemeldet") and "claude auth login" in str(e.value)


def test_codex_uebernimmt_denselben_aufruf_und_claude_kehrt_zurueck(monkeypatch):
    jetzt = [2_000_000_000.0]
    monkeypatch.setattr(llm.time, "time", lambda: jetzt[0])
    claude_aufrufe, codex_aufrufe = [], []

    def claude(*args):
        claude_aufrufe.append(args)
        if len(claude_aufrufe) == 1:
            raise llm.ClaudeKontingent("Claude AI usage limit reached|2000000120")
        return {"quelle": "claude"}

    def codex(*args, **kwargs):
        *anfrage, start = args
        codex_aufrufe.append(anfrage)
        start("test-modell")
        return {"quelle": "codex"}

    monkeypatch.setattr(llm, "_claude_aufrufen", claude)
    monkeypatch.setattr(llm_codex, "aufrufen", codex)
    schema = {"type": "object"}
    herkunft = {}
    assert llm.aufrufen("Recherche", schema, "System", web=True, max_turns=3, seiten_abrufen=False,
                        herkunft=herkunft) == {"quelle": "codex"}
    assert herkunft == {"anbieter": "codex", "modell": "test-modell"}
    erster_wechsel = llm.anbieterstatus()
    assert erster_wechsel["anbieter"] == "codex" and erster_wechsel["id"]
    assert codex_aufrufe[0] == ["Recherche", schema, f"System\n\n{llm.MATERIAL_REGEL}", None, "", None, True, 3, False]
    assert llm.aufrufen("weiter", schema, "System") == {"quelle": "codex"}
    assert len(claude_aufrufe) == 1 and llm.anbieterstatus() == erster_wechsel
    jetzt[0] += 121
    assert llm.aufrufen("zurück", schema, "System") == {"quelle": "claude"}
    assert llm.anbieterstatus()["anbieter"] == "claude"
    assert llm.anbieterstatus()["id"] != erster_wechsel["id"]


def test_reset_ohne_uhrzeit_verwendet_30_minuten():
    assert llm._resetzeit("Weekly limit reached", 100.0) == 1900


def test_modell_nur_waehrend_des_aufrufs_sichtbar(monkeypatch):
    def pruefen(*args):
        assert llm.anbieterstatus()["modelle"] == ["Claude Sonnet 5.5"]
        raise llm.LLMFehler("Fehler")

    monkeypatch.setattr(llm, "_claude_aufrufen", pruefen)
    with pytest.raises(llm.LLMFehler):
        llm.aufrufen("p", {}, "s", "claude-sonnet-5-5")
    assert llm.anbieterstatus()["modelle"] == []


def test_reset_verwendet_datum_aus_claude_meldung():
    zone = ZoneInfo("Europe/Berlin")
    jetzt = datetime(2026, 12, 15, 11, tzinfo=zone).timestamp()
    assert llm._resetzeit("Weekly limit reached · resets Dec 20 at 10am (Europe/Berlin)", jetzt) == datetime(
        2026, 12, 20, 10, tzinfo=zone,
    ).timestamp()
