"""Zählung der Kontaktanfragen (LinkedIn-Einladungen, Kaltmails) für die Kachel auf Heute."""
from datetime import date

from cvpipe import kontakte, statistik


def test_anfragen_je_weg_und_woche(monkeypatch):
    ko = {"f1": {"kontakte": [
        {"status": "angefragt", "verlauf": [{"status": "angefragt", "zeit": "2026-12-15T10:00:00"}]},
        {"status": "vernetzt", "verlauf": [{"status": "angefragt", "zeit": "2026-11-01T10:00:00"}, {"status": "vernetzt"}]},
        {"status": "gemailt", "verlauf": [{"status": "gemailt", "zeit": "2026-12-16T09:00:00"}]},
        {"status": "angefragt"},                       # alt, ohne Verlauf: nur insgesamt
        {"status": "vorgeschlagen", "verlauf": []},
    ]}}
    monkeypatch.setattr(kontakte, "laden", lambda: ko)
    assert statistik._anfragen(date(2026, 12, 16)) == {"linkedin": 3, "linkedin_woche": 1, "mail": 1, "mail_woche": 1}
