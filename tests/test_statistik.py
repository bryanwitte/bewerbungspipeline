"""Statistik: Kennzahlen, Sankey und Einstellungen aus synthetischen Bewerbungen."""
from __future__ import annotations

import json
from datetime import datetime

from cvpipe import db, statistik


def _bew(root, bid, verlauf, **extra):
    o = root / bid
    o.mkdir(parents=True)
    m = {"id": bid, "firma": extra.get("firma", "Acme"), "rolle": "Praktikum", "erstellt": verlauf[0][1],
         "status": verlauf[-1][0], "status_verlauf": [{"status": s, "zeit": z} for s, z in verlauf],
         "passung": {"score": extra.get("score", 60)}}
    (o / "meta.json").write_text(json.dumps(m), encoding="utf-8")
    (o / "stelle.json").write_text(json.dumps({"unternehmenstyp": extra.get("typ", "startup")}), encoding="utf-8")


def test_berechnen(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    monkeypatch.setattr(db, "nutzung", lambda tage=7: [{"neu": 100, "cache": 0, "aus": 50, "sek": 60}])
    monkeypatch.setattr(statistik, "_suche", lambda: {})
    _bew(tmp_path, "a", [("entwurf", "2026-11-01T10:00:00"), ("abgeschickt", "2026-11-01T11:00:00"), ("gespraech", "2026-11-03T09:00:00")])
    _bew(tmp_path, "b", [("entwurf", "2026-11-02T10:00:00"), ("abgelehnt", "2026-11-05T10:00:00")], score=30)
    _bew(tmp_path, "c", [("entwurf", "2026-11-02T10:00:00"), ("abgeschickt", "2026-11-02T20:00:00")], firma="Acme (Uni)")
    _bew(tmp_path, "d", [("entwurf", "2026-12-09T10:00:00"), ("abgeschickt", "2026-12-09T10:30:00")])
    _bew(tmp_path, "e", [("entwurf", "2026-12-10T10:00:00")])
    s = statistik.berechnen(datetime(2026, 12, 11, 12))
    k = s["kennzahlen"]
    assert (k["erstellt"], k["abgeschickt"], k["entwuerfe"]) == (5, 4, 1)  # b zählt als verschickt (direkt auf Absage gesetzt)
    assert (k["antworten"], k["gespraeche"], k["absagen"], k["keine_antwort"], k["offen"]) == (2, 1, 1, 1, 1)
    assert k["antwortquote"] == 0.5
    links = {(l["von"], l["nach"]): l["wert"] for l in s["sankey"]["links"]}
    assert links[("Erstellt", "Abgeschickt")] == 4 and links[("Erstellt", "Nicht abgeschickt")] == 1
    assert links[("Rückmeldung", "Gespräch")] == 1 and links[("Rückmeldung", "Absage")] == 1
    assert links[("Abgeschickt", "Noch offen")] == 1 and links[("Abgeschickt", "Keine Antwort (30+ Tage)")] == 1
    assert sum(t["abgeschickt"] for t in s["tage"]) == 4 and s["tage"][-1]["summe"] == 4
    assert s["fakten"]["lieblingsfirmen"] == [{"firma": "Acme", "anzahl": 5}]
    assert sum(map(sum, s["heatmap"]["werte"])) == 4
    assert s["ki"]["tokens_pro_bewerbung"] == 38


def test_einstellungen_speichern_behaelt_kommentare(tmp_path, monkeypatch):
    (tmp_path / "config.yaml").write_text("# Kopf\nfoto:\n  de: true   # Kommentar\n  en: false\nmax_seiten: 1\n", encoding="utf-8")
    monkeypatch.setattr(db, "ROOT", tmp_path)
    neu = {e["pfad"]: e["wert"] for e in db.einstellungen_speichern({"foto.en": True, "max_seiten": 2, "zahlen.usa": "sparsam"})}
    assert neu["foto.en"] is True and neu["max_seiten"] == 2 and neu["zahlen.usa"] == "sparsam"
    text = (tmp_path / "config.yaml").read_text(encoding="utf-8")
    assert "# Kopf" in text and "# Kommentar" in text
    import pytest
    with pytest.raises(ValueError):
        db.einstellungen_speichern({"claude_befehl": "rm"})
    with pytest.raises(ValueError):
        db.einstellungen_speichern({"max_seiten": 7})
