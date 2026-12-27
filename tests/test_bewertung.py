"""Phase 3: Bewertung in Paketen, Urteile (Likes), Volltext und Bewerbung aus einem Treffer (ohne Claude/Netz)."""
from __future__ import annotations

import re
from typing import Any, Dict, List

import httpx
import pytest

from cvpipe import bewertung, llm, pipeline, quellen, stelle, suchprofil, treffer

PROFIL = {
    "zusammenfassung": "Praktikum vor dem Master.",
    "hart": {"arten": ["praktikum"], "orte": ["Berlin"]},
    "weich": [{"text": "Nähe zu Gründern", "gewicht": "hoch"}],
    "kategorien": [{"id": "fa", "name": "Founders Associate", "beschreibung": "rechte Hand", "suchbegriffe": ["Founders Associate"]}],
}


def _speichern(anzahl: int, **extra: Any) -> List[str]:
    """Legt Treffer direkt in der Ablage an und gibt ihre IDs zurück."""
    alle = {}
    for i in range(anzahl):
        t = quellen.neu_treffer(quelle="test", extern_id=str(i), titel=f"Founders Associate {i}", firma=f"Firma {i}",
                                url=f"https://x/{i}", ort="Berlin", kurztext="Rechte Hand der Gründer.")
        alle[f"k{i}"] = {**t, "quellen": [{"quelle": "test", "id": t["id"], "url": t["url"]}], "kategorien": ["fa"],
                         "status": "neu", "gefunden": "2026-10-19T10:00:00", "gesehen": "2026-10-19T10:00:00", **extra}
    treffer._schreiben({"treffer": alle, "laeufe": []})
    return [t["id"] for t in alle.values()]


class FakeClaude:
    def __init__(self, fehler_ab: int = 99):
        self.prompts: List[str] = []
        self.fehler_ab = fehler_ab

    def __call__(self, prompt, schema, system, modell="sonnet", **kw):
        self.prompts.append(prompt)
        if len(self.prompts) >= self.fehler_ab:
            raise llm.LLMFehler("Limit erreicht")
        nrs = [int(n) for n in re.findall(r"^\[(\d+)\]", prompt, re.M)]
        return {"bewertungen": [{"nr": n, "passung": 70 + n % 3 if n != nrs[0] else 140, "begruendung": "Passt gut.",
                                 "bereich": "Founders Office", "firmentyp": "startup", "zeitraum": "passt"} for n in nrs]
                + [{"nr": 999, "passung": 1, "begruendung": "erfunden", "bereich": "", "firmentyp": "unklar", "zeitraum": "unklar"}]}


@pytest.fixture(autouse=True)
def profil(monkeypatch):
    suchprofil.profil_speichern(PROFIL)
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "paket_groesse": 25, "max_treffer_pro_lauf": 100})


# ------------------------------------------------------------------ Bewertung

