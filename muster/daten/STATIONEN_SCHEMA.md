# Aufbau einer Station (eine YAML-Datei pro Station)

```yaml
id: kurz-und-eindeutig          # = Dateiname ohne .yaml
aktiv: true                     # false = wird von der Pipeline ignoriert (z. B. Daten unvollständig)
kategorie: arbeit               # arbeit | ausbildung | projekt | engagement | auszeichnung
titel:      {de: ..., en: ...}  # erscheint fett im Lebenslauf
untertitel: {de: ..., en: ...}  # Zeile darunter (Organisation, Ort, Note) – optional
organisation: ...               # genauer Name; ohne untertitel steht er im Lebenslauf
ort: ...
note: 1,7                       # nur Ausbildung, optional
start: 2026-04                  # JJJJ-MM, zur Not nur JJJJ
ende: 2026-09                   # JJJJ-MM | heute | weglassen = einzelnes Datum (nur start)
abgeschlossen: true             # optional: Ausbildung fertig (sonst: Ende vor dem laufenden Monat)
rahmen: ...                     # Vertragsart, Umfang, Team, Betreuer ...
beschreibung: |                 # ausführlicher Freitext, darf lang sein
  ...
fakten:                         # einzelne, belegbare Bausteine – daraus entstehen die Stichpunkte
  - id: kurzname                # eindeutig innerhalb der Station
    text: Was genau, wie, wofür, mit welchem Ergebnis
    werkzeuge: [Python, Excel]
    kompetenzen: [Datenanalyse]
    ergebnis: messbares Ergebnis, Zahl, Wirkung (optional)
    hinweis: z. B. „vertraulich – nur generisch formulieren“ (optional, wird beachtet)
cv_beispiele:                   # bewährte Formulierungen als Stil-Referenz (optional)
  en: [...]
  de: [...]
```

Fakten-Referenz in generierten Lebensläufen: `station-id.fakt-id` (oder `station-id.beschreibung`).
Neue Stationen am einfachsten über die Web-Oberfläche → „Daten“ → „Per Freitext ergänzen“.
