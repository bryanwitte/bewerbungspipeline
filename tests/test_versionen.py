"""Mit einer älteren Lebenslauf-Version weiterarbeiten (in einem Testordner, echte Bewerbungen bleiben unberührt)."""
from __future__ import annotations

import json

import pytest

from cvpipe import db, pdf, pipeline

BID = "2026-11-05_1200_ACME_Praktikum"


@pytest.fixture
def bewerbung(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "BEWERBUNGEN", tmp_path)
    monkeypatch.setattr(pdf, "seiten", lambda p: 2 if p.name == "v3.pdf" else 1)
    o = tmp_path / BID
    o.mkdir()
    for v in range(1, 5):
        (o / f"v{v}.json").write_text(json.dumps({"headline": f"Version {v}"}), encoding="utf-8")
        (o / f"v{v}.docx").write_bytes(f"docx {v}".encode())
        (o / f"v{v}.pdf").write_bytes(f"pdf {v}".encode())
    m = {"id": BID, "firma": "ACME", "sprache": "de", "version": 4, "seiten": 1, "warnungen": ["Andere Warnung"]}
    (o / "meta.json").write_text(json.dumps(m), encoding="utf-8")
    return o


def test_aeltere_version_wird_aktuell(bewerbung):
    m = pipeline.version_waehlen(BID, 2)
    assert m["version"] == 2 and pipeline.meta(BID)["version"] == 2
    name = pipeline._dateiname(m)
    assert (bewerbung / f"{name}.pdf").read_bytes() == b"pdf 2"
    assert (bewerbung / f"{name}.docx").read_bytes() == b"docx 2"
    assert pipeline.versionen(bewerbung, m) == [1, 2, 3, 4]


def test_seitenwarnung_folgt_der_gewaehlten_version(bewerbung):
    m = pipeline.version_waehlen(BID, 3)
    assert m["seiten"] == 2 and any(w.startswith("Lebenslauf hat 2 Seiten") for w in m["warnungen"])
    m = pipeline.version_waehlen(BID, 2)
    assert m["warnungen"] == ["Andere Warnung"]


def test_unbekannte_version(bewerbung):
    with pytest.raises(ValueError, match="Version 9"):
        pipeline.version_waehlen(BID, 9)


def test_neue_version_nach_der_hoechsten_mit_basis(bewerbung):
    pipeline.version_waehlen(BID, 2)
    o, m = bewerbung, pipeline.meta(BID)
    assert pipeline._naechste_version(o, m) == 5
    m = pipeline._basis_merken(m, 5)
    assert m["basis"] == {"5": 2}
    assert "basis" not in pipeline._basis_merken({"version": 4}, 5)  # normale Fortsetzung braucht keinen Vermerk
