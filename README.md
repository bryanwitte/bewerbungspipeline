# Lebenslauf-Pipeline

Erzeugt aus deiner Stationen-Datenbank für jede Stelle einen passenden Lebenslauf als Word-Datei mit PDF, im Design deiner Vorlage. Claude Code nutzt dein Claude-Abo. Bei einem Claude-Abo-Limit kann die lokal angemeldete Codex-CLI mit deinem ChatGPT-Abo übernehmen.

## Einrichtung (einmalig, auf dem Mac)

1. **Claude Code installieren und einloggen** (falls noch nicht geschehen):
   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   claude        # einmal starten, mit deinem Claude-Konto (Pro/Max) einloggen, dann /exit
   ```
   Wichtig: Es darf **keine** Umgebungsvariable `ANTHROPIC_API_KEY` gesetzt sein, sonst nutzt Claude Code die API statt deines Abos. Die Pipeline entfernt sie für ihre Aufrufe zur Sicherheit trotzdem.
   Für den automatischen Wechsel installiere zusätzlich die [Codex-CLI](https://learn.chatgpt.com/docs/codex/cli) und melde sie mit `codex login` bei ChatGPT an. `codex login status` sollte `Logged in using ChatGPT` ausgeben. Die Pipeline akzeptiert für Codex die ChatGPT-Anmeldung.
2. **Starten:** im Terminal
   ```bash
   cd <Ordner>/lebenslauf-pipeline
   ./start.command
   ```
   Beim ersten Start wird die Python-Umgebung eingerichtet, danach öffnet sich der Browser auf `http://127.0.0.1:8765`. Später reicht ein Doppelklick auf `start.command`. Falls macOS den Doppelklick blockiert: Rechtsklick → Öffnen.
3. **Erste PDF-Erzeugung:** Word wird kurz ferngesteuert. macOS fragt einmal, ob das Terminal Word steuern darf → **Erlauben**. Word fragt einmal nach Dateizugriff: den Ordner `bewerbungen/_word` freigeben, dort konvertiert es immer, danach kommt keine Abfrage mehr.

## Erste Schritte als neue Nutzerin oder neuer Nutzer

Deine persönlichen Dateien liegen nicht in Git. Beim ersten Start legt das Tool sie aus `muster/` an und überschreibt danach nie wieder etwas:

- `config.yaml` mit den Einstellungen,
- `daten/` mit deinen Stammdaten, Stationen, Regeln und Dokumenten,
- `vorlage/` mit den Word-Vorlagen für Lebenslauf und Anschreiben.

Unten rechts zeigt „Erste Schritte“, was noch fehlt, bis alles abgehakt ist. Jeder Punkt führt direkt an die richtige Stelle.
Im Profil stehen Foto und Kontakt, darunter drei Interviews: dein Weg bis heute, was dich antreibt und was du suchst. Du
kannst tippen oder diktieren. Eine Bewerbung lässt sich erst erstellen, wenn Stammdaten und mindestens eine Station da sind. Im Einzelnen:

1. **Stammdaten:** Reiter „Daten“ → Person öffnen und Name, E-Mail, Telefon, LinkedIn, Ort, Sprachen und Kenntnisse eintragen (oder direkt `daten/person.yaml`). Name und Kontakt landen automatisch im Kopf von Lebenslauf und Anschreiben.
2. **Foto:** Ein Bewerbungsfoto im Hochformat hochladen (liegt dann als `daten/foto.jpg` im Projekt). Ohne Foto bleibt ein grauer Platzhalter, auf Englisch wird das Foto standardmäßig weggelassen (`foto:` in `config.yaml`).
3. **Motivation und Suchprofil:** Beides fließt ins Anschreiben ein und macht den größten Unterschied zu einem Standardtext.
   Die Motivation sind ein bis fünf kurze Punkte in eigenen Worten. Das Suchprofil
   (Zeitraum, Bereiche, Orte) entsteht im Gespräch mit Claude unter Profil → „Was du suchst“.
4. **Stationen:** Unter „Daten“ mit „+ Neue Station“ anfangen und dich von Claude befragen lassen (siehe „Daten pflegen“). Zeugnisse und Notenspiegel unter „+ Dokumente“ hochladen.
5. **Erste Bewerbung:** Link zu einer Stellenanzeige einfügen, prüfen, anmerken. Was du allgemein korrigierst, merkt sich das Tool unter Einstellungen (Zahnrad oben rechts) → Regeln.

Nichts davon wird committet: `daten/`, `vorlage/`, `config.yaml`, `bewerbungen/` und `suche/` stehen in `.gitignore`.

## Ablauf

