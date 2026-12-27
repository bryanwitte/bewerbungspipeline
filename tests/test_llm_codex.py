"""Codex-CLI und Anbieterwechsel mit kontrollierten Prozessantworten."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from pypdf import PdfWriter
import pytest
from fastapi.testclient import TestClient

from cvpipe import db, llm, llm_codex, server


SCHEMA = {
    "type": "object",
    "properties": {
        "ok": {"type": "boolean"},
        "liste": {"type": "array", "items": {"type": "object", "properties": {"name": {"type": "string"}}}},
    },
    "required": ["ok"],
}


@pytest.fixture
def cli(monkeypatch):
    gesehen = {"aufrufe": [], "logs": []}
    monkeypatch.setattr(db, "config", lambda: {})
    monkeypatch.setattr(db, "nutzung_loggen", gesehen["logs"].append)
    monkeypatch.setattr(llm_codex, "_befehl", lambda _: "/bin/codex")

    def run(cmd, **kw):
        gesehen["aufrufe"].append((cmd, kw))
        if cmd[1] == "login":
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr=gesehen.get("login", "Logged in using ChatGPT"))
        if "stderr" in kw:
            kw["stderr"].write(gesehen.get("start", b' INFO codex_exec: Codex initialized with event: SessionConfiguredEvent { model: "gpt-test", model_provider_id: "openai" }\n'))
            kw["stderr"].flush()
        schema = Path(cmd[cmd.index("--output-schema") + 1])
        gesehen["schema"] = json.loads(schema.read_text())
        gesehen["bilder"] = [Path(datei).is_file() and Path(datei).name for flag, datei in zip(cmd, cmd[1:]) if flag == "--image"]
        events = [{"type": "item.completed", "item": {"type": "agent_message", "text": '{"ok": true, "liste": [{"name": null}]}'}}]
        if 'web_search="disabled"' not in cmd:
            events.insert(0, {"type": "item.completed", "item": {"type": "web_search"}})
        events.append({"type": "turn.completed", "usage": {"input_tokens": 9, "cached_input_tokens": 4, "output_tokens": 6}})
        return subprocess.CompletedProcess(cmd, 0, stdout="\n".join(json.dumps(e) for e in events), stderr="")

    monkeypatch.setattr(llm_codex.subprocess, "run", run)
    return gesehen


def _aufruf(bei_start=lambda modell: None, *, lesen=None, web=False, seiten=False):
    return llm_codex.aufrufen("P", SCHEMA, "S", lesen, "test", "low", web, 3, seiten, bei_start)


def test_codex_schliesst_api_key_aus_und_erhaelt_optionale_felder(cli, monkeypatch):
    for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
        monkeypatch.setenv(name, "nur-im-test")
    assert _aufruf() == {"ok": True, "liste": [{}]}
    [(_, auth), (cmd, ausfuehrung)] = cli["aufrufe"]
    assert all("OPENAI_API_KEY" not in call["env"] and "CODEX_API_KEY" not in call["env"]
               and "CODEX_ACCESS_TOKEN" not in call["env"] for call in (auth, ausfuehrung))
    assert 'forced_login_method="chatgpt"' in cmd and 'web_search="disabled"' in cmd
    assert "--ephemeral" in cmd and "read-only" in cmd and "shell_tool" in cmd
    assert cli["schema"]["additionalProperties"] is False
    liste = cli["schema"]["properties"]["liste"]["anyOf"][0]
    assert liste["items"]["required"] == ["name"] and liste["items"]["additionalProperties"] is False
    assert SCHEMA["required"] == ["ok"]
    assert cli["logs"][0] | {"sek": 0} == {
        "anbieter": "codex", "schritt": "test", "modell": "gpt-test", "neu": 5, "cache": 4, "aus": 6, "sek": 0,
    }


def test_auto_zeigt_cli_auswahl_ohne_modellvorgabe(cli):
    namen = []
    _aufruf(namen.append)
    assert namen == ["Auto", "gpt-test"]
    assert "--model" not in cli["aufrufe"][1][0]
    assert cli["logs"][0]["modell"] == namen[-1]


def test_auto_ohne_startprotokoll_bleibt_nutzbar(cli):
    cli["start"] = b""
    assert _aufruf()["ok"]
    assert cli["logs"][0]["modell"] == "Auto"


def test_explizites_modell_bleibt_erhalten(cli, monkeypatch):
    monkeypatch.setattr(db, "config", lambda: {"codex": {"modell": "fest"}})
    _aufruf()
    cmd = cli["aufrufe"][1][0]
    assert cmd[cmd.index("--model") + 1] == cli["logs"][0]["modell"] == "fest"


def test_alte_automatische_auswahl_wird_nicht_erraten(monkeypatch):
    alt = {"anbieter": "codex", "modell": "CLI-Standardmodell", "schritt": "S"}
    monkeypatch.setattr(db, "nutzung", lambda _: [alt])
    daten = server.nutzung()
    assert daten["summen"][0]["modell"] == daten["letzte"][0]["modell"] == "Auto (nicht protokolliert)"
    assert alt["modell"] == "CLI-Standardmodell"


def test_codex_api_anmeldung_wird_vor_wechsel_abgelehnt(cli):
    cli["login"] = "Logged in using an API key"
    with pytest.raises(llm.LimitErreicht, match="Codex nicht mit ChatGPT"):
        _aufruf(bei_start=lambda modell: pytest.fail("Kein Wechsel bei API-Anmeldung"))
    assert len(cli["aufrufe"]) == 1


@pytest.mark.parametrize("seiten,modus", [(False, "cached"), (True, "live")])
def test_recherche_webmodus_und_verbrauch(cli, seiten, modus):
    _aufruf(web=True, seiten=seiten)
    assert f'web_search="{modus}"' in cli["aufrufe"][1][0]
    assert cli["logs"][0]["web"] == 1


def test_scan_pdf_wird_als_bild_pro_seite_uebergeben(cli, tmp_path):
    pdf = PdfWriter()
    pdf.add_blank_page(width=595, height=842)
    pdf.add_blank_page(width=595, height=842)
    pdf.write(tmp_path / "original.pdf")
    (tmp_path / "inhalt.md").write_text("Wird nicht angehängt.")
    _aufruf(lesen=tmp_path)
    assert cli["bilder"] == ["seite-1.png", "seite-2.png"]


def test_codex_kontingent_ist_ein_anhaltefehler():
    proc = subprocess.CompletedProcess([], 1, stdout='{"type":"turn.failed","error":{"message":"usage_limit_reached"}}', stderr="")
    with pytest.raises(llm.LimitErreicht) as fehler:
        llm_codex._antwort(proc, "test", "modell", 0, False)
    assert fehler.value.grund == "Claude- und Codex-Limit erreicht"


def test_suchergebnis_oberhalb_der_eingestellten_grenze_wird_verworfen(monkeypatch):
    monkeypatch.setattr(db, "nutzung_loggen", lambda _: None)
    stdout = '\n'.join(['{"type":"item.completed","item":{"type":"web_search"}}'] * 2
                       + ['{"type":"turn.completed","usage":{}}'])
    with pytest.raises(llm.LLMFehler, match="Grenze von 1 Websuchen"):
        llm_codex._antwort(subprocess.CompletedProcess([], 0, stdout=stdout, stderr=""), "test", "m", 0, True, 1)


def test_anbieter_endpunkt_liefert_wechsel_und_verbrauch_je_anbieter(monkeypatch):
    wechsel = {"anbieter": "claude", "id": "", "meldung": ""}
    monkeypatch.setattr(llm, "_wechsel", wechsel)
    monkeypatch.setattr(db, "modell", lambda rolle: "m")
    monkeypatch.setattr(db, "nutzung", lambda _: [
        {"schritt": "S", "modell": "m", "neu": 1},
        {"schritt": "S", "modell": "m", "neu": 2, "anbieter": "codex"},
    ])
    client = TestClient(server.app)
    assert client.get("/api/ki/anbieter").json()["anbieter"] == "claude"
    llm._anbieter_setzen("codex")
    antwort = client.get("/api/ki/anbieter").json()
    assert antwort["id"] and "ChatGPT-Abo" in antwort["meldung"]
    assert client.get("/api/ki/anbieter").json() == antwort
    assert [(x["anbieter"], x["neu"]) for x in client.get("/api/nutzung").json()["summen"]] == [("codex", 2), ("claude", 1)]
