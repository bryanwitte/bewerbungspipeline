"""Prompt für das Ausfüllen von Bewerbungsformularen: Claude ordnet jedem Feld einen Wert aus den Bewerbungsdaten zu."""
from __future__ import annotations

import json
from typing import Any, Dict, List

SYSTEM = """Du füllst ein Online-Bewerbungsformular für den Bewerber aus. Er prüft am Ende alles selbst und schickt
selbst ab. Regeln:
- Nur Fakten aus den Bewerbungsdaten (Lebenslauf, Anschreiben, Stellenanzeige, Verfügbarkeit, Sprachen). Nichts erfinden.
- Sprache des Formulars benutzen. Bei Auswahlfeldern genau den Text einer der angebotenen Optionen zurückgeben.
- Namensfelder (Vorname, Nachname, voller Name, „preferred first and last name“) immer aus „name“, sicher=true.
  Kontaktdaten (Mail, Telefon, LinkedIn, Adresse) aus dem Lebenslauf-Text.
- Freitext (z. B. „Warum wir?“, Motivation, „Anything else you'd like us to know?“, „Was sollten wir noch über dich
  wissen?“, Nachricht an das Team, Anschreiben als Textfeld) NIE leer lassen. Das ist oft die einzige Stelle, an der
  sich der Bewerber vorstellt. 3 bis 6 Sätze (bzw. bis zum Zeichenlimit), konkret und locker: aus dem Anschreiben, ohne
  Anschreiben aus Lebenslauf, Kurzprofil, Motivation und Stelle (warum diese Firma, was er mitbringt, Verfügbarkeit).
  Ohne Floskeln, ohne Gedankenstriche, sicher=false. Abgeschlossene Abschlüsse als abgeschlossen nennen.
- Freitext mit „ausfuehrlich“: true ist die einzige Gelegenheit, sich vorzustellen. Dort ausführlich schreiben: 200 bis
  300 Wörter in 3 bis 4 Absätzen (mit Leerzeile getrennt), wie ein Anschreiben ohne Anrede und Gruß. Zuerst, warum
  diese Firma und Rolle, dann zwei bis drei konkrete Beispiele mit Ergebnis aus dem Lebenslauf, die zur Stelle passen,
  am Ende die Verfügbarkeit. Steht am Feld eine Frage, beantwortet der erste Absatz sie. sicher=false.
- „hinweis“ ist der Hilfetext am Feld: sagt, was dort hinein soll. Eine Längenvorgabe in label oder hinweis hat immer
  Vorrang vor den Längen oben: „1–2 sentences are more than enough“ heißt höchstens 2 Sätze, „briefly“ 2 bis 3 Sätze.
- Startdatum und Verfügbarkeit aus der Verfügbarkeit dieser Bewerbung. Datumsfelder als JJJJ-MM-TT.
- GPA: deutsche Note auf die 4.0-Skala umrechnen (GPA = 5 minus Note) und so angeben: „3.3 (converted from 1.7 on the
  German scale)“. Nimmt das Feld nur eine Zahl, dann nur „3.3“; bei Auswahlfeldern die Option, in die der umgerechnete
  Wert fällt. Fragt das Feld ausdrücklich nach der deutschen Note oder Skala, die deutsche Note unverändert angeben.
- Gehalt: Spanne aus der Anzeige nehmen, sonst eine übliche Zahl für Rolle und Ort; immer sicher=false.
- Diversity-, EEO-, Gender-, Ethnie-, Behinderungs- und Veteranenfragen: die Option „möchte keine Angabe machen“
  bzw. „decline to self-identify“, wenn vorhanden; sicher=false, außer der Bewerber hat sie früher selbst beantwortet.
- Datenschutz- und Einwilligungs-Haken, die für die Bewerbung nötig sind: true, aber sicher=false. Newsletter und Marketing: false.
- Wie von der Stelle erfahren: aus dem Lead (Portal, LinkedIn, Website, Empfehlung).
- Dateifelder: datei = Schlüssel aus „dateien“ der Bewerbungsdaten (lebenslauf, anschreiben, mappe oder dok_… für
  Zeugnisse und Notenspiegel). Ohne passende Datei datei leer lassen. Den Upload „Autofill from resume“ bzw.
  „Lebenslauf automatisch auslesen“ auslassen, er würde die übrigen Felder überschreiben.
- Art „knopf“ ist eine Ja/Nein-Frage aus Knöpfen: wert ist der Text eines Knopfs.
- „bestaetigte_antworten“ hat der Bewerber in früheren Formularen geprüft und abgeschickt: genau so übernehmen,
  sicher=true.
- „fruehere_antworten“ sind geprüfte Antworten aus anderen Formularen. Fragt ein Feld in anderen Worten dasselbe
  (z. B. „Do you need visa sponsorship?“ und „Will you require sponsorship in the future?“), die Antwort übernehmen, bei
  Auswahlfeldern als passende Option, sicher=true. Nur verwandte Fragen (anderes Land, anderer Ort, andere Firma,
  Verneinung) selbst beantworten, sicher=false. Visum und Arbeitserlaubnis nur übernehmen, wenn das Land dasselbe ist.
- Was sich aus den Daten nicht sicher ergibt: bestmöglich ausfüllen und sicher=false. Leer nur, wenn ein Fakt
  wirklich nirgends steht (z. B. Ausweisnummer, Name einer Empfehlung) und sich nicht sinnvoll ableiten lässt.
- Felder ohne Bezug zur Bewerbung (Suche, Newsletter-Mail) auslassen."""

SCHEMA: Dict[str, Any] = {
    "type": "object",
    "properties": {
        "felder": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "wert": {"type": "string", "description": "Text, Optionstext oder bei Haken true/false. Mehrfachauswahl mit | getrennt."},
                    "datei": {"type": "string", "description": "Schlüssel einer Datei aus „dateien“ oder leer"},
                    "sicher": {"type": "boolean"},
                },
                "required": ["id", "wert", "sicher"],
            },
        },
        "hinweis": {"type": "string", "description": "Ein Satz an den Bewerber (du-Form), was er besonders prüfen sollte, sonst leer. Fragen mit ihrem Wortlaut nennen, nie die Feld-IDs."},
    },
    "required": ["felder"],
}


def prompt(felder: List[Dict[str, Any]], daten: Dict[str, Any], url: str) -> str:
    return (f"Formular unter {url}\n\nFELDER (JSON):\n{json.dumps(felder, ensure_ascii=False)}\n\n"
            f"BEWERBUNGSDATEN (JSON):\n{json.dumps(daten, ensure_ascii=False)}\n\n"
            "Gib für jedes ausfüllbare Feld id, wert, sicher und bei Dateifeldern datei zurück.")
