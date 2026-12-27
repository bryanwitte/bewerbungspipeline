"""Anlagenzeile: englische Anschreiben nennen Dokumente englisch (z. B. Transcript of Records statt Notenspiegel)."""
from cvpipe import dokumente


def test_englisch_aus_art():
    m = {"titel": "Notenspiegel B.Sc. (TU Musterstadt)", "art": "notenspiegel", "aussteller": "TU Musterstadt University"}
    assert dokumente.anlagen_name(m, "en") == "Transcript of Records"
    assert dokumente.anlagen_name(m, "de") == "Notenspiegel B.Sc. (TU Musterstadt)"


def test_zeugnis_mit_aussteller_und_eigener_titel():
    m = {"titel": "Praktikumszeugnis Muster Luftfahrt", "art": "praktikumszeugnis", "aussteller": "Muster Luftfahrt GmbH, Bremen"}
    assert dokumente.anlagen_name(m, "en") == "Internship reference (Muster Luftfahrt GmbH)"
    assert dokumente.anlagen_name({**m, "titel_en": "Internship certificate Muster Luftfahrt"}, "en") == "Internship certificate Muster Luftfahrt"


def test_unbekannte_art_behaelt_titel():
    assert dokumente.anlagen_name({"titel": "Portfolio", "art": "sonstiges"}, "en") == "Portfolio"
