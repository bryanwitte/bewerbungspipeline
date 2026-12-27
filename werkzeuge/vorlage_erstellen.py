"""Einmaliges Werkzeug: erzeugt eine Vorlage aus einem vorhandenen Lebenslauf.

Aufruf: vorlage_erstellen.py lebenslauf.docx ziel.docx "BERUFSBEZEICHNUNG IM KOPF" "Ort im Kopf"

Der Kopfbereich (Bild, Foto, Name, Kontakt) bleibt unverändert. Der Hauptteil wird durch
genau einen Musterabsatz pro Absatztyp ersetzt. Diese Muster kannst du später direkt in
Word umgestalten (Schrift, Farbe, Abstände) – der Renderer klont sie nur.

Platzhalter:
  {{HEADLINE}}   Berufsbezeichnung im Kopf (wird in GROSSBUCHSTABEN gesetzt)
  {{LOCATION}}   Ort im Kontaktblock
  {{SECTION_1}}  erste Abschnittsüberschrift (mit großem Abstand unter dem Kopfbild)
  {{SECTION}}    weitere Abschnittsüberschriften
  {{TITLE}} + Tab + {{DATES}}   Eintragstitel mit rechtsbündigem Datum
  {{SUBTITLE}}   Zeile unter dem Titel (Organisation, Ort, Note)
  {{BULLET}}     Stichpunkt
  {{LABEL}} + Tab + {{VALUE}}   Kenntnis-Zeile
"""
import copy
import sys
from pathlib import Path

from docx import Document


def main(src: str, dst: str, headline: str, ort: str) -> None:
    doc = Document(src)
    paras = doc.paragraphs
    body = doc.element.body

    # Kopf: Headline + Ort
    for p in paras:
        for r in p.runs:
            if r.text.strip() == headline:
                r.text = "{{HEADLINE}}"
            if r.text.startswith(ort):
                r.text = "{{LOCATION}}  |  "

    def is_heading(p):
        return p.style is not None and p.style.name.lower().startswith("heading") or (
            p._p.pPr is not None and p._p.pPr.pStyle is not None and p._p.pPr.pStyle.val == "Heading1")

    def has_tab(p, kind):
        pPr = p._p.pPr
        if pPr is None or pPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tabs") is None:
            return False
        tabs = pPr.find("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}tabs")
        return any(t.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}val") == kind for t in tabs)

    def is_bullet(p):
        return p._p.pPr is not None and p._p.pPr.numPr is not None

    headings = [p for p in paras if is_heading(p)]
    first_idx = paras.index(headings[0])
    protos = {}
    protos["SECTION_1"] = headings[0]
    protos["SECTION"] = headings[1]
    for i, p in enumerate(paras[first_idx:], start=first_idx):
        if "TITLE" not in protos and has_tab(p, "right") and len(p.runs) >= 2:
            protos["TITLE"] = p
            nxt = paras[i + 1]
            if not has_tab(nxt, "right") and not is_bullet(nxt) and not is_heading(nxt):
                protos["SUBTITLE"] = nxt
        if "BULLET" not in protos and is_bullet(p):
            protos["BULLET"] = p
        if "LABEL" not in protos and has_tab(p, "left") and len(p.runs) >= 2:
            protos["LABEL"] = p

    missing = {"SECTION_1", "SECTION", "TITLE", "SUBTITLE", "BULLET", "LABEL"} - set(protos)
    if missing:
        sys.exit(f"Musterabsätze nicht gefunden: {missing}")

    clones = {k: copy.deepcopy(v._p) for k, v in protos.items()}
    # alle Absätze ab der ersten Überschrift entfernen
    for p in paras[first_idx:]:
        body.remove(p._p)

    from docx.text.paragraph import Paragraph
    sectPr = body.sectPr
    order = ["SECTION_1", "TITLE", "SUBTITLE", "BULLET", "LABEL", "SECTION"]
    for k in order:
        el = clones[k]
        sectPr.addprevious(el)
        para = Paragraph(el, doc._body)
        runs = para.runs
        if k in ("SECTION_1", "SECTION"):
            runs[0].text = "{{" + k + "}}"
        elif k == "TITLE":
            runs[0].text = "{{TITLE}}"
            runs[1].text = "\t{{DATES}}"
        elif k == "LABEL":
            runs[0].text = "{{LABEL}}"
            runs[1].text = "\t{{VALUE}}"
        else:
            runs[0].text = "{{" + k + "}}"
        for r in runs[2:] if k in ("TITLE", "LABEL") else runs[1:]:
            r._r.getparent().remove(r._r)

    Path(dst).parent.mkdir(parents=True, exist_ok=True)
    doc.save(dst)
    print("Vorlage gespeichert:", dst)


if __name__ == "__main__":
    if len(sys.argv) != 5:
        sys.exit(__doc__)
    main(*sys.argv[1:])
