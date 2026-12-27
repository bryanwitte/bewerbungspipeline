---
name: absage-antwort
description: Schreibt eine kurze Antwort auf die Absage einer Firma, passend zur jeweiligen Bewerbung in der Pipeline. Dankt für die Rückmeldung, bittet um kurzes Feedback und fragt nach anderen passenden Stellen. Verwenden, wenn der Nutzer eine Absage einfügt oder sagt, dass eine Firma abgesagt hat, und darauf antworten will, auch bei "Absage von X", "Antwort auf Absage" oder "nach Feedback fragen".
---

# Antwort auf eine Absage

Ergebnis ist ein fertiger Text zum Kopieren. Nichts verschicken und in der Pipeline nichts ändern.

## 1. Bewerbung finden

Die Firma steht in der Absage (Text, Signatur, Absenderadresse). Suche den Ordner ohne Rücksicht auf Groß- und
Kleinschreibung: `ls bewerbungen | grep -i <firma>`. Kein Treffer: in `bewerbungen/*/meta.json` nach `firma` suchen,
der Firmenname kann dort anders geschrieben sein.

- Mehrere Treffer: über die Rolle in der Absage und den Status `abgeschickt` zuordnen. Bleibt es unklar, kurz nachfragen.
- Kein Treffer: Antwort nur aus der Absage schreiben und sagen, dass die Bewerbung nicht in der Pipeline liegt.

## 2. Grob ansehen

Es reicht ein Überblick, keine volle Analyse:

- `meta.json`: Rolle, Sprache, `status_verlauf` (wann abgeschickt, gab es ein Gespräch?), `lead` und Kontakte
- `stelle.txt`: Aufgaben, Anforderungen, Bewerbungsablauf, andere Bereiche der Firma
- der verschickte Lebenslauf (`datei` in `meta.json`, als PDF im Ordner), dazu Anschreiben oder Mail, falls vorhanden
- `daten/regeln_anschreiben.md`: Regeln des Nutzers zu Ton und Inhalt

Daraus zwei Dinge festhalten:

1. **Wie weit kam die Bewerbung?** Nur Unterlagen, Gespräch oder Case. Danach richtet sich die Feedback-Frage.
2. **Wo könnte es sonst passen?** Ein oder zwei Bereiche der Firma, die ein Beleg aus dem Lebenslauf stützt.

## 3. Antwort schreiben

Sprache und Anrede wie in der Absage: Wer duzt, wird geduzt, auf "Dear Max" von einem Startup passt "Hi Max".
Ist kein Name genannt, das Team anschreiben. Länge etwa 60 bis 110 Wörter, in dieser Reihenfolge:

1. Danke für die Rückmeldung, ein Satz. Nach einem Gespräch auch für die Zeit danken.
2. Bitte um Feedback als leicht zu beantwortende Frage. Einfach "zu meiner Bewerbung" bzw. "on my application"
   schreiben, ohne Stellentitel, den kennt die Firma aus dem Mailverlauf. Nach reiner Unterlagenprüfung: was in der
   Bewerbung gefehlt hat. Nach Gespräch oder Case: was dort den Ausschlag gegeben hat. Ein Satz als Antwort genügt.
3. Zurückhaltend sagen, dass der Nutzer auch für andere Stellen offen ist, falls sich etwas Passendes ergibt. Dazu genau ein
   konkreter Beleg aus dem Lebenslauf und der Bereich, zu dem der Beleg passt.
4. Kurzer Gruß mit Namen.

Regeln:

- Nur Fakten aus Lebenslauf, Anschreiben oder `daten/`. Keine Begeisterung oder Beweggründe erfinden.
- Die Entscheidung nicht anfechten, nicht um eine zweite Chance bitten, keine Enttäuschung ausbreiten.
- Eigene Lücken nicht selbst aufzählen.
- Bescheiden und höflich bleiben, nicht fordernd. Nie so klingen, als hätte die Firma schon einen Platz im Kopf.
  Nicht: "Falls ihr schon jetzt an einen anderen Platz denkt, meldet euch jederzeit." Besser: "Falls sich irgendwann
  etwas ergibt, das zu mir passen könnte, würde ich mich freuen, von euch zu hören."
- Keine Gedankenstriche, keine Floskeln wie "I truly appreciate the opportunity", kein Nacherzählen des Lebenslaufs.
- Schließt die Absage Feedback ausdrücklich aus, die Bitte weglassen. Verweist sie auf andere Stellen oder einen
  Talentpool, darauf eingehen.
- Kommt sie von einer noreply-Adresse, darauf hinweisen und einen Kontakt aus der Bewerbung vorschlagen, falls es einen gibt.

## 4. Ausgabe

- Den Text in einem Codeblock, ohne Betreff, weil er als Antwort in denselben Mailverlauf geht.
- Darunter in ein bis drei Sätzen, was an der Bewerbung auffällt und den Ausschlag gegeben haben könnte, klar als
  Vermutung. Ist nichts erkennbar, weglassen.
- Steht der Status nicht auf `abgelehnt`, daran erinnern, ihn in der App umzustellen, damit die Statistik stimmt.