1. **Bewerbungen → „+ Neue Bewerbung“:** Link einfügen und „Erstellen“ (ca. 2–4 Minuten). Lässt sich die Anzeige nicht laden, den Text einfügen. Unter „Weitere Angaben“: Kontakt/Lead, Hinweise fürs Anschreiben, Sprache.
   - Claude wählt passende Stationen und Fakten, formuliert die Stichpunkte nach dem Harvard-Leitfaden (Aktionsverb + Was + Wirkung, max. 22 Wörter je Punkt, max. 60 Wörter und 4 Punkte je Station) und schätzt ehrlich ein, wie gut du passt.
   - Ähnliche Stationen können zu einem Eintrag zusammengefasst werden (z. B. „Kellner in verschiedenen Restaurants“) – gepflegt unter Daten → Zusammenfassungen.
   - Der Lebenslauf passt garantiert auf eine Seite: erst wird nach Priorität gekürzt, dann mit KI, notfalls werden weitere Inhalte gestrichen. Ohne PDF wird die Länge geschätzt.
2. **Prüfen & anmerken:** Links die Vorschau (Lebenslauf, Anschreiben, E-Mail). Einfach auf eine Stelle klicken und notieren, was sich ändern soll. Rechts unter „Änderungen“ stehen alle Anmerkungen, dazu Felder für allgemeine Wünsche.
3. **„Änderungen umsetzen“:** Claude überarbeitet die betroffenen Dokumente, danach erscheint die neue Vorschau. Jede Anmerkung wird eingeordnet (nur diese Bewerbung / allgemeine Regel / Datenkorrektur) – prüfen und „Übernehmen“.
   Allgemeine Entscheidungen aus deinen Anmerkungen merkt sich das Tool ohne Rückfrage als Regel (höchstens zwei je Runde). Du siehst sie unter „zuletzt umgesetzt“ und kannst sie unter Einstellungen → Regeln ändern; `regeln_lernen: false` in `config.yaml` schaltet das ab.
4. **Passung:** Kreis mit Prozentwert, Empfehlung, Stärken, Lücken (mit Gewicht und Vorschlag, wie man sie schließt) und Richtungen, um für solche Stellen besser zu passen.
5. **„Bewerbungsmappe exportieren“:** Vorschlag mit Häkchen (Anschreiben, Lebenslauf, passende Zeugnisse) → ein PDF. Neben Anschreiben und Lebenslauf wählst du die Version (Standard: die aktuelle). Die Zeile „Anlagen“ im Anschreiben der Mappe wird passend zur Auswahl gesetzt; die gespeicherten Anschreiben-Versionen bleiben unverändert. Die Zeile „Anlagen“ lässt sich im Dialog abschalten oder per Anmerkung entfernen („Zeile Anlagen entfernen“). Enthält ein Dokument mehrere Sprachen hintereinander (z. B. Notenspiegel erst deutsch, dann englisch), erkennt das Einlesen die Seitenblöcke; im Dialog wählst du dann Deutsch, Englisch oder beide, vorausgewählt ist die Sprache der Bewerbung. Die Mappe heißt z. B. `Bewerbungsmappe_MaxMustermann_Acme.pdf` (kurzer Firmenname ohne Zusätze in Klammern). Das Datum im Anschreiben gilt in der Zeitzone aus `config.yaml` → `zeitzone` (Standard Europe/Berlin), nicht nach der Uhr des Rechners; ein anderes Datum lässt sich per Anmerkung setzen („Datum auf 04.11.2026“). Danach lässt sich die Bewerbung direkt als „Abgeschickt“ markieren.
6. **Status:** In der Liste und oben in jeder Bewerbung: Entwurf, Abgeschickt, In Prüfung, Vorstellungsgespräch, Angebot, Abgelehnt, Zurückgezogen. Gelöschte Bewerbungen landen in `bewerbungen/_papierkorb/`.
7. **Ergebnis:** Pro Bewerbung ein Ordner unter `bewerbungen/` mit allen Versionen (`v1`, `v2` …), Anschreiben, Mappe, Stellenanalyse, Anmerkungen und Feedback. Ältere Version wieder nutzen: in der Vorschau auswählen und „Mit Version n weiterarbeiten“ klicken. Danach bauen Änderungen, Anschreiben und Bewerbungsmappe auf ihr auf, die nächste Änderung wird als neue Version gespeichert (z. B. „Version 5 (aus 2)“), nichts geht verloren.

**PDF-Vorschau auf dem Mac:** Word wird ferngesteuert. Fehlt die Vorschau, steht der genaue Grund im Vorschaubereich, dazu ein Knopf „PDF erneut versuchen“. Meist muss nur einmal erlaubt werden, dass das Terminal Word steuert (Systemeinstellungen → Datenschutz & Sicherheit → Automation → Terminal → Microsoft Word). Test im Terminal: `.venv/bin/python werkzeuge/pdf_test.py` – zeigt für jede Variante den genauen Fehler.

**Schreibstil (Humanizer):** Alle Texte folgen den Regeln des Humanizer-Skills: keine Gedankenstriche, keine „nicht nur … sondern“-Floskeln, keine aufgeblähten Wörter. Anschreiben und E-Mail gehen zusätzlich durch einen zweiten Durchgang mit dem vollständigen Skill (`vorlage/humanizer.md`). Abschalten lässt er sich in `config.yaml` unter `humanizer: anschreiben: false`.

