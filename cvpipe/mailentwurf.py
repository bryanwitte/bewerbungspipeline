"""Mail-Entwurf für eine Bewerbung: .eml mit Empfänger, Betreff und Text aus dem Anschreiben-Schritt und der
Bewerbungsmappe als PDF im Anhang. Auf dem Mac öffnet datei_oeffnen daraus eine neue Nachricht in Apple Mail mit
deinem Standardkonto als Absender. Abgeschickt wird hier nichts, ein Postfachzugriff gibt es nicht."""
from __future__ import annotations

import json
import platform
import subprocess
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import anschreiben, pipeline

Fortschritt = Callable[[str], None]


def eml_bauen(an: Dict[str, Any], betreff: str, text: str, anhang: Optional[Path]) -> bytes:
    msg = EmailMessage()
    if (an or {}).get("email"):
        msg["To"] = formataddr((an.get("name") or "", an["email"]))
    msg["Subject"] = betreff or ""
    msg["X-Unsent"] = "1"
    msg.set_content(text or "")
    if anhang:
        msg.add_attachment(anhang.read_bytes(), maintype="application", subtype="pdf", filename=anhang.name)
    return msg.as_bytes()


def _dateiname(m: Dict[str, Any]) -> str:
    return f"Mail_{pipeline.firma_kurz(m.get('firma', ''))}.eml"


def erstellen(bid: str, fp: Fortschritt = lambda _: None, an: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Baut Mappe und Entwurf (neu) aus der aktuellen Anschreiben-Version. an=None behält den bisherigen Empfänger."""
    o = pipeline.ordner(bid)
    m = pipeline.meta(bid)
    version = m.get("anschreiben_version")
    pfad = o / f"anschreiben_v{version}.json"
    if not version or not pfad.exists():
        raise ValueError("Für den Mail-Entwurf fehlt das Anschreiben. Bitte zuerst eins erstellen.")
    mail = json.loads(pfad.read_text(encoding="utf-8")).get("email") or {}
    if not str(mail.get("text") or "").strip():
        raise ValueError("Das Anschreiben hat keinen E-Mail-Text. Bitte das Anschreiben neu erstellen.")
    empfaenger = an if an is not None else (m.get("mail") or {}).get("an") or {}
    manuell = m.get("anlagen_auswahl_manuell", False)
    mappe = anschreiben.mappe_erstellen(bid, list(m.get("anlagen") or []), fp=fp)
    fp("Mail-Entwurf wird gespeichert …")
    datei = _dateiname(m)
    (o / datei).write_bytes(eml_bauen(empfaenger, mail.get("betreff", ""), mail["text"], o / mappe["datei"]))
    m = pipeline.meta(bid)  # die Mappe hat meta geändert
    pipeline._meta_speichern(o, {**m, "anlagen_auswahl_manuell": manuell,  # Mappe aus dem Vorschlag, keine eigene Auswahl
                                 "mail": {"datei": datei, "an": empfaenger, "mappe": mappe["datei"],
                                          "fehlend": mappe.get("fehlend", []),
                                          "erstellt": datetime.now().isoformat(timespec="seconds")}})
    return {"datei": datei, "an": empfaenger, "fehlend": mappe.get("fehlend", [])}


# Apple Mail öffnet eine .eml nur als gelesene Nachricht („kein Absender“), nicht als Entwurf. Auf dem Mac legt
# deshalb AppleScript eine neue ausgehende Nachricht an: Absender ist das Standardkonto, abgeschickt wird nichts.
# Die Werte kommen als Argumente (argv), nie in den Skripttext, damit nichts aus Betreff oder Text ausgeführt wird.
ENTWURF_SKRIPT = """on run argv
  set {adresse, empfaenger, betreff, inhalt, anhang} to argv
  tell application "Mail"
    set m to make new outgoing message with properties {subject:betreff, content:inhalt, visible:true}
    tell m
      if adresse is not "" then make new to recipient at end of to recipients with properties {address:adresse, name:empfaenger}
    end tell
    if anhang is not "" then
      tell content of m to make new attachment with properties {file name:(POSIX file anhang)} at after last paragraph
    end if
    activate
  end tell
end run"""


def _eml_lesen(p: Path) -> Dict[str, Any]:
    """Empfänger, Betreff, Text und Anhang aus der .eml; der Anhang landet daneben in _anhaenge/ als Datei."""
    from email import message_from_bytes, policy
    from email.utils import parseaddr
    msg = message_from_bytes(p.read_bytes(), policy=policy.default)
    name, adresse = parseaddr(str(msg.get("To") or ""))
    koerper = msg.get_body(preferencelist=("plain",))
    anhang = ""
    for a in msg.iter_attachments():
        ordner = p.parent / "_anhaenge"
        ordner.mkdir(parents=True, exist_ok=True)
        ziel = ordner / Path(a.get_filename() or "Anhang.pdf").name
        ziel.write_bytes(a.get_payload(decode=True) or b"")
        anhang = str(ziel)
        break
    return {"adresse": adresse, "name": name, "betreff": str(msg.get("Subject") or ""),
            "text": koerper.get_content() if koerper else "", "anhang": anhang}


def datei_oeffnen(p: Path) -> None:
    """Öffnet den Entwurf im Mailprogramm. Mac: als neue, bearbeitbare Nachricht in Apple Mail (Absender ist dein
    Standardkonto). Sonst oder wenn das scheitert: die .eml im Standardprogramm."""
    if platform.system() == "Darwin":
        try:
            e = _eml_lesen(p)
            subprocess.run(["osascript", "-e", ENTWURF_SKRIPT, e["adresse"], e["name"], e["betreff"], e["text"], e["anhang"]],
                           check=True, capture_output=True, timeout=60)
            return
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    cmd = {"Darwin": ["open"], "Windows": ["cmd", "/c", "start", ""]}.get(platform.system(), ["xdg-open"])
    subprocess.Popen(cmd + [str(p)])


def oeffnen(bid: str) -> None:
    m = pipeline.meta(bid)
    datei = (m.get("mail") or {}).get("datei")
    p = pipeline.ordner(bid) / datei if datei else None
    if not p or not p.exists():
        raise ValueError("Es gibt noch keinen Mail-Entwurf. Bitte zuerst „Mail-Entwurf erstellen“.")
    datei_oeffnen(p)
