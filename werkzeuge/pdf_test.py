"""Diagnose: Kann Microsoft Word auf diesem Mac eine .docx in PDF umwandeln?

Aufruf (im Projektordner):  .venv/bin/python werkzeuge/pdf_test.py
Probiert alle Varianten der Word-Steuerung im Arbeitsordner bewerbungen/_word und zeigt Fehlermeldungen im Klartext.
"""
import shutil
import subprocess
import sys
import time
from pathlib import Path

HIER = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HIER))

from cvpipe import pdf  # noqa: E402

quelle = HIER / "vorlage" / "vorlage.docx"
print("Word vorhanden:", pdf.WORD_APP.exists(), "| Motor:", pdf.motor())
for ort_name, ort in [("arbeitsordner", pdf._arbeitsordner())]:
    try:
        ort.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"[{ort_name}] kein Zugriff auf {ort}: {e}")
        continue
    for name, fn in pdf.WORD_VARIANTEN:
        docx = ort / f"pdftest_{name}.docx"
        out = docx.with_suffix(".pdf")
        try:
            shutil.copy(quelle, docx)
        except OSError as e:
            print(f"[{ort_name}/{name}] Kopieren fehlgeschlagen: {e}")
            break
        out.unlink(missing_ok=True)
        t = time.time()
        try:
            r = fn(docx, out, 90)
            print(f"[{ort_name}/{name}] rc={r.returncode} {time.time() - t:.1f}s PDF={'JA' if out.exists() else 'nein'}")
            if r.stderr.strip():
                print("   stderr:", r.stderr.strip()[:500])
        except subprocess.TimeoutExpired:
            print(f"[{ort_name}/{name}] Zeitüberschreitung (wartet Word/macOS auf eine Bestätigung?)")
        finally:
            docx.unlink(missing_ok=True)
            out.unlink(missing_ok=True)
print("\nGesamttest über die Pipeline:")
try:
    ziel = HIER / "bewerbungen" / "_pdftest.pdf"
    ok = pdf.erzeugen(quelle, ziel)
    print("Ergebnis:", ok, "PDF erzeugt" if ziel.exists() else "(keine Datei)", pdf.letzter_fehler())
    ziel.unlink(missing_ok=True)
except Exception as e:  # noqa: BLE001
    print("FEHLER:", e)