**Bewerbungsportale (ATS):** Lebenslauf und Anschreiben sind so aufgebaut, dass Portale sie sauber auslesen: eine Spalte, echter Text, Kenntnisse als „Label: Werte“ in einer Zeile, das große Kopfbild wird beim Erzeugen als JPEG gespeichert (PDF unter 1 MB statt ~4 MB). Das Foto erscheint standardmäßig nur im deutschen Lebenslauf (`config.yaml` → `foto: {de: true, en: false}`); pro Bewerbung lässt es sich über „Foto: an/aus“ über der Vorschau umschalten, Lebenslauf und Anschreiben werden dann ohne KI neu erzeugt.

**Gestaltung:** Überschriftenfarbe im Lebenslauf und Fotoposition im Kopf stehen in `config.yaml` → `gestaltung` (`ueberschrift_farbe: "37AE2A"`, `foto_abstand_oben_mm: 11.1`) und werden beim Erzeugen gesetzt, die Vorlagen in `vorlage/` bleiben unverändert. Zeile löschen heißt: wie in der Vorlage.

**Anschreiben nach Unternehmenstyp:** Die Analyse der Anzeige erkennt den Unternehmenstyp (Startup, Scale-up, Mittelstand, Konzern, US Big Tech, Forschung, Beratung) und ob die Anzeige duzt. Danach richten sich Anrede, Länge, Schwerpunkt und E-Mail-Stil (Regeln aus einer Recherche zu Recruiter-Umfragen und Career Services, siehe `TYPEN` in `cvpipe/prompts.py`). Unter „Kontakt & Hinweise“ lassen sich Typ und Anrede von Hand festlegen. Das Anschreiben bekommt nur die Stationen, die im Lebenslauf stehen (plus die, die du in Hinweisen oder Kommentaren erwähnst); das spart pro Anschreiben rund ein Drittel der Tokens.

**Zahlen und Fachbegriffe je Stelle:** Die Analyse erkennt Region (Europa/USA) und wie fachnah die Leser sind. Für europäische Stellen nennt der Lebenslauf nur exakte, sichere Zahlen und keine Schätzungen („around 90%“, „10 to 12“); das prüft das Tool und lässt es korrigieren (`config.yaml` → `zahlen`). Für fachfremde oder fachnahe Leser (z. B. VC) werden Kürzel wie MBSE, WBS, STL/STEP oder Voxel ausgeschrieben oder einfacher gesagt, im Englischen auch deutsche Begriffe wie GbR oder Hiwi. Was trotzdem stehen bleibt, erscheint als Hinweis.

**Gestrichen beim Einpassen:** Unter „Änderungen“ steht, welche vorgeschlagenen Stichpunkte und Einträge wegen Wortbudget oder Seitenlänge rausgefallen sind, mit Grund. „Wieder rein“ macht daraus einen Änderungswunsch. Die wichtigsten Stationen (Eintrag mit Priorität 1) haben ein größeres Wortbudget (`umfang` → `woerter_pro_station_prio1`).

**Änderungen umsetzen:** Anmerkungen und Kommentare gelten nur für diese Bewerbung, es gibt nichts mehr zu bestätigen. Kommentare haben Vorrang vor allen Regeln (Zahlenstil, Fachbegriffe, Länge). Danach prüft das Tool, ob Zahlen und „zitierte“ Formulierungen aus deinen Kommentaren wirklich im Ergebnis stehen, und meldet es sonst. Titel und Untertitel lassen sich per Kommentar für diese Bewerbung ändern; dauerhafte Regeln trägst du unter „Regeln“ ein.

## Warteschlange

Unter Bewerbungen → „Warteschlange“ (oder per Datei `warteschlange.txt` im Projektordner, eine Zeile je Link) reihst du viele Stellen auf einmal ein. „Abarbeiten“ legt je Link eine Bewerbung an und übernimmt dabei einen passenden fertigen Lebenslauf, wenn es einen gibt. `warteschlange.parallel_links` in `config.yaml` legt fest, wie viele Links gleichzeitig bearbeitet werden (Standard: einer). Bei einem Claude-Abo-Limit setzt Codex den laufenden KI-Schritt fort und ein Pop-up meldet den Wechsel. Ist Codex ebenfalls am Limit oder fehlt die ChatGPT-Anmeldung, pausiert die Warteschlange. Ob ein Anschreiben dazukommt, stellst du unter Einstellungen ein (Standard: nur wenn die Anzeige eins verlangt).

## Formulare vorausfüllen

