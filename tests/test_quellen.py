"""Adapter der Stellenquellen mit nachgebauten Antworten (kein Netz)."""
from __future__ import annotations

import json
from typing import Callable, Dict, List

import httpx
import pytest

from cvpipe import quellen

LINKEDIN_HTML = """<li><div class="base-card" data-entity-urn="urn:li:jobPosting:4476640956">
<a class="base-card__full-link" href="https://de.linkedin.com/jobs/view/founders-associate-at-x-4476640956?position=1&amp;refId=abc"></a>
<h3 class="base-search-card__title"> Founders Associate </h3>
<h4 class="base-search-card__subtitle"><a href="#"> Logistica OS </a></h4>
<span class="job-search-card__location"> Munich, Bavaria, Germany </span>
<time class="job-search-card__listdate" datetime="2026-10-14">5 days ago</time></div></li>
<li><div class="base-card" data-entity-urn="urn:li:jobPosting:1"><h3 class="base-search-card__title">Ohne Link</h3></div></li>"""

BA = {"maxErgebnisse": 1, "ergebnisliste": [{
    "stellenangebotsart": "PRAKTIKUM_TRAINEE", "stellenangebotsTitel": "Praktikum Founders Office (m/w/d)",
    "arbeitszeitVollzeit": True, "eintrittszeitraum": {"von": "2027-01-01"},
    "stellenlokationen": [{"adresse": {"ort": "München", "land": "DEUTSCHLAND"}}],
    "veroeffentlichungszeitraum": {"von": "2026-10-10"}, "firma": "Startup GmbH", "referenznummer": "10001-1-S",
    "hauptberuf": "Assistent/in"}]}

PERSONIO_XML = """<?xml version="1.0" encoding="UTF-8"?><workzag-jobs><position><id>42</id><office>Berlin</office>
<name>Working Student Strategy</name><jobDescriptions><jobDescription><name>Aufgaben</name><value>&lt;p&gt;Analysen&lt;/p&gt;</value></jobDescription></jobDescriptions>
<employmentType>working_student</employmentType><schedule>part-time</schedule><createdAt>2026-10-01T10:00:00+00:00</createdAt></position></workzag-jobs>"""


