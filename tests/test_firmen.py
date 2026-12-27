"""Firmen-Merkliste und Erkennung des Bewerbungssystems (ATS) ohne Netz."""
from __future__ import annotations

import httpx
import pytest

from cvpipe import firmen, quellen


@pytest.mark.parametrize("url, erwartet", [
    ("https://boards.greenhouse.io/n26", ("greenhouse", "n26")),
    ("https://job-boards.eu.greenhouse.io/celonis/jobs/123", ("greenhouse", "celonis")),
    ("https://jobs.lever.co/acme/abc-123", ("lever", "acme")),
    ("https://jobs.eu.lever.co/acme", ("lever", "acme")),
    ("https://jobs.ashbyhq.com/trade-republic", ("ashby", "trade-republic")),
    ("https://taxfix.jobs.personio.de/", ("personio", "taxfix")),
    ("https://acme.jobs.personio.com/job/1", ("personio", "acme")),
    ("https://example.com/karriere", None),
])
def test_ats_aus_text(url, erwartet):
    assert firmen.ats_aus_text(url) == erwartet


def test_ats_im_seiteninhalt():
    html = '<iframe src="https://boards.greenhouse.io/embed/job_board?for=acme&b=x"></iframe>'
    assert firmen.ats_aus_text(html) == ("greenhouse", "acme")


def _netz(monkeypatch, antwort: httpx.Response):
    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(lambda r: antwort)))


def test_hinzufuegen_erkennt_ats_aus_seite(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text='<a href="https://jobs.ashbyhq.com/acme">Jobs</a>'))
    f = firmen.hinzufuegen("ACME", "https://acme.com/careers")
    assert f["id"] == "acme" and f["ats"] == "ashby" and f["kennung"] == "acme"
    assert firmen.liste()[0]["name"] == "ACME"


def test_hinzufuegen_ohne_erkennung_speichert_trotzdem(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text="<p>Keine Jobs</p>"))
    f = firmen.hinzufuegen("Beta", "https://beta.de/jobs")
    assert f["ats"] == "" and "nicht erkannt" in f["hinweis"]


def test_hinzufuegen_doppelt_und_ungueltig(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text=""))
    firmen.hinzufuegen("ACME", "https://jobs.lever.co/acme")
    with pytest.raises(ValueError, match="schon"):
        firmen.hinzufuegen("ACME", "https://jobs.lever.co/acme")
    with pytest.raises(ValueError):
        firmen.hinzufuegen("", "https://x.de")
    with pytest.raises(ValueError):
        firmen.hinzufuegen("X", "ftp://x.de")


def test_entfernen(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text=""))
    firmen.hinzufuegen("ACME", "https://jobs.lever.co/acme")
    firmen.entfernen("acme")
    assert firmen.liste() == []
    with pytest.raises(KeyError):
        firmen.entfernen("acme")


# ------------------------------------------------------------------ Getro (VC-Jobboards)

GETRO_BOARD = ('<script>window.__GETRO_BOARD_POLICY={"network_id":"617","base_path":"/","mode":"legacy"};</script>'
               '<a href="https://jobs.ashbyhq.com/spaitial/1">Job einer Portfoliofirma</a>')


def test_getro_im_seiteninhalt_vor_den_links_der_portfoliofirmen():
    assert firmen.ats_aus_text(GETRO_BOARD) == ("getro", "617")
    assert firmen.ats_aus_text("https://api.getro.com/api/v2/collections/617/search/jobs") == ("getro", "617")


def test_hinzufuegen_vc_board(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text=GETRO_BOARD))
    f = firmen.hinzufuegen("Earlybird", "https://jobs.earlybird.com/jobs")
    assert f["ats"] == "getro" and f["kennung"] == "617" and f["hinweis"] == ""


def test_hinzufuegen_firmenseite_auf_vc_board_nimmt_nur_die_firma(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text=GETRO_BOARD + '{"company":{"id":3316342,"name":"SpAItial"}}'))
    f = firmen.hinzufuegen("SpAItial", "https://jobs.earlybird.com/companies/spaitial")
    assert f["ats"] == "getro" and f["kennung"] == "617:3316342"


def test_vc_board_auf_jobboersen_domain(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text=GETRO_BOARD))
    assert firmen.erkennen("https://jobs.cherry.vc/jobs")[:2] == ("getro", "617")
    # andere Jobbörsen werden gar nicht abgerufen, ihre Links zu fremden Systemen zählen nicht
    assert firmen.erkennen("https://www.linkedin.com/jobs/view/1")[2] == firmen.JOBBOERSE


def test_jobboersen_domain_ohne_getro_bleibt_jobboerse(monkeypatch):
    _netz(monkeypatch, httpx.Response(200, text='<a href="https://jobs.ashbyhq.com/acme">Job</a>'))
    assert firmen.erkennen("https://jobs.foo.vc/companies/acme")[:2] == ("", "")