Sobald eine Bewerbung bei „Bewerbung einreichen“ steht, füllt das Tool ihr Online-Formular von selbst aus (abschaltbar
unter Einstellungen): ein unsichtbares Chromium ohne Fenster öffnet die Anzeige, Claude ordnet jedem Feld einen Wert aus
deinen Unterlagen zu, Lebenslauf, Anschreiben und Zeugnisse werden hochgeladen. Grün heißt ausgefüllt, gelb bitte prüfen.
„Formular öffnen“ lädt die Seite in einem eigenen Chromium-Fenster und füllt sie aus Claudes gemerkten Antworten, ohne
neuen KI-Aufruf (nur wenn sich das Formular geändert hat, fragt es Claude neu). Im Fenster arbeitest du wie in jedem
Browser, CAPTCHAs inklusive, und schickst selbst ab. Verlangt ein Portal eine Anmeldung, meldest du dich im Fenster an
(das Profil in suche/browser_fenster/ merkt sich das) und klickst dann „Im Fenster ausfüllen“: gefüllt wird das
Formular, das gerade im Fenster steht. Was du im Fenster prüfst und abschickst, merkt sich das Tool beim Markieren als „abgeschickt“
(daten/formular_antworten.json), auch die Auswahl in Dropdowns: dieselbe Frage im nächsten Formular ist dann grün, und
für ähnlich formulierte Fragen bekommt Claude deine früheren Antworten mit. Visum und Arbeitserlaubnis gelten nur im
selben Gebiet (USA, EU, UK, Schweiz, erkannt am Ort der Stelle). Freitexte, Gehalt, Startdatum und einzelne Haken ohne
ihre Frage bleiben ausgenommen. LinkedIn-Bewerbungen füllt das Tool nicht aus.

- Zeitraum je Bewerbung: Steht in der Notiz `# verfügbar ab Februar 2027 für 6 Monate`, nennt das Anschreiben genau das statt der Angaben aus dem Suchprofil. Später änderbar unter „Kontakt & Hinweise“ → „Verfügbarkeit für diese Bewerbung“.
- Initiativbewerbung: `initiativ: Firma https://website # verfügbar ab …`. Das Tool schreibt einen Steckbrief aus der Website, schaut, ob die Firma ein allgemeines Bewerbungsformular hat (dann bekommst du Lebenslauf, Anschreiben und den Link dorthin), sucht sonst einen Ansprechpartner (Talent/People und Teamleads zuerst) und legt einen Mail-Entwurf mit der Bewerbungsmappe im Anhang ab. „Mail-Entwurf öffnen“ in der Bewerbung öffnet ihn in Apple Mail; du prüfst und schickst selbst ab. Vermutete Adressen (aus dem E-Mail-Muster der Firma) sind markiert. Nach Änderungen am Anschreiben: Menü ⋯ → „Mail-Entwurf neu erstellen“.

## Neue Oberfläche

`http://127.0.0.1:8765/` öffnet die neue Oberfläche. Oben steht eine Leiste mit Icons: Heute, Bewerbungen, Kontakte,
Daten, Statistik und Einstellungen. Heute ist die Startseite und ein kleines Dashboard: die wichtigsten Zahlen, ein Feld
zum Einreihen neuer Links, laufende Arbeiten je Firma, deine Aufgaben, Fristen und die letzten Bewerbungen.
Das Fragezeichen startet einen Rundgang. Oben zeigt ein grüner Punkt die aktiven Modelle an. „Codex · Auto“ steht
für die Modellauswahl der Codex-CLI. Ein Klick öffnet den Verbrauch. Unter Bewerbungen liegen die Warteschlange, die Liste aller Bewerbungen, beendete
Abläufe und die Sperrliste. Neben jeder Bewerbung steht das Logo der Firma (von ihrer Website geholt und in
`suche/cache/logos/` gespeichert, sonst der Anfangsbuchstabe); die Passung steht im Reiter „Passung“ der Bewerbung. „Was du suchst“ (Verfügbarkeit) liegt im Profil, der Verbrauch ist ein Unterreiter der Einstellungen. Die Stellensuche
mit Sichten ist vorerst ausgeschaltet. ⌘K springt zu jeder Ansicht und Bewerbung, `g h`, `g b`, `g k`, `g d` wechseln
zu Heute, Bewerbungen, Kontakte und Daten. Die alte Oberfläche ist vorerst noch unter `/klassisch` erreichbar. Wer an
der Oberfläche etwas ändern will, findet in `web/README.md`, wie man sie baut (Node nötig, zum Benutzen nicht).

## Heute: Ablauf je Firma

Einen Knopf zum Vorbereiten gibt es nicht mehr. Die Warteschlange bereitet jede Firma direkt nach ihrer Stelle vor
(Kontakte, Recherche, LinkedIn-Notizen). Was danach offen bleibt, weil ein Limit kam oder eine Frist abgelaufen ist,
holt die App von selbst nach, sobald Heute geladen wird: bis zu `ablauf.parallel_firmen` Firmen gleichzeitig, nach
einem Limit erst 20 Minuten später, Firmen mit Fehler nur über ⋯ „Nur diese vorbereiten“.
Die Dokumenterstellung bleibt nacheinander.
Die KI sucht für bis zu zwei Personen je Firma einen belegten persönlichen Aufhänger und schreibt jeweils
eine LinkedIn-Notiz mit maximal 300 Zeichen. Die Sprache richtet sich nach eigenen Beiträgen der Person,
dann nach der Ausschreibung. Im Zweifel wird Englisch verwendet. Eine E-Mail-Adresse ist nicht erforderlich.

