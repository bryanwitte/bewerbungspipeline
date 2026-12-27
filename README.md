# Lebenslauf-Pipeline

Du erzählst einmal, was du bisher gemacht hast. Danach reicht ein Link zu einer Stellenanzeige, und du bekommst einen
passenden Lebenslauf mit Anschreiben als Word und PDF. Alles läuft auf deinem eigenen Rechner, die KI über dein Claude-Abo.

![Fertige Bewerbung: links der Lebenslauf, rechts die Änderungswünsche](docs/bilder/bewerbung.png)

## Installation

Du brauchst einen Mac, Microsoft Word und ein Claude-Abo (Pro oder Max). Öffne das Terminal und gib nacheinander ein:

```bash
# 1. Claude Code installieren. „claude“ einmal starten, anmelden, mit /exit beenden
curl -fsSL https://claude.ai/install.sh | bash
claude

# 2. Projekt laden und starten
git clone https://github.com/bryanwitte/bewerbungspipeline.git
cd bewerbungspipeline
./start.command
```

Fragt macOS nach den Entwicklerwerkzeugen, bestätige die Installation und wiederhole Schritt 2. Der erste Start dauert
ein paar Minuten, dann öffnet sich der Browser. Später genügt ein Doppelklick auf `start.command`.

**Word freigeben:** Beim ersten PDF fragt macOS, ob das Terminal Word steuern darf. Erlaube das. Word fragt danach
einmal nach dem Ordner `bewerbungen/_word`, den gibst du auch frei. Wenn kein PDF erscheint: Systemeinstellungen →
Datenschutz & Sicherheit → Automation → Terminal → Microsoft Word einschalten.

**Windows:** Das Tool ist für den Mac gebaut und nur dort getestet. Unter Windows musst du einiges selbst lösen, zum
Beispiel den Start (`start.command` läuft dort nicht), die PDFs (LibreOffice statt Word) und das Diktieren.

## So funktioniert es

1. **Profil anlegen:** Unten rechts führt dich „Erste Schritte“ durch alles. Claude befragt dich zu deinen Stationen, du
   tippst oder diktierst. Je genauer du erzählst, desto besser werden die Bewerbungen.
2. **Stelle einfügen:** Link unter „Heute“ einfügen und starten. Nach ein paar Minuten liegen die Unterlagen bereit, dazu
   eine Einschätzung, wie gut du passt.
3. **Prüfen und ändern:** Klick im Dokument auf eine Stelle und schreib dazu, was anders soll. Claude setzt es um.
4. **Abschicken:** Mappe als PDF exportieren und selbst abschicken. Viele Online-Formulare füllt das Tool vor, den letzten
   Klick machst immer du.

![Eine Station im Profil](docs/bilder/station.png)

Alles Weitere (Warteschlange, Kontakte, eigene Vorlage, Einstellungen) steht in der [Anleitung](docs/ANLEITUNG.md).

## Gut zu wissen

- Deine Daten bleiben in deinem Projektordner und landen nicht in Git. Für die KI-Schritte gehen Teile davon an Anthropic
  und, falls du Codex als Ersatz einrichtest, an OpenAI.
- Der Server ist nur von deinem Rechner aus erreichbar und hat keine Anmeldung. Gib den Port nicht nach außen frei.
- Lies jeden Text, bevor du ihn abschickst. Du nutzt das Tool auf eigene Verantwortung.
- LinkedIn und manche Portale verbieten automatisches Abrufen. Die LinkedIn-Suche ist deshalb ausgeschaltet.

Code unter [MIT-Lizenz](LICENSE), fremde Bestandteile in [THIRD_PARTY.md](THIRD_PARTY.md).
