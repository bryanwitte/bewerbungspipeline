"""Einmaliges Werkzeug: erzeugt vorlage/anschreiben.docx aus der Lebenslauf-Vorlage (gleicher Kopf, gleiche Schriften).

Musterabsätze (in Word frei gestaltbar, Platzhalter nicht löschen):
  {{EMPFAENGER_1}}  erste Empfängerzeile (großer Abstand unter dem Kopfbild)
  {{EMPFAENGER}}    weitere Empfängerzeilen
  {{ORTDATUM}}      Ort, Datum (rechtsbündig)
  {{BETREFF}}       Betreffzeile
  {{ANREDE}}        Anrede
  {{ABSATZ}}        Fließtext-Absatz
  {{GRUSS}}         Grußformel
  {{NAME}}          Name unter dem Gruß
  {{ANLAGEN}}       Anlagenvermerk
"""
import copy
import sys
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

HIER = Path(__file__).resolve().parent


def main(src: str, dst: str) -> None:
    doc = Document(src)
    body = doc.element.body
    muster = {}
    for p in list(doc.paragraphs):
        for key in ("SECTION_1", "SECTION", "TITLE", "SUBTITLE", "BULLET", "LABEL"):
            if "{{" + key + "}}" in p.text and key not in muster:
                muster[key] = p
                break
    for p in muster.values():
        body.remove(p._p)
    sectPr = body.sectPr

    def neu(basis: str, text: str) -> Paragraph:
        el = copy.deepcopy(muster[basis]._p)
        sectPr.addprevious(el)
        par = Paragraph(el, doc._body)
        for r in par.runs[1:]:
            r._r.getparent().remove(r._r)
        par.runs[0].text = text
        # Tabs/keepNext/Nummerierung der Lebenslauf-Muster entfernen
        pPr = el.pPr
        for tag in ("w:tabs", "w:keepNext", "w:numPr", "w:pStyle", "w:ind"):
            for x in pPr.findall(qn(tag)):
                pPr.remove(x)
        return par

    def abstand(par: Paragraph, vor: float, nach: float, zeile: float = None) -> None:
        pf = par.paragraph_format
        pf.space_before, pf.space_after = Pt(vor), Pt(nach)
        if zeile:
            pf.line_spacing = zeile

    def farbe(par: Paragraph, rgb: str) -> None:
        from docx.shared import RGBColor
        for r in par.runs:
            r.font.color.rgb = RGBColor.from_string(rgb)

    p = neu("BULLET", "{{EMPFAENGER_1}}"); abstand(p, 49, 0); farbe(p, "1A1A1A")
    p = neu("BULLET", "{{EMPFAENGER}}"); abstand(p, 0, 0); farbe(p, "1A1A1A")
    p = neu("SUBTITLE", "{{ORTDATUM}}"); abstand(p, 18, 0); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p = neu("TITLE", "{{BETREFF}}"); abstand(p, 22, 14)
    p = neu("BULLET", "{{ANREDE}}"); abstand(p, 0, 8, 1.2); farbe(p, "1A1A1A")
    p = neu("BULLET", "{{ABSATZ}}"); abstand(p, 0, 8, 1.2); farbe(p, "1A1A1A"); p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p = neu("BULLET", "{{GRUSS}}"); abstand(p, 6, 28, 1.2); farbe(p, "1A1A1A")
    p = neu("TITLE", "{{NAME}}"); abstand(p, 0, 0)
    p = neu("SUBTITLE", "{{ANLAGEN}}"); abstand(p, 20, 0)

    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    doc.save(dst)
    print("Vorlage gespeichert:", dst)


if __name__ == "__main__":
    src = sys.argv[1] if len(sys.argv) > 1 else str(HIER.parent / "vorlage" / "vorlage.docx")
    dst = sys.argv[2] if len(sys.argv) > 2 else str(HIER.parent / "vorlage" / "anschreiben.docx")
    main(src, dst)