Unter „Zu tun“ öffnet „Notiz prüfen“ den Text direkt neben der Liste. Kopiere ihn, öffne das Profil im selben Tab
und versende die Einladung selbst. Mit „Zurück“ kommst du zur Aufgabe und kannst den Versand bestätigen.
Die App versendet nichts. Die Liste aktualisiert sich automatisch. Nach einer Woche ohne Annahme wird die
nächste Person vorgeschlagen. Markiere angenommene Anfragen unter Kontakte als „vernetzt“. Erst dann erscheint
nach der Nachfassfrist eine Erinnerung für eine Nachricht. Bei einer Antwort pausiert die Firma.

Über der Liste wählst du die Art der Aufgabe (Bewerbungen, Notizen, Kaltmails, Nachfassen). Bei Bewerbungen kommt
eine zweite Auswahl dazu: „Formular ausgefüllt“ zeigt nur die, deren Formular die App schon mit Unterlagen oder
Freitext gefüllt hat, „Von Hand“ den Rest (LinkedIn, Workday, Anmeldung nötig, kein Formular gefunden). Die Auswahl
bleibt im Browser gemerkt. Unter „Alle“ stehen Bewerbungen mit ausgefülltem Formular oben und die von Hand unten.

Bei Topfirmen (Menü ⋯, „Topfirma, mehr Personen“) sucht die KI etwa fünf Leute, vor allem Teamleads und Leute im Team.
Bis zu vier davon werden angeschrieben (einstellbar), zwei gleichzeitig, auch noch nach der Bewerbung. Head-of-Leute und
Führung kommen erst dran, wenn sonst niemand übrig ist. Die Namen stehen in `suche/topfirmen.json`.

- Parallel bedeutet LinkedIn-Anfrage und Bewerbung am selben Tag.
- Bei „Kontakt zuerst“ ist die Bewerbung nach spätestens `ablauf.kontakt_zuerst_tage` (4) Tagen dran.
- Bei „Initiativ“ folgt die Bewerbung nach `ablauf.initiativ_tage` (14) Tagen ohne Antwort über Formular oder Mail.

Neue Firmen kommen aus der Warteschlange (abschaltbar mit
`ablauf.aus_warteschlange: false`) oder über „Ablauf starten“ bei einer gemerkten Stelle. Initiativ-Zeilen der
Warteschlange legen dann nur Steckbrief und Ablauf an; die Bewerbung entsteht erst nach der Frist.

## Stellensuche

Der Reiter „Stellensuche“ führt in fünf Schritten von der Suche bis zur Kontaktaufnahme. Die Leiste oben zeigt,
wo du stehst und wo etwas offen ist. Suchprofil, Treffer, Firmen und Kontakte liegen in `suche/` (nicht in Git).

1. Profil: kurzes Suchinterview (Zeitraum, Bereiche, Orte, Wünsche). „Auswerten“ macht daraus ein Suchprofil mit
   harten Kriterien (filtern ohne KI), weichen Kriterien und Suchrichtungen. Auch als YAML bearbeitbar. Darunter steht,
   was Claude aus deinen Urteilen (Merken, Top, Passt nicht) gelernt hat.
2. Finden: Suchrichtung wählen, „Suche starten“. Durchsucht Arbeitsagentur, Arbeitnow, auf Wunsch LinkedIn (öffentlich,
   ohne Login, siehe „Rechtliches“) und die Karriereseiten deiner Firmen kostenlos und lässt Claude die neuen Treffer bewerten (Passung 0 bis 100
   mit Begründung). Mit dem Haken „Auch Firmen für Initiativbewerbungen suchen“ sucht Claude vorher per Websuche Firmen,
   die zu dieser Suchrichtung und deinem Profil passen, ohne dass du etwas neu eingibst. Sie kommen mit Steckbrief als
   Initiativ-Karten in Schritt 3 und auf die Firmen-Merkliste, damit auch ihre offenen Stellen mitkommen. Bisherige
   Treffer bleiben, es kommen nur neue dazu. Eigene Firmenbeschreibungen gehen weiter über `firmensuchen` im YAML.
   „Anpassungen für diese Suche“ (optional, je Suchrichtung im Browser gemerkt): „Nur diese Orte“ (z. B. Köln)
   filtert Stellen und Firmen ohne KI statt der Orte im Profil; „Wunsch an Claude“ (z. B. „nur Startups mit eigener
   Hardware“) gilt für Firmensuche und Bewertung mit Vorrang. Das Suchprofil bleibt unverändert.