def _netz(monkeypatch, routen: Dict[str, Callable[[httpx.Request], httpx.Response]]) -> List[httpx.Request]:
    """Ersetzt den HTTP-Client. routen: Teil der URL → Antwortfunktion."""
    anfragen: List[httpx.Request] = []

    def handler(req: httpx.Request) -> httpx.Response:
        anfragen.append(req)
        for teil, fn in routen.items():
            if teil in str(req.url):
                return fn(req)
        return httpx.Response(404, text="unbekannt")

    monkeypatch.setattr(quellen, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    monkeypatch.setattr(quellen.time, "sleep", lambda s: None)
    return anfragen


# ------------------------------------------------------------------ Erkennung

@pytest.mark.parametrize("titel, typ, art", [
    ("Praktikant Business Development (m/w/d)", "", "praktikum"),
    ("Founders Associate Intern", "", "praktikum"),
    ("Internship Venture Capital", "", "praktikum"),
    ("Werkstudent Strategy", "", "werkstudent"),
    ("Working Student Ops", "", "werkstudent"),
    ("Masterarbeit Logistik", "", "abschlussarbeit"),
    ("Founders Associate", "", ""),
    ("Analyst", "intern", "praktikum"),
    ("Analyst", "PRAKTIKUM_TRAINEE", "praktikum"),
    ("Analyst", "working_student", "werkstudent"),
    ("Internal Audit Manager", "", ""),
])
def test_art_erkennen(titel, typ, art):
    assert quellen.art_erkennen(titel, typ) == art


def test_neu_treffer_kuerzt_und_vervollstaendigt():
    t = quellen.neu_treffer(quelle="x", extern_id="1", titel=" A ", firma="F", url="u", kurztext="<p>" + "x" * 900 + "</p>")
    assert t["titel"] == "A" and len(t["kurztext"]) <= quellen.KURZTEXT + 1
    assert t["id"] == "x:1" and t["art"] == "" and t["remote"] is None


# ------------------------------------------------------------------ Adapter

def test_arbeitsagentur(monkeypatch):
    anfragen = _netz(monkeypatch, {"arbeitsagentur": lambda r: httpx.Response(200, json=BA)})
    t = quellen.arbeitsagentur("Founders Associate", ["praktikum"], {"max_alter_tage": 30})
    assert len(t) == 1 and t[0]["art"] == "praktikum" and t[0]["ort"] == "München"
    assert t[0]["url"].endswith("/jobdetail/10001-1-S") and t[0]["eintritt"] == "2027-01"
    assert anfragen[0].headers["X-API-Key"] == "jobboerse-jobsuche"
    assert "angebotsart" not in anfragen[0].url.params  # Art filtert die Pipeline selbst, sonst fehlen z. B. Founders Associates
    assert anfragen[0].url.params["veroeffentlichtseit"] == "30"


def test_arbeitsagentur_ohne_treffer(monkeypatch):
    _netz(monkeypatch, {"arbeitsagentur": lambda r: httpx.Response(200, json={"maxErgebnisse": 0, "facetten": {}})})
    assert quellen.arbeitsagentur("x", [], {}) == []


def test_arbeitnow_mit_cache(monkeypatch):
    seite = {"data": [{"slug": "a-1", "company_name": "C", "title": "Founders Associate", "description": "<p>Hi</p>",
                       "remote": True, "url": "https://arbeitnow.com/a-1", "tags": [], "job_types": ["Internship"],
                       "location": "Berlin", "created_at": 1792411284}], "links": {"next": None}}
    anfragen = _netz(monkeypatch, {"arbeitnow": lambda r: httpx.Response(200, json=seite)})
    t = quellen.arbeitnow({"arbeitnow_seiten": 2})
    assert t[0]["remote"] is True and t[0]["art"] == "praktikum" and t[0]["veroeffentlicht"] == "2026-10-19"
    quellen.arbeitnow({"arbeitnow_seiten": 2})
    assert len(anfragen) == 1  # zweiter Abruf aus dem Cache, keine weitere Seite (next fehlt)


def test_linkedin(monkeypatch):
    anfragen = _netz(monkeypatch, {"linkedin": lambda r: httpx.Response(200, text=LINKEDIN_HTML if r.url.params["start"] == "0" else "")})
    t = quellen.linkedin("Founders Associate", {"linkedin_ort": "Germany", "linkedin_max_seiten": 3})
    assert len(t) == 1
    assert t[0]["id"] == "linkedin:4476640956" and t[0]["firma"] == "Logistica OS"
    assert t[0]["url"] == "https://www.linkedin.com/jobs/view/4476640956" and t[0]["veroeffentlicht"] == "2026-10-14"
    assert len(anfragen) == 2  # leere zweite Seite beendet die Suche
    assert "cookie" not in {k.lower() for k in anfragen[0].headers}


def test_linkedin_gesperrt(monkeypatch):
    _netz(monkeypatch, {"linkedin": lambda r: httpx.Response(429)})
    with pytest.raises(quellen.QuelleGesperrt):
        quellen.linkedin("x", {})


@pytest.mark.parametrize("ats, antwort, erwartet", [
    ("greenhouse", {"jobs": [{"id": 7, "title": "Strategy Intern", "location": {"name": "Berlin"},
                              "absolute_url": "https://x/7", "first_published": "2026-10-01T09:00:00-04:00", "content": "&lt;p&gt;Hallo&lt;/p&gt;"}]},
     {"id": "greenhouse:acme:7", "ort": "Berlin", "art": "praktikum", "kurztext": "Hallo"}),
    ("lever", [{"id": "ab", "text": "Founders Associate", "categories": {"location": "Munich", "commitment": "Internship"},
                "hostedUrl": "https://jobs.lever.co/acme/ab", "createdAt": 1790000000000, "descriptionPlain": "Text", "workplaceType": "remote"}],
     {"id": "lever:acme:ab", "art": "praktikum", "remote": True}),
    ("ashby", {"jobs": [{"id": "u1", "title": "BizOps Associate", "location": "Berlin", "employmentType": "Intern",
                         "isRemote": False, "jobUrl": "https://jobs.ashbyhq.com/acme/u1", "publishedAt": "2026-10-02T00:00:00+00:00",
                         "descriptionPlain": "Text", "isListed": True},
                        {"id": "u2", "title": "Versteckt", "isListed": False, "jobUrl": "x"}]},
     {"id": "ashby:acme:u1", "art": "praktikum", "remote": False}),
])
def test_ats_adapter(monkeypatch, ats, antwort, erwartet):
    _netz(monkeypatch, {"greenhouse": lambda r: httpx.Response(200, json=antwort),
                        "lever.co": lambda r: httpx.Response(200, json=antwort),
                        "ashbyhq": lambda r: httpx.Response(200, json=antwort)})
    t = quellen.FIRMEN_ADAPTER[ats]("acme", "ACME")
    assert len(t) == 1 and t[0]["firma"] == "ACME"
    for k, v in erwartet.items():
        assert t[0][k] == v


def test_personio(monkeypatch):
    _netz(monkeypatch, {"personio": lambda r: httpx.Response(200, text=PERSONIO_XML)})
    t = quellen.personio("acme", "ACME")
    assert t[0]["art"] == "werkstudent" and t[0]["umfang"] == "teilzeit"
    assert t[0]["url"] == "https://acme.jobs.personio.de/job/42" and "Analysen" in t[0]["kurztext"]


def test_fehlerhafte_antwort_gibt_lesbaren_fehler(monkeypatch):
    _netz(monkeypatch, {"greenhouse": lambda r: httpx.Response(500, text="kaputt")})
    with pytest.raises(quellen.QuellenFehler, match="greenhouse"):
        quellen.greenhouse("acme", "ACME")
    _netz(monkeypatch, {"greenhouse": lambda r: httpx.Response(200, text="kein json")})
    with pytest.raises(quellen.QuellenFehler):
        quellen.greenhouse("acme2", "ACME")


def test_cache_datei_liegt_in_suche(monkeypatch, suchordner):
    _netz(monkeypatch, {"arbeitnow": lambda r: httpx.Response(200, json={"data": [], "links": {}})})
    quellen.arbeitnow({})
    assert list((suchordner / "cache").glob("*.json"))
    assert json.loads(next((suchordner / "cache").glob("*.json")).read_text())["zeit"]


# ------------------------------------------------------------------ Getro (VC-Jobboards)

def _getro_job(i: int, **extra) -> Dict:
    return {"id": i, "title": f"Job {i}", "url": f"https://jobs.ashbyhq.com/x/{i}", "locations": ["Munich, Germany"],
            "work_mode": "on_site", "seniority": "mid_senior", "created_at": 1791207659,
            "organization": {"id": 3316342, "name": "SpAItial", "slug": "spaitial"}, **extra}


def test_getro_blaettert_und_nimmt_portfoliofirma(monkeypatch):
    alle = [_getro_job(1, title="Founders Associate Intern", seniority="internship", work_mode="remote",
                       locations=["Berlin, Germany", "Remote"]), *[_getro_job(i) for i in range(2, 26)]]

    def antwort(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        start = body["page"] * quellen.GETRO_JE_SEITE
        return httpx.Response(200, json={"results": {"jobs": alle[start:start + quellen.GETRO_JE_SEITE], "count": len(alle)}})

    anfragen = _netz(monkeypatch, {"api.getro.com": antwort})
    t = quellen.getro("617", "Earlybird")
    assert len(t) == 25 and len(anfragen) == 2  # count erreicht: keine leere dritte Seite
    assert anfragen[0].method == "POST" and anfragen[0].url.path == "/api/v2/collections/617/search/jobs"
    assert anfragen[0].headers["accept"] == "application/json"
    assert [json.loads(a.content)["page"] for a in anfragen] == [0, 1]
    erster = t[0]
    assert erster["id"] == "getro:617:1" and erster["quelle"] == "getro" and erster["firma"] == "SpAItial"
    assert erster["art"] == "praktikum" and erster["remote"] is True and erster["ort"] == "Berlin, Germany, Remote"
    assert erster["url"] == "https://jobs.ashbyhq.com/x/1" and erster["veroeffentlicht"] == "2026-10-05"
    assert t[1]["remote"] is False and t[1]["art"] == ""


def test_getro_nur_eine_portfoliofirma_und_cache(monkeypatch):
    anfragen = _netz(monkeypatch, {"api.getro.com": lambda r: httpx.Response(
        200, json={"results": {"jobs": [_getro_job(1, organization={})], "count": 1}})})
    t = quellen.getro("617:3316342", "SpAItial")
    assert t[0]["firma"] == "SpAItial"  # ohne Angabe zur Organisation gilt der Name auf der Merkliste
    assert json.loads(anfragen[0].content)["filters"]["organization.id"] == [3316342]
    quellen.getro("617:3316342", "SpAItial")
    assert len(anfragen) == 1  # zweiter Abruf aus dem Cache


@pytest.mark.parametrize("antwort, muster", [
    (httpx.Response(404), "404"),
    (httpx.Response(200, json={"error": "x"}), "unerwartete"),
    (httpx.Response(200, json={"results": {"jobs": None}}), "unerwartete"),
])
def test_getro_fehler(monkeypatch, antwort, muster):
    _netz(monkeypatch, {"api.getro.com": lambda r: antwort})
    with pytest.raises(quellen.QuellenFehler, match=muster):
        quellen.getro("617", "Earlybird")


def test_getro_ungueltige_kennung():
    with pytest.raises(quellen.QuellenFehler, match="Kennung"):
        quellen.getro("earlybird", "Earlybird")
