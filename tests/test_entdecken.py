"""Phase 4: Geschmacksprofil und Raten des Bewerbungssystems (ohne Claude/Netz)."""
from __future__ import annotations

import re
from typing import Any, Dict, List

import httpx
import pytest

from cvpipe import bewertung, firmen, geschmack, llm, quellen, suchprofil, treffer

PROFIL = {
    "hart": {"arten": ["praktikum"]}, "weich": [{"text": "Nähe zu Gründern", "gewicht": "hoch"}],
    "kategorien": [{"id": "fa", "name": "Founders Associate", "beschreibung": "rechte Hand", "suchbegriffe": ["Founders Associate"]}],
}


@pytest.fixture(autouse=True)
def grundlage(monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "paket_groesse": 25, "max_treffer_pro_lauf": 100,
                                                  "geschmack_alle": 3, "entdecken_anzahl": 5, "websuche_max_runden": 9})


def _treffer(anzahl: int) -> List[str]:
    alle = {}
    for i in range(anzahl):
        t = quellen.neu_treffer(quelle="test", extern_id=str(i), titel=f"Founders Associate {i}", firma=f"Firma {i}",
                                url=f"https://x/{i}", ort="Berlin")
        alle[f"k{i}"] = {**t, "quellen": [{"quelle": "test", "id": t["id"], "url": t["url"]}], "kategorien": ["fa"],
                         "status": "neu", "gefunden": "2026-10-19T10:00:00", "gesehen": "2026-10-19T10:00:00"}
    treffer._schreiben({"treffer": alle, "laeufe": []})
    return [t["id"] for t in alle.values()]


class Fake:
    """Antwortet je nach Schema; merkt sich Prompts und Optionen."""

    def __init__(self, firmen_antwort: List[Dict[str, Any]] = ()):
        self.aufrufe: List[Dict[str, Any]] = []
        self.firmen_antwort = list(firmen_antwort)

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.aufrufe.append({"prompt": prompt, "schritt": kw.get("schritt"), **kw})
        felder = schema.get("properties", {})
        if "mag" in felder:
            return {"text": "Mag kleine Teams nah an Gründern, keine reinen Vertriebsrollen.", "mag": ["Gründernähe"], "mag_nicht": ["Sales"]}
        if "firmen" in felder:
            return {"firmen": self.firmen_antwort}
        nrs = [int(n) for n in re.findall(r"^\[(\d+)\]", prompt, re.M)]
        return {"bewertungen": [{"nr": n, "passung": 70, "begruendung": "ok", "bereich": "x", "firmentyp": "startup",
                                 "zeitraum": "passt"} for n in nrs]}


# ------------------------------------------------------------------ Geschmack

def test_geschmack_erst_ab_genug_urteilen(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    ids = _treffer(5)
    treffer.urteil_setzen(ids[0], "like", "")
    treffer.urteil_setzen(ids[1], "dislike", "Sales")
    assert not geschmack.faellig()
    treffer.urteil_setzen(ids[2], "like", "")
    assert geschmack.faellig()
    g = geschmack.aktualisieren()
    assert "Gründern" in g["text"] and g["urteile"] == 3
    assert "Sales" in fake.aufrufe[0]["prompt"] and fake.aufrufe[0]["schritt"] == "suche_geschmack"
    assert not geschmack.faellig() and geschmack.text().startswith("Mag kleine Teams")


def test_geschmack_ohne_urteile():
    with pytest.raises(ValueError):
        geschmack.aktualisieren()
    assert geschmack.text() == "" and geschmack.laden() is None


def test_bewertung_frischt_geschmack_auf_und_nutzt_ihn(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    ids = _treffer(6)
    for i in range(3):
        treffer.urteil_setzen(ids[i], "dislike", "")
    bewertung.bewerten("fa")
    assert [a["schritt"] for a in fake.aufrufe] == ["suche_geschmack", "suche_bewertung"]
    assert "Mag kleine Teams" in fake.aufrufe[1]["prompt"]


# ------------------------------------------------------------------ ATS raten

def test_ats_raten_probiert_kennungen(monkeypatch):
    def handler(r: httpx.Request) -> httpx.Response:
        if str(r.url).startswith("https://api.lever.co/v0/postings/beyondpresence"):
            return httpx.Response(200, json=[])
        return httpx.Response(404)
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    assert firmen.ats_raten("Beyond Presence", "https://www.beyondpresence.ai") == ("lever", "beyondpresence")
    assert firmen.ats_raten("Unbekannt AG", "") is None


def test_kennungen_aus_name_und_domain():
    assert firmen.kennungen("Beyond Presence GmbH", "https://www.beyondpresence.ai/careers") == ["beyond-presence", "beyondpresence"]
    assert firmen.kennungen("N26", "https://n26.com") == ["n26"]
    assert firmen.kennungen("Trade Republic", "https://traderepublic.com") == ["trade-republic", "traderepublic"]


def test_kennungen_mit_akzent_und_jobboerse():
    assert firmen.kennungen("FORTĒA", "") == ["fortea"]
    assert firmen.kennungen("oculai", "https://join.com/companies/oculai/123") == ["oculai"]
    assert firmen.kennungen("Bling", "https://berlinstartupjobs.com/internships/x") == ["bling"]


def test_jobboerse_wird_nicht_durchsucht(monkeypatch):
    def nie(r):
        raise AssertionError("Jobbörsen-Seite darf nicht nach Bewerbungssystemen durchsucht werden")
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(nie)))
    ats, kennung, hinweis = firmen.erkennen("https://join.com/companies/oculai/15946867-founders-associate")
    assert ats == "" and "Jobbörse" in hinweis
    assert firmen.erkennen("https://jobs.lever.co/acme")[:2] == ("lever", "acme")


def test_geschmack_gewichtet_top(monkeypatch):
    fake = Fake()
    monkeypatch.setattr(llm, "aufrufen", fake)
    ids = _treffer(3)
    treffer.urteil_setzen(ids[0], "top", "")
    treffer.urteil_setzen(ids[1], "like", "")
    treffer.urteil_setzen(ids[2], "dislike", "")
    geschmack.aktualisieren()
    p = fake.aufrufe[0]["prompt"]
    assert "++ Founders Associate 0" in p and "+ Founders Associate 1" in p and "- Founders Associate 2" in p