3. Sichten: eine Stelle nach der anderen, beste zuerst, mit kurzem Firmensteckbrief. Fehlen Steckbriefe, ergänzt
   „Firmeninfos ergänzen“ sie aus Anzeige und Vorwissen (ungeprüft markiert). „Merken“ (Taste →) legt die Karte in Schritt 4, „Top“ (↑) markiert sie als sehr
   interessant (steht in Schritt 4 oben, zählt beim Lernen stärker), „Passt nicht“ (←) blendet aus, „Später“ (↓)
   schiebt nach hinten. Nach „Passt nicht“ lässt sich ein Grund ergänzen; alles ist rückgängig zu machen.
   In Sichten und Gemerkt filterst du nach Standort (mehrere möglich, „Munich“ und „Metropolregion München“ zählen als München) und sortierst nach Passung, Datum, Firma oder Standort. Die Auswahl gilt in beiden Schritten und bleibt gespeichert.
4. Gemerkt: je Stelle „Kontakte finden“ oder „Bewerbung erstellen“ (lädt die volle Anzeige und baut Lebenslauf und
   Anschreiben wie bei „Neue Bewerbung“). „Ähnliche Firmen finden“ sucht per Websuche Firmen wie diese, als Initiativ-Karten und für die Merkliste.
5. Kontakte: Die KI schlägt passende Personen aus öffentlichen Quellen vor. Bei unsicherem Bezug
   sind bis zu zwei weitere Vorschläge möglich. „LinkedIn-Entwürfe schreiben“ erstellt eine kurze Notiz
   und eine Nachricht für nach der Annahme. Über `suche.notiz_max_zeichen` lässt sich ein niedrigeres Limit
   als 300 einstellen. Frühere Mailentwürfe bleiben unter den weiteren Optionen am Kontakt erhalten.
   In der Bewerbung zeigt der Reiter „Stellensuche“ Steckbrief, Stelle und alle Kontakte mit Stand und Entwürfen.

   Kaltmail statt LinkedIn: „Person recherchieren für eine Kaltmail“ sucht zu einer Person ein bis drei belegte Dinge
   (Beitrag, Vortrag, Projekt, Jobwechsel, jeweils mit Link), ihre eigenen Begriffe und einen Aufhänger. Findet sich
   nichts Belegtes, sucht die Vorbereitung automatisch unter den übrigen Vorschlägen weiter. Danach gibt es zwei
   Arten: „Kaltmail zur Stelle“ (nennt die Stelle und einen belegten Erfolg, kleine Frage an Teamlead oder Hiring Manager)
   und „Coffee-Chat-Mail“ (10 bis 15 Minuten Gespräch, ausdrücklich ohne Frage nach Job oder Empfehlung). Höchstens 90 Wörter
   (`suche.kaltmail_max_woerter`), kein Anhang: Lebenslauf und Mappe kommen erst, wenn jemand antwortet. „In Apple Mail
   öffnen“ legt den Entwurf unter `suche/kaltmails/` ab und öffnet ihn; abschicken machst du, danach „Erledigt: Kaltmail
   geschickt“. Nach 7 Tagen ohne Antwort erscheint „nachfassen“. Grob: Recherche etwa 25k Tokens, Mail etwa 6k.

Grober Verbrauch: Suchen 0, Bewerten etwa 7 bis 9k Tokens je 25 Treffer, Firmen suchen und Kontakte recherchieren je
etwa 25 bis 35k (die Websuche nutzt nur Suchtreffer; ganze Seiten erlaubt `suche.websuche_seiten_abrufen: true`, dann
etwa 50 Prozent mehr), Nachrichten etwa 5k plus Humanizer (beim ersten Mal etwa 12k, danach meist aus dem Cache).
Die Stationen-Datenbank (etwa 25k Tokens) steht in einem festen Systemteil, den Claude cacht: mehrere Bewerbungen kurz
hintereinander und mehrere Änderungsrunden zahlen sie nur beim ersten Mal voll.

## Statistik

Der Reiter „Statistik“ rechnet ohne KI aus dem Status deiner Bewerbungen: abgeschickt, Antwort-, Gesprächs-, Angebots- und Absagequote, ein Sankey-Diagramm von „erstellt“ bis „Angebot“, Bewerbungen pro Tag, wann du abschickst, wo es am besten klappt (Unternehmenstyp, Art, Sprache, Region), Passung gegen Ergebnis und ein paar Fakten nebenbei. Je sauberer du den Status pflegst (abgeschickt, Absage, Gespräch), desto genauer wird es. Ohne Reaktion nach 30 Tagen zählt eine Bewerbung als „keine Antwort“.

## Einstellungen

Das Zahnrad oben rechts öffnet die Einstellungen: Ansicht beim Sichten (Liste oder Karten), Foto je Sprache, Umgang mit Zahlen, Seitenzahl, Humanizer, automatisches Lernen und die Regeln für Lebenslauf und Anschreiben. Alles außer der Ansicht wird in `config.yaml` bzw. `daten/regeln*.md` gespeichert.