def test_bewerten_in_paketen(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(llm, "aufrufen", fake)
    _speichern(30)
    r = bewertung.bewerten("fa")
    assert r == {"bewertet": 30, "offen": 0}
    assert len(fake.prompts) == 2
    assert "Nähe zu Gründern" in fake.prompts[0] and "Founders Associate 0" in fake.prompts[0]
    b = [t["bewertung"] for t in treffer.liste("fa")]
    assert all(0 <= x["passung"] <= 100 for x in b) and max(x["passung"] for x in b) == 100
    assert b[0]["firmentyp"] == "startup" and b[0]["zeit"]
    assert bewertung.bewerten("fa") == {"bewertet": 0, "offen": 0}  # schon bewertet: kein weiterer Aufruf
    assert len(fake.prompts) == 2


def test_bewerten_beachtet_obergrenze_und_ausgeblendete(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(llm, "aufrufen", fake)
    monkeypatch.setattr(treffer, "_cfg", lambda: {**treffer.STANDARD, "paket_groesse": 10, "max_treffer_pro_lauf": 20})
    ids = _speichern(25)
    treffer.status_setzen(ids[0], "ausgeblendet")
    r = bewertung.bewerten("fa")
    assert r == {"bewertet": 20, "offen": 4} and len(fake.prompts) == 2


def test_fehler_mitten_drin_behaelt_fortschritt(monkeypatch):
    monkeypatch.setattr(llm, "aufrufen", FakeClaude(fehler_ab=2))
    _speichern(30)
    with pytest.raises(llm.LLMFehler, match="25 Treffer sind schon bewertet"):
        bewertung.bewerten("fa")
    assert sum(1 for t in treffer.liste("fa") if t.get("bewertung")) == 25


def test_vorlieben_landen_im_prompt(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(llm, "aufrufen", fake)
    ids = _speichern(3)
    treffer.urteil_setzen(ids[0], "like", "")
    treffer.urteil_setzen(ids[1], "dislike", "zu vertriebslastig")
    bewertung.bewerten("fa")
    assert "zu vertriebslastig" in fake.prompts[0] and "Firma 0" in fake.prompts[0]


def test_bewerten_ohne_profil_oder_kategorie(suchordner):
    (suchordner / "profil.yaml").unlink()
    with pytest.raises(ValueError, match="Suchprofil"):
        bewertung.bewerten("fa")
    suchprofil.profil_speichern(PROFIL)
    with pytest.raises(ValueError, match="Kategorie"):
        bewertung.bewerten("nix")


# ------------------------------------------------------------------ Urteile

def test_urteil_setzt_status_und_laesst_sich_zuruecknehmen():
    tid = _speichern(1)[0]
    assert treffer.urteil_setzen(tid, "like", "")["status"] == "gemerkt"
    t = treffer.urteil_setzen(tid, "dislike", "Konzern")
    assert t["status"] == "ausgeblendet" and t["urteil"] == "dislike" and t["urteil_grund"] == "Konzern"
    t = treffer.urteil_setzen(tid, "", "")
    assert t["status"] == "neu" and t["urteil"] is None
    with pytest.raises(ValueError):
        treffer.urteil_setzen(tid, "super", "")


def test_vorlieben_neueste_zuerst():
    ids = _speichern(3)
    treffer.urteil_setzen(ids[0], "like", "")
    treffer.urteil_setzen(ids[2], "dislike", "Sales")
    v = treffer.vorlieben()
    assert [x["titel"] for x in v["gefallen"]] == ["Founders Associate 0"]
    assert v["nicht_gefallen"][0]["grund"] == "Sales"


# ------------------------------------------------------------------ Volltext und Bewerbung

def _netz(monkeypatch, handler):
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))


def test_volltext_linkedin(monkeypatch):
    html = '<div class="show-more-less-html__markup">' + "Aufgaben im Founders Office. " * 30 + "</div>"
    _netz(monkeypatch, lambda r: httpx.Response(200, text=html) if "jobPosting/123" in str(r.url) else httpx.Response(404))
    t = {"titel": "FA", "firma": "X", "ort": "Berlin", "quellen": [{"quelle": "linkedin", "id": "linkedin:123", "url": "u"}]}
    text = quellen.volltext(t)
    assert text.startswith("FA\nX\nBerlin") and "Founders Office" in text


def test_volltext_arbeitsagentur(monkeypatch):
    seen = []

    def handler(r):
        seen.append(r)
        return httpx.Response(200, json={"stellenangebotsBeschreibung": "Beschreibung " * 60})
    _netz(monkeypatch, handler)
    t = {"titel": "FA", "firma": "X", "ort": "", "quellen": [{"quelle": "arbeitsagentur", "id": "arbeitsagentur:10001-1-S", "url": "u"}]}
    assert "Beschreibung" in quellen.volltext(t)
    assert seen[0].url.path.endswith("/MTAwMDEtMS1T") and seen[0].headers["X-API-Key"] == "jobboerse-jobsuche"


def test_volltext_rueckfall_und_fehler(monkeypatch):
    monkeypatch.setattr(stelle, "laden", lambda url: {"text": "Lange Anzeige " * 50})
    t = {"titel": "FA", "firma": "X", "ort": "", "quellen": [{"quelle": "lever", "id": "lever:a:1", "url": "https://jobs.lever.co/a/1"}]}
    assert "Lange Anzeige" in quellen.volltext(t)

    def kaputt(url):
        raise stelle.StellenFehler("Login nötig")
    monkeypatch.setattr(stelle, "laden", kaputt)
    with pytest.raises(quellen.QuellenFehler, match="einfügen"):
        quellen.volltext(t)


def test_bewerbung_aus_treffer(monkeypatch):
    tid = _speichern(1, bewertung={"passung": 80, "firmentyp": "startup"})[0]
    monkeypatch.setattr(quellen, "volltext", lambda t: "Volltext " * 60)
    aufrufe: List[Dict[str, Any]] = []

    def neue_bewerbung(url, text, sprache, fp, **kw):
        aufrufe.append({"url": url, "text": text, **kw})
        return "2026-10-19_1200_firma-0_fa"
    monkeypatch.setattr(pipeline, "neue_bewerbung", neue_bewerbung)
    bid = bewertung.bewerbung_erstellen(tid)
    assert bid == "2026-10-19_1200_firma-0_fa"
    assert aufrufe[0]["url"] == "https://x/0" and aufrufe[0]["stil"]["typ"] == "startup"
    t = treffer.finden(tid)
    assert t["bewerbung"] == bid and t["status"] == "gemerkt"
    with pytest.raises(KeyError):
        bewertung.bewerbung_erstellen("gibt-es-nicht")


def test_vorlieben_ohne_gerade_bewertete():
    ids = _speichern(2)
    treffer.urteil_setzen(ids[0], "like", "")
    assert treffer.vorlieben(ausser=(ids[0],))["gefallen"] == []


def test_finden_sucht_und_bewertet(monkeypatch):
    gelaufen = []
    monkeypatch.setattr(treffer, "suchlauf", lambda kid, fp=None, orte=None: gelaufen.append(kid) or {"neu": 3})
    monkeypatch.setattr(bewertung, "bewerten", lambda kid, fp=None, wunsch="": {"bewertet": 3, "offen": 0})
    assert bewertung.finden("fa") == {"firmen": None, "lauf": {"neu": 3}, "bewertung": {"bewertet": 3, "offen": 0}}
    assert bewertung.finden("fa", mit_bewertung=False) == {"firmen": None, "lauf": {"neu": 3}, "bewertung": None}
    assert gelaufen == ["fa", "fa"]


def test_finden_bewertung_scheitert_suche_bleibt(monkeypatch):
    monkeypatch.setattr(treffer, "suchlauf", lambda kid, fp=None, orte=None: {"neu": 2})

    def kaputt(kid, fp=None, wunsch=""):
        raise llm.LLMFehler("Limit erreicht")
    monkeypatch.setattr(bewertung, "bewerten", kaputt)
    r = bewertung.finden("fa")
    assert r["lauf"] == {"neu": 2} and "Limit erreicht" in r["bewertung_fehler"]


def test_finden_mit_firmen_sucht_firmen_vor_dem_suchlauf(monkeypatch):
    from cvpipe import initiativ
    reihenfolge = []
    monkeypatch.setattr(initiativ, "suchen", lambda kid, fp=None, **kw: reihenfolge.append(("firmen", kw)) or {"neu_firmen": 2})
    monkeypatch.setattr(treffer, "suchlauf", lambda kid, fp=None, orte=None: reihenfolge.append(("suchlauf", orte)) or {"neu": 1})
    monkeypatch.setattr(bewertung, "bewerten", lambda kid, fp=None, wunsch="": reihenfolge.append(("bewerten", wunsch)) or {"bewertet": 1, "offen": 0})
    r = bewertung.finden("fa", mit_firmen=True, wunsch="nur Seed", orte=["Aachen"])
    assert reihenfolge == [("firmen", {"wunsch": "nur Seed", "orte": ["Aachen"]}), ("suchlauf", ["Aachen"]), ("bewerten", "nur Seed")]
    assert r["firmen"] == {"neu_firmen": 2}


def test_wunsch_landet_in_der_bewertung(monkeypatch):
    fake = FakeClaude()
    monkeypatch.setattr(llm, "aufrufen", fake)
    _speichern(2)
    bewertung.bewerten("fa", wunsch="Bitte nur Firmen in Aachen")
    assert "Bitte nur Firmen in Aachen" in fake.prompts[0] and "Vorrang" in fake.prompts[0]
