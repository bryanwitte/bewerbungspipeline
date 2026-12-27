"""Word → PDF (für Vorschau und Seitenprüfung).

macOS + Microsoft Word: Konvertierung über Word selbst (exakt gleiches Layout wie die .docx).
Word merkt sich Freigaben je Ordner. Damit es nicht für jede neue Bewerbung fragt, wird immer im selben
Ordner (bewerbungen/_word) konvertiert und das Ergebnis zurückkopiert: eine einzige Freigabe reicht.
Sonst: LibreOffice, falls installiert.
"""
from __future__ import annotations

import platform
import shutil
import subprocess
import threading
import uuid
from pathlib import Path
from typing import List, Optional

from . import db

WORD_APP = Path("/Applications/Microsoft Word.app")
WORD_ORDNER_NAME = "_word"  # Unterstrich: gilt nicht als Bewerbung (pipeline.liste)
SOFFICE_MAC = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")


def motor() -> Optional[str]:
    wahl = str(db.config().get("pdf", "auto")).lower()
    if wahl == "aus":
        return None
    word_ok = platform.system() == "Darwin" and WORD_APP.exists()
    lo = shutil.which("soffice") or shutil.which("libreoffice") or (str(SOFFICE_MAC) if SOFFICE_MAC.exists() else None)
    if wahl == "word":
        return "word" if word_ok else None
    if wahl == "libreoffice":
        return "libreoffice" if lo else None
    return "word" if word_ok else ("libreoffice" if lo else None)


_JXA_A = r'''
function run(argv) {
  var word = Application("Microsoft Word");
  word.open(Path(argv[0]));
  delay(1);
  var doc = word.activeDocument;
  doc.saveAs({fileName: argv[1], fileFormat: "format PDF"});
  doc.close({saving: "no"});
  return "ok";
}
'''

_JXA_B = r'''
function run(argv) {
  var word = Application("Microsoft Word");
  word.open(Path(argv[0]));
  delay(1);
  var doc = word.activeDocument;
  word.saveAs(doc, {fileName: argv[1], fileFormat: "format PDF"});
  word.close(doc, {saving: "no"});
  return "ok";
}
'''

_APPLESCRIPT = r'''
on run argv
  set inFile to POSIX file (item 1 of argv)
  set outPath to (POSIX file (item 2 of argv)) as text
  tell application "Microsoft Word"
    with timeout of 120 seconds
      open inFile
      delay 1
      set theDoc to active document
      save as theDoc file name outPath file format format PDF
      close theDoc saving no
    end timeout
  end tell
end run
'''


def _osa(sprache: List[str], skript: str):
    def lauf(docx: Path, pdf_ziel: Path, timeout: int = 180):
        return subprocess.run(["osascript", *sprache, "-e", skript, str(docx), str(pdf_ziel)],
                              capture_output=True, text=True, timeout=timeout)
    return lauf


WORD_VARIANTEN = [
    ("applescript", _osa([], _APPLESCRIPT)),
    ("jxa_a", _osa(["-l", "JavaScript"], _JXA_A)),
    ("jxa_b", _osa(["-l", "JavaScript"], _JXA_B)),
]
_VARIANTE_DATEI = db.DATEN / ".pdf_variante"
_KONVERTIERUNG = threading.Lock()
_FEHLER = threading.local()


def letzter_fehler() -> str:
    return getattr(_FEHLER, "text", "")


def _erklaeren(stderr: str) -> str:
    s = stderr or ""
    if "-1743" in s or "not allowed" in s.lower() or "nicht erlaubt" in s.lower():
        return ("macOS erlaubt dem Terminal nicht, Word zu steuern. Systemeinstellungen → Datenschutz & Sicherheit → "
                "Automation → beim Terminal „Microsoft Word“ aktivieren, dann erneut versuchen.")
    if "-600" in s or "isn’t running" in s or "nicht aktiv" in s:
        return "Word ließ sich nicht starten. Word einmal von Hand öffnen und erneut versuchen."
    return s.strip()[:300] or "unbekannter Fehler"


def _arbeitsordner() -> Path:
    return db.BEWERBUNGEN / WORD_ORDNER_NAME


