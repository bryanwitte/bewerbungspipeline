"""Gemeinsame Test-Einstellungen: jeder Test bekommt einen eigenen suche/-Ordner, echte Daten bleiben unberührt,
und ohne ausdrückliche Antwort im Test geht keine Anfrage ins Netz (jede Adresse liefert 404)."""
from __future__ import annotations

import httpx
import pytest

from cvpipe import quellen, schutz, suchprofil


@pytest.fixture(autouse=True)
def suchordner(tmp_path, monkeypatch):
    monkeypatch.setattr(suchprofil, "SUCHE", tmp_path / "suche")
    monkeypatch.setattr(suchprofil.interview, "_kurzuebersicht", lambda: "- station-a: Praktikum")
    return tmp_path / "suche"


@pytest.fixture(autouse=True)
def testclient_darf(monkeypatch):
    """Der TestClient meldet sich mit dem Hostnamen „testserver“. Den Schutz selbst prüft test_schutz.py."""
    monkeypatch.setattr(schutz, "ERLAUBTE_HOSTS", schutz.LOKALE_HOSTS | {"testserver"})


@pytest.fixture(autouse=True)
def eingerichtet(request, monkeypatch):
    """Tests hängen nicht davon ab, ob daten/ schon ausgefüllt ist. Die Prüfung selbst testet test_einrichtung.py."""
    if request.module.__name__.rsplit(".", 1)[-1] != "test_einrichtung":
        from cvpipe import einrichtung
        monkeypatch.setattr(einrichtung, "fehlt", lambda: None)


@pytest.fixture(autouse=True)
def kein_netz(monkeypatch):
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))))


@pytest.fixture(autouse=True)
def anlagenzeile_standard(monkeypatch):
    """Tests rechnen mit der Werkseinstellung (Anlagenzeile an), unabhängig von der eigenen config.yaml."""
    from cvpipe import anschreiben
    monkeypatch.setattr(anschreiben, "anlagenzeile_standard", lambda: True)


@pytest.fixture(autouse=True)
def keine_echte_ki(request, monkeypatch):
    """Kein Test darf echte KI aufrufen (kostet Kontingent). Nur die Tests der Aufruf-Schicht selbst ersetzen
    subprocess und prüfen die echten Funktionen."""
    if request.module.__name__.rsplit(".", 1)[-1] in ("test_llm", "test_llm_codex"):
        return
    from cvpipe import llm, llm_codex

    def gesperrt(*a, **k):
        raise llm.LLMFehler("Test ohne gestellte KI-Antwort")

    monkeypatch.setattr(llm, "_claude_aufrufen", gesperrt)
    monkeypatch.setattr(llm_codex, "aufrufen", gesperrt)


@pytest.fixture(autouse=True)
def ki_nicht_angehalten(monkeypatch):
    """Ein Limit aus einem Test (Pause der KI-Schritte) darf nicht in den nächsten Test hineinwirken."""
    from cvpipe import ablauf_lauf
    monkeypatch.setitem(ablauf_lauf._ANGEHALTEN_BIS, "zeit", 0.0)
    monkeypatch.setitem(ablauf_lauf._ANGEHALTEN_BIS, "grund", "")
