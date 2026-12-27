"""Schutz des lokalen Servers vor fremden Webseiten.

Der Server lauscht nur auf 127.0.0.1, aber jede Seite im Browser kann Anfragen dorthin schicken. Deshalb:
- Host muss dieser Rechner sein. Sonst könnte eine Seite ihre eigene Adresse auf 127.0.0.1 umbiegen (DNS-Rebinding) und
  alles mitlesen.
- Schickt der Browser eine Herkunft mit (Origin), muss es die eigene Oberfläche sein, samt Port.
- Ohne Origin (Bilder, Frames, Links) entscheidet Sec-Fetch-Site. Nur die Seiten der App selbst darf man von außen verlinken.
Programme ohne Browser (curl, Skripte) schicken beides nicht und dürfen weiter alles.
"""
from __future__ import annotations

from typing import Dict, FrozenSet
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

LOKALE_HOSTS: FrozenSet[str] = frozenset({"127.0.0.1", "localhost", "::1"})
ERLAUBTE_HOSTS: FrozenSet[str] = LOKALE_HOSTS
FREMDE_SEITEN = frozenset({"cross-site", "same-site"})
VERLINKBAR = frozenset({"/", "/app", "/klassisch"})  # dazu alles unter /app/
LESEND = frozenset({"GET", "HEAD"})
KOPFZEILEN: Dict[str, str] = {
    "Content-Security-Policy": "frame-ancestors 'self'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
}


def _host_erlaubt(host: str) -> bool:
    if not host or "@" in host:
        return False
    try:
        return urlsplit(f"//{host}").hostname in ERLAUBTE_HOSTS
    except ValueError:
        return False


def _verlinkbar(pfad: str) -> bool:
    return pfad in VERLINKBAR or pfad.startswith("/app/")


def ablehnungsgrund(methode: str, pfad: str, kopf: Headers) -> str:
    """Leer, wenn die Anfrage in Ordnung ist, sonst der Grund für die Ablehnung."""
    host = kopf.get("host", "")
    if not _host_erlaubt(host):
        return "Der Server ist nur über 127.0.0.1 oder localhost erreichbar."
    origin = kopf.get("origin")
    if origin is not None:
        return "" if origin.lower() == f"http://{host.lower()}" else "Anfragen von anderen Webseiten sind gesperrt."
    if kopf.get("sec-fetch-site") in FREMDE_SEITEN and (methode not in LESEND or not _verlinkbar(pfad)):
        return "Anfragen von anderen Webseiten sind gesperrt."
    return ""


class LokalerSchutz:
    """ASGI-Middleware: prüft jede Anfrage vor den Endpunkten und ergänzt die Kopfzeilen der Antworten."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        grund = ablehnungsgrund(scope["method"], scope["path"], Headers(scope=scope))

        async def senden(nachricht: Message) -> None:
            if nachricht["type"] == "http.response.start":
                MutableHeaders(scope=nachricht).update(KOPFZEILEN)
            await send(nachricht)

        ziel = JSONResponse({"detail": grund}, status_code=403) if grund else self.app
        await ziel(scope, receive, senden)
