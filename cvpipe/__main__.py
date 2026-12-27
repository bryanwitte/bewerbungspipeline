"""Kommandozeile.

  python -m cvpipe                          Web-Oberfläche starten
  python -m cvpipe neu --url LINK           Lebenslauf für eine Stelle erzeugen
  python -m cvpipe neu --datei anzeige.txt  … aus einer Textdatei
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(prog="cvpipe")
    sub = ap.add_subparsers(dest="cmd")
    neu = sub.add_parser("neu", help="Lebenslauf für eine Stelle erzeugen")
    neu.add_argument("--url", default="")
    neu.add_argument("--datei", default="")
    neu.add_argument("--sprache", default="auto", choices=["auto", "de", "en"])
    web = sub.add_parser("web", help="Web-Oberfläche starten")
    web.add_argument("--kein-browser", action="store_true")
    args = ap.parse_args()

    if args.cmd == "neu":
        from . import einrichtung, pipeline
        text = Path(args.datei).read_text(encoding="utf-8") if args.datei else ""
        if not (args.url or text):
            sys.exit("Bitte --url oder --datei angeben.")
        grund = einrichtung.fehlt()
        if grund:
            sys.exit(grund)
        bid = pipeline.neue_bewerbung(args.url, text, args.sprache, fp=lambda s: print("·", s, flush=True))
        print("Ordner:", pipeline.ordner(bid))
    else:
        from .server import starten
        starten(browser=not getattr(args, "kein_browser", False))


if __name__ == "__main__":
    main()
