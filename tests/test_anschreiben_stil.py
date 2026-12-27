"""Stilvorgaben fürs Anschreiben: Du/Sie-Form und Anrede-Regel des Unternehmenstyps dürfen sich nicht überschreiben."""
from __future__ import annotations

import pytest

from cvpipe import prompts


@pytest.mark.parametrize("typ", sorted(prompts.TYPEN))
def test_stilblock_deutsch_fuer_jeden_typ(typ):
    block = prompts._stil_block({"unternehmenstyp": typ, "anrede_form": "du"}, {}, "de")
    assert "Anrede-Form: Du-Form" in block
    assert f"Anrede: {prompts.TYPEN[typ]['anrede']}" in block


def test_manuelle_wahl_schlaegt_anzeige():
    st = prompts.stil_bestimmen({"unternehmenstyp": "startup", "anrede_form": "du"}, {"stil": {"anrede": "sie"}})
    assert st["form"] == "sie" and st["typ"] == "startup"
    assert st["anrede"] == prompts.TYPEN["startup"]["anrede"]


def test_unklar_wird_sie_form():
    block = prompts._stil_block({"unternehmenstyp": "konzern"}, {}, "de")
    assert "Anrede-Form: Sie-Form (im Zweifel)" in block


def test_englisch_ton_nach_form():
    assert "casual-friendly" in prompts._stil_block({"unternehmenstyp": "startup", "anrede_form": "du"}, {}, "en")
    assert "professional" in prompts._stil_block({"unternehmenstyp": "startup", "anrede_form": "sie"}, {}, "en")