def _word(docx: Path, pdf: Path) -> None:
    bekannt = _VARIANTE_DATEI.read_text().strip() if _VARIANTE_DATEI.exists() else ""
    versuche = sorted(WORD_VARIANTEN, key=lambda v: v[0] != bekannt)  # bewährte Variante zuerst
    fehler: List[str] = []
    ort = _arbeitsordner()
    tag = uuid.uuid4().hex[:8]
    for name, lauf in versuche:
        tmp_docx, tmp_pdf = ort / f"cv_{tag}.docx", ort / f"cv_{tag}.pdf"
        try:
            ort.mkdir(parents=True, exist_ok=True)
            shutil.copy(docx, tmp_docx)
        except OSError as e:
            fehler.append(f"{ort}: kein Zugriff ({e.strerror or e}).")
            break
        try:
            r = lauf(tmp_docx, tmp_pdf, 90)
            if tmp_pdf.exists() and tmp_pdf.stat().st_size > 0:
                shutil.move(str(tmp_pdf), str(pdf))
                if name != bekannt:
                    _VARIANTE_DATEI.write_text(name)
                _FEHLER.text = ""
                return
            fehler.append(f"{name}: {_erklaeren(r.stderr)}")
            if "-1743" in (r.stderr or ""):
                break  # Berechtigung fehlt – alle anderen Versuche scheitern genauso
        except subprocess.TimeoutExpired:
            fehler.append(f"{name}: Zeitüberschreitung. Word zeigt vermutlich den Dialog „Zugriff gewähren“: dort einmal den "
                          f"Ordner bewerbungen/{WORD_ORDNER_NAME} freigeben, danach fragt Word nicht mehr.")
            break  # weitere Versuche würden nur genauso lange warten
        finally:
            for f in (tmp_docx, tmp_pdf):
                try:
                    f.unlink(missing_ok=True)
                except OSError:
                    pass
    _FEHLER.text = " | ".join(fehler) or "Word hat keine PDF erzeugt."
    raise RuntimeError("Word-PDF-Export fehlgeschlagen: " + _FEHLER.text)


def _libreoffice(docx: Path, pdf: Path) -> None:
    _FEHLER.text = "LibreOffice-PDF-Export fehlgeschlagen."
    exe = shutil.which("soffice") or shutil.which("libreoffice") or str(SOFFICE_MAC)
    subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(pdf.parent), str(docx)],
                   capture_output=True, text=True, timeout=180)
    erzeugt = pdf.parent / (docx.stem + ".pdf")
    if not erzeugt.exists():
        raise RuntimeError("LibreOffice-PDF-Export fehlgeschlagen.")
    if erzeugt != pdf:
        shutil.move(str(erzeugt), str(pdf))
    _FEHLER.text = ""


def erzeugen(docx: Path, pdf: Path) -> bool:
    """Erzeugt ein PDF. Das aufrufende Programm kann den Fehler im selben Thread abrufen."""
    m = motor()
    _FEHLER.text = ""
    try:
        # Word arbeitet mit dem aktiven Dokument. Auch LibreOffice nutzt eine gemeinsame Instanz.
        with _KONVERTIERUNG:
            if m == "word":
                try:
                    _word(docx, pdf)
                except Exception:
                    if not (shutil.which("soffice") or SOFFICE_MAC.exists()):
                        raise
                    word_fehler = letzter_fehler()
                    try:
                        _libreoffice(docx, pdf)
                    except Exception:
                        _FEHLER.text = f"{word_fehler} | Rückfall LibreOffice ebenfalls fehlgeschlagen."
                        raise
            elif m == "libreoffice":
                _libreoffice(docx, pdf)
            else:
                _FEHLER.text = ("Weder Microsoft Word (/Applications/Microsoft Word.app) noch LibreOffice gefunden."
                                if str(db.config().get("pdf", "auto")).lower() != "aus"
                                else "PDF-Erzeugung ist in config.yaml ausgeschaltet.")
                return False
    except Exception as e:  # noqa: BLE001
        if not letzter_fehler():
            _FEHLER.text = str(e)[:500]
        raise
    return True


def seiten(pdf: Path) -> int:
    from pypdf import PdfReader
    return len(PdfReader(str(pdf)).pages)


def ueberhang_zeilen(pdf: Path, max_seiten: int) -> int:
    """Grobe Zahl an Textzeilen, die über die erlaubte Seitenzahl hinausragen."""
    from pypdf import PdfReader
    r = PdfReader(str(pdf))
    n = 0
    for page in r.pages[max_seiten:]:
        n += len([z for z in (page.extract_text() or "").splitlines() if z.strip()])
    return n


def freie_zeilen(pdf: Path, unterer_rand_pt: float = 30.0, zeilenhoehe_pt: float = 13.0) -> float:
    """Wie viele Stichpunkt-Zeilen auf der letzten Seite unten noch frei sind (Schätzung)."""
    from pypdf import PdfReader
    page = PdfReader(str(pdf)).pages[-1]
    ys = []

    def besucher(text, cm, tm, _fd, _fs):
        if text.strip():
            ys.append(tm[5] * cm[3] + cm[5] if cm[3] else tm[5])

    page.extract_text(visitor_text=besucher)
    hoehe = float(page.mediabox.height)
    ys = [y for y in ys if 0 <= y <= hoehe]
    if not ys:
        return 0.0
    return max(0.0, (min(ys) - unterer_rand_pt) / zeilenhoehe_pt)