## Daten pflegen

- **Daten → „+ Dokumente“** (oder Dateien auf die linke Leiste ziehen): Zeugnisse, Zertifikate oder Notenspiegel hinzufügen (PDF, Word, Bilder, auch Scans). Claude schlägt die passende Station vor (z. B. Abizeugnis → Abitur), du bestätigst oder änderst die Zuordnung.
  - **Automatische Auswertung:** Claude liest jedes Dokument, ordnet es deinen Stationen zu, vergibt Tags und schreibt eine Kurzbeschreibung. Bei Zeugnissen ordnet Claude außerdem die Zeugnissprache ein.
  - **Ablage:** Der Inhalt wird als Text (Markdown) gespeichert, in `daten/dokumente/`.
  - **Fehlende Fakten:** Was im Dokument steht, aber in deinen Daten fehlt, übernimmst du per Klick.
  - **Bewerbungsmappe:** Per Häkchen legst du fest, ob das Dokument standardmäßig in die Mappe kommt.

- **Reiter „Daten“:** Links stehen alle Stationen nach Kategorien, auf- und zuklappbar, darunter Dokumente, Zusammenfassungen und die bisherigen Befragungen. Pro Station gibt es die Unterreiter Übersicht, Befragung, Freitext und YAML.
- **Befragung (empfohlen):** Claude befragt dich zu einer Station, und zwar erst mit Basisfragen aus `daten/interview_fragen.yaml`, dann mit gezielten Vertiefungen zu deinen Antworten (Zahlen, Tools, Ergebnisse, eigene Rolle).
  - **Weitere Modi:** „Was fehlt noch?“ sucht nach Stationen und Kenntnisse, die noch gar nicht erfasst sind. „+ Neue Station“ legt eine neue an.
  - **Antworten:** tippen oder über den Mikrofon-Knopf diktieren. Senden mit ⌘+Enter. Fragen kannst du überspringen und frühere Antworten nachträglich bearbeiten. Eine Befragung wird erst mit der ersten abgeschickten Antwort angelegt. Unabgeschickter Text bleibt als Entwurf gespeichert (oranger Punkt in der Seitenleiste). Pro Station wird die letzte Befragung fortgesetzt, „Neue Befragung“ beginnt eine frische.
  - **Auswerten & übernehmen:** Claude macht Vorschläge für die Stationsdateien und neue Kenntnisse. Du prüfst und speicherst. Offene Punkte greift Claude beim Weiterbefragen als Erstes auf.
  - **Diktieren:** Läuft über Whisper (large-v3-turbo), lokal auf dem Mac (Apple Silicon), kostenlos und offline. Ein Klick auf den Mikrofon-Knopf startet die Aufnahme, ein zweiter beendet sie, dann erscheint der Text nach wenigen Sekunden. ⌘+Enter während der Aufnahme beendet sie und schickt die Antwort ab. Über DE/EN neben dem Mikrofon wechselst du die Sprache. Beim ersten Start wird das Modell einmalig geladen (~1,6 GB). Fachbegriffe, die richtig geschrieben werden sollen, trägst du in `config.yaml` unter `diktat.zusatzbegriffe` ein. Ohne Whisper nutzt die App die Spracherkennung des Browsers.
- **Stationen ansehen & ändern:** Stationen werden als lesbare Karte angezeigt.
  - **Eckdaten:** Position, Firma, Ort und Zeitraum stehen als feste Felder oben, bei Ausbildung auch die Note. Sie landen genau so im Lebenslauf. Beim Zeitraum genügt das Jahr. Fehlt der Beginn, ist die Station markiert und kommt in keinen Lebenslauf.
  - **Bearbeiten:** Öffnet ein Formular mit Feldern und Fakten.
  - **Mit Claude ändern:** Kleine Änderungen per Satz, z. B. „Englischer Titel: Working Student“. Die Änderung wird als Vorschlag markiert, du speicherst sie selbst.
  - **Nach der Befragung:** Alle Vorschläge einzeln oder per „Alle speichern“ übernehmen.
  - **YAML:** Die Rohdatei gibt es nur noch eingeklappt für Experten.
- **Reiter „Daten“:** Station auswählen, unter „Per Freitext ergänzen“ einfach erzählen oder diktieren, was du dort gemacht hast, und auf „Strukturieren“ klicken. Claude macht daraus einzelne Fakten und nennt dir, was für einen starken Lebenslauf noch fehlt. Prüfen, dann speichern.
- Die Stationen liegen als YAML-Dateien in `daten/stationen/` (Aufbau: `daten/STATIONEN_SCHEMA.md`). `aktiv: false` blendet eine Station aus.
- `daten/person.yaml` enthält Sprachen und das **Kenntnis-Inventar**. Nur was dort steht, darf in die Kenntnisse-Zeilen.
- Mit `TODO` markierte Stellen sind Lücken, die du füllen solltest. Je mehr konkrete Details (Tools, Zahlen, Ergebnisse) dort stehen, desto besser werden die Lebensläufe.

