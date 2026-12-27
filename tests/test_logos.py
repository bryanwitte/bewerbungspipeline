"""Firmenlogos: Domain finden, Icon wählen, als PNG cachen. Netz ist per httpx.MockTransport ersetzt."""
from __future__ import annotations

import io
import json

import httpx
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from cvpipe import kontakte, logos, pipeline, server, suchprofil, treffer


def _logo(kante: int, grund=(0, 0, 0, 0), farbe=(0, 120, 0, 255), breit=False) -> Image.Image:
    """Quadrat mit einem Logo-Balken in der Mitte (bei breit ein flacher Schriftzug)."""
    bild = Image.new("RGBA", (kante, kante), grund)
    q = kante // 4
    ImageDraw.Draw(bild).rectangle((q // 2, kante // 2 - q // 3, kante - q // 2, kante // 2 + q // 3) if breit
                                   else (q, q, kante - q, kante - q), fill=farbe)
    return bild


def _png(kante: int, **k) -> bytes:
    buf = io.BytesIO()
    _logo(kante, **k).save(buf, format="PNG")
    return buf.getvalue()


def _ico(kante: int) -> bytes:
    buf = io.BytesIO()
    _logo(kante).save(buf, format="ICO", sizes=[(16, 16), (kante, kante)])
    return buf.getvalue()


def _bewerbung(tmp_path, monkeypatch, meta):
    ordner = tmp_path / "bewerbungen" / "b1"
    ordner.mkdir(parents=True)
    (ordner / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setattr(pipeline, "ordner", lambda bid: ordner if bid == "b1" else (_ for _ in ()).throw(FileNotFoundError(bid)))
    monkeypatch.setattr(treffer, "laden", lambda: {"treffer": {}, "laeufe": []})
    monkeypatch.setattr(kontakte, "laden", lambda: {})
    monkeypatch.setattr(logos.firmenprofile, "finden", lambda name: None)


def test_domain_und_portale():
    assert logos.domain("https://careers.flugpost.com/open-roles/1") == "flugpost.com"
    assert logos.domain("shop.example.co.uk") == "example.co.uk"
    assert logos.domain("http://127.0.0.1:8765/x") == "" and logos.domain("localhost") == ""
    assert logos._ist_portal("boards.greenhouse.io") and logos._ist_portal("linkedin.com")
    assert not logos._ist_portal("flugpost.com")


def test_domain_aus_anzeige_sonst_kontakte(tmp_path, monkeypatch):
    _bewerbung(tmp_path, monkeypatch, {"firma": "Flugpost", "quelle": "https://www.flugpost.com/open-roles/7"})
    assert logos.domain_fuer("b1") == "flugpost.com"
    (tmp_path / "bewerbungen" / "b1" / "meta.json").write_text(
        json.dumps({"firma": "Einkaufio", "quelle": "https://www.linkedin.com/jobs/view/1"}), encoding="utf-8")
    monkeypatch.setattr(kontakte, "laden", lambda: {suchprofil._slug("Einkaufio"): {"domain": "einkaufio.ai"}})
    assert logos.domain_fuer("b1") == "einkaufio.ai"
    monkeypatch.setattr(kontakte, "laden", lambda: {})
    monkeypatch.setattr(treffer, "laden", lambda: {"treffer": {"x": {"bewerbung": "b1", "url": "https://jobs.lever.co/t",
                                                                      "website": "https://einkaufio.ai"}}})
    assert logos.domain_fuer("b1") == "einkaufio.ai"
    monkeypatch.setattr(treffer, "laden", lambda: {"treffer": {}})
    assert logos.domain_fuer("b1") == ""


def test_icon_links_bestes_zuerst_ohne_svg():
    html = """<link rel="icon" href="/fav.ico"><link rel="icon" type="image/svg+xml" href="/l.svg">
    <link rel="apple-touch-icon" href="/apple.png"><link rel="icon" sizes="192x192" href="https://cdn.x.com/192.png">"""
    assert logos.icon_links(html, "https://x.com/") == ["https://cdn.x.com/192.png", "https://x.com/apple.png",
                                                        "https://x.com/fav.ico"]


def test_als_png_nimmt_groesstes_ico_und_lehnt_winzige_ab():
    png = logos.als_png(_ico(64))
    assert png and Image.open(io.BytesIO(png)).size == (128, 128)  # klein wird sauber hochgerechnet
    assert logos.als_png(_png(16)) is None
    assert Image.open(io.BytesIO(logos.als_png(_png(600)))).size == (256, 256)
    assert logos.als_png(b"kein bild") is None
    assert logos.als_png(_png(64, grund=(255, 255, 255, 255), farbe=(255, 255, 255, 255))) is None  # leer


def test_kachel_schneidet_zu_und_waehlt_hintergrund():
    # transparenter, breiter Schriftzug: weiße Kachel, Logo füllt die Breite bis auf den Rand
    k = Image.open(io.BytesIO(logos.als_png(_png(400, breit=True))))
    assert k.getpixel((2, 2)) == (255, 255, 255)
    zeile = [k.getpixel((x, k.height // 2)) for x in range(k.width)]
    gruen = [x for x, p in enumerate(zeile) if p[1] > 100 and p[0] < 50]
    assert abs(gruen[0] - k.width * logos.RAND) < 4 and abs(k.width - 1 - gruen[-1] - k.width * logos.RAND) < 4
    # helles Logo auf Transparenz: dunkle Kachel, sonst unsichtbar
    k = Image.open(io.BytesIO(logos.als_png(_png(200, farbe=(250, 250, 250, 255)))))
    assert k.getpixel((1, 1)) == (34, 34, 34)
    # deckende farbige App-Kachel behält ihre Farbe
    k = Image.open(io.BytesIO(logos.als_png(_png(200, grund=(20, 40, 200, 255), farbe=(255, 255, 255, 255)))))
    assert k.getpixel((1, 1)) == (20, 40, 200)


def test_holen_von_der_startseite_und_fallback():
    def antwort(req: httpx.Request) -> httpx.Response:
        if req.url.path == "/" and req.url.host == "firma.de":
            return httpx.Response(200, html='<link rel="icon" href="/klein.png"><link rel="icon" href="/fav.ico">')
        if req.url.path == "/klein.png":
            return httpx.Response(200, content=_png(48, farbe=(200, 0, 0, 255)))
        if req.url.path == "/apple-touch-icon.png":
            return httpx.Response(200, content=_png(180))
        return httpx.Response(404)
    with httpx.Client(transport=httpx.MockTransport(antwort)) as c:
        k = Image.open(io.BytesIO(logos.holen("firma.de", c)))  # das größere grüne gewinnt gegen das erste rote
        assert k.getpixel((k.width // 2, k.height // 2))[:3] == (0, 120, 0)

    def nur_google(req: httpx.Request) -> httpx.Response:
        if req.url.host == "www.google.com":
            return httpx.Response(200, content=_png(128))
        return httpx.Response(404)
    with httpx.Client(transport=httpx.MockTransport(nur_google)) as c:
        assert logos.holen("leer.de", c)

    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(404))) as c:
        assert logos.holen("nichts.de", c) is None


def test_weiterleitung_ins_lokale_netz_wird_ignoriert():
    def antwort(req: httpx.Request) -> httpx.Response:
        if req.url.host == "boese.de":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/geheim.png"})
        return httpx.Response(200, content=_png(128))
    with httpx.Client(transport=httpx.MockTransport(antwort), follow_redirects=True) as c:
        assert logos._laden(c, "https://boese.de/x.png") is None
    assert not logos._erlaubt("file:///etc/passwd") and not logos._erlaubt("http://10.0.0.1/")


def test_endpunkt_cacht_und_merkt_fehlende(tmp_path, monkeypatch):
    _bewerbung(tmp_path, monkeypatch, {"firma": "Flugpost", "quelle": "https://flugpost.com/jobs/1"})
    monkeypatch.setattr(suchprofil, "SUCHE", tmp_path / "suche")
    aufrufe = []
    monkeypatch.setattr(logos, "holen", lambda d: aufrufe.append(d) or _png(64))
    c = TestClient(server.app)
    r = c.get("/api/bewerbungen/b1/logo")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert c.get("/api/bewerbungen/b1/logo").status_code == 200 and aufrufe == ["flugpost.com"]  # zweites Mal aus dem Cache
    assert (logos._ordner() / "flugpost.com.png").is_file()

    (tmp_path / "bewerbungen" / "b1" / "meta.json").write_text(json.dumps({"firma": "X", "quelle": "https://nix.de"}))
    monkeypatch.setattr(logos, "holen", lambda d: aufrufe.append(d) and None)
    assert c.get("/api/bewerbungen/b1/logo").status_code == 404
    assert c.get("/api/bewerbungen/b1/logo").status_code == 404 and aufrufe.count("nix.de") == 1  # .none merkt es sich
    assert c.get("/api/bewerbungen/fehlt/logo").status_code == 404