## Design ändern

`vorlage/vorlage.docx` in Word öffnen. Sie enthält je einen Musterabsatz pro Typ (`{{SECTION}}`, `{{TITLE}}`, `{{BULLET}}` …). Diese kannst du frei gestalten, z. B. Schrift, Farbe oder Abstände. Platzhalter nicht löschen. Mit dem Knopf ↻ in einer Bewerbung wird die aktuelle Version ohne KI-Aufruf neu erzeugt. Im Kopf stehen die Platzhalter `{{VORNAME}}`, `{{NACHNAME}}`, `{{KONTAKT}}` (E-Mail und Telefon), `{{LOCATION}}` und `{{LINKEDIN}}`; die Werte kommen aus `daten/person.yaml`. Das Foto ist das Bild mit dem Namen „Photo“, es wird durch `daten/foto.jpg` ersetzt. Das unveränderte Original liegt in `muster/vorlage/`.

## Verbrauch & Modelle

- **Verbrauch ansehen:** Ein Klick auf die Statuszeile oben rechts („Verbrauch ›“) zeigt die Tokens je Arbeitsschritt und Modell der letzten 7 Tage.
- **Modelle je Aufgabe:** In `config.yaml` unter `modelle`. Opus kommt standardmäßig nur noch für das Erstellen von Lebenslauf und Anschreiben zum Einsatz. Alles andere läuft mit Sonnet: Analyse, Feedback, Befragungen, Auswertungen, Kürzen und Dokumente.
- **Codex als Ersatz:** Unter `codex` kannst du den CLI-Pfad und optional ein Codex-Modell setzen. Erst ein neuer KI-Aufruf nach der gemeldeten Reset-Zeit versucht es wieder mit Claude. Ist die Reset-Zeit unbekannt, wartet die App 30 Minuten bis zum nächsten Versuch.
- **Kürzen ohne KI:** Claude liefert beim Erstellen etwas mehr Inhalt als auf die Seite passt und vergibt Prioritäten. Gekürzt wird danach ohne KI, nach Priorität. Ein zusätzlicher KI-Aufruf kommt nur noch selten dazu.

## Einstellungen (`config.yaml`)

- Modelle (`opus` für das Erstellen, `sonnet` für die Analyse), maximale Seitenzahl, Dateinamen, PDF-Erzeugung (Word/LibreOffice) und Port.
- Wenn du auf deinem Plan oft an Limits stößt: `erstellen: sonnet` setzen.

## Für später: Erweiterungen

Alle Schritte sind einzeln nutzbar, z. B. `pipeline.neue_bewerbung()` oder die Endpunkte unter `/api/...`. Ein Anschreiben-Modul kann `bewerbungen/<id>/stelle.json` (Stellenanalyse) und `v<n>.json` (gewählte Inhalte) direkt wiederverwenden. `cvpipe/llm.py` führt Claude-Aufrufe aus und steuert den Wechsel. `cvpipe/llm_codex.py` passt die Aufrufe an die Codex-CLI an.

Kommandozeile: `.venv/bin/python -m cvpipe neu --url <LINK>` oder `--datei anzeige.txt`.

## Antwort auf Absagen

Im Repo liegt ein Skill für Claude Code. Starte `claude` im Projektordner, füge die Absage ein und schreib „Antwort auf
Absage“. Claude sucht die passende Bewerbung und schreibt eine kurze Antwort, die um Feedback bittet. Verschickt wird nichts.

## Sicherheit

Der Server lauscht nur auf `127.0.0.1` und lehnt Anfragen fremder Webseiten ab (`cvpipe/schutz.py`). Eine Anmeldung gibt es
nicht: Gib den Port nicht über einen Tunnel oder Reverse-Proxy nach außen frei, sonst liegen deine Bewerbungsdaten offen.
Für KI-Schritte gehen Teile deiner Daten an Anthropic (Claude) und, falls du Codex nutzt, an OpenAI.

## Rechtliches

- Du nutzt das Tool auf eigene Verantwortung. Prüfe jeden Text, bevor du ihn abschickst.
- LinkedIn verbietet in seinen Nutzungsbedingungen das automatische Abrufen. Die Quelle ist deshalb für neue Installationen
  aus. Wer sie trotzdem will, ergänzt `linkedin` in `config.yaml` unter `suche` → `quellen`. Auch andere Portale können
  automatisches Abrufen oder Ausfüllen untersagen.
- Kontaktdaten anderer Menschen sind personenbezogene Daten. Speichere nur, was du brauchst. Für unverlangte Mails gelten
  je nach Land eigene Regeln.
- Code: MIT-Lizenz, siehe `LICENSE`. Fremde Bestandteile stehen in `THIRD_PARTY.md`.
