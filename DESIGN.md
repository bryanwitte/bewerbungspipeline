# Design-Leitfaden

So ist die Oberfläche der Lebenslauf-Pipeline gebaut, zum Nachbauen für eigene Seiten. Alles hier ist aus dem echten
Code gezogen (`web/src/index.css`, `web/src/components/`), die Werte stimmen also. Die Datei taugt auch direkt als
Anweisung für Claude Code: Datei in das eigene Projekt legen und sagen „Bau die Seite nach DESIGN.md“.

## 1. Haltung

Das Ziel war eine Oberfläche ohne den typischen KI-Look. Die Anstöße kamen aus dem Video „UI Libraries for Claude Code
(Ban the AI Look)“, das Vorbild für Flow und Optik ist die Website von o11.ai.

- Wenig Text. Keine Erklärabsätze unter Überschriften, keine Hilfetexte, die man nach dem ersten Mal nie wieder liest.
  Die Oberfläche soll sich selbst erklären. Wenn etwas erklärt werden muss, ist meist das Layout falsch.
- Ein klarer nächster Schritt pro Seite. Genau ein Hauptknopf (schwarz oder grün), alles andere ist leiser.
- Die Startseite ist ein kleines Dashboard: das Wichtigste auf einen Blick, alles Weitere einen Klick entfernt, nicht
  überladen. Kästen zeigen höchstens fünf Zeilen, der Rest kommt auf Klick.
- Bold statt verspielt: kräftige, serifenlose Schrift, große Titel, viel Weißraum, keine Verläufe, keine Glas-Effekte,
  keine Emojis als Deko, keine bunten Icons.
- Farbe trägt Bedeutung, nicht Stimmung. Grau für alles Neutrale, Grün nur für „läuft, erledigt, dran“, Gelb für
  „Achtung“, Rot für Fehler und Absagen.

## 2. Technik

| Teil | Wahl |
| --- | --- |
| Gerüst | Vite + React 19 + TypeScript |
| CSS | Tailwind CSS 4 (Konfiguration per CSS-Variablen in `index.css`, kein `tailwind.config`) |
| Komponenten | shadcn/ui auf Radix (`npx shadcn@latest init`, dann `npx shadcn@latest add button input select …`) |
| Icons | lucide-react, Strichstärke 2 bis 2.2, Größe 16 bis 20 px |
| Schrift | Inter Variable über `@fontsource-variable/inter` (nur die Latin-Datei einbinden) |
| Toasts | sonner, unten mittig, höchstens 4 sichtbar |
| Befehlsmenü | cmdk (⌘K), springt zu jeder Seite und jedem Eintrag |
| Zahlen | `@number-flow/react` für Zahlen, die sich ändern (zählt sanft hoch) |
| Diagramme | eigenes SVG, für Sankey das Layout aus `d3-sankey` |

Start für ein neues Projekt:

```bash
npm create vite@latest meine-seite -- --template react-ts
cd meine-seite
npm install tailwindcss @tailwindcss/vite @fontsource-variable/inter lucide-react sonner cmdk @number-flow/react
npx shadcn@latest init
npx shadcn@latest add button input textarea select switch checkbox dialog dropdown-menu tooltip tabs sheet command
```

Achtung beim shadcn-Stil: Wir hatten zuerst ein „Editorial“-Preset (`radix-sera`). Dessen Eingabefelder haben nur eine
Linie unten und keinen Innenabstand, und der Schalter hat einen eckigen Knopf in einer runden Spur. Das sah schlecht
aus und musste von Hand zurückgebaut werden. Für einen neuen Start den Standardstil (`new-york`) nehmen und dann die
Werte unten setzen.

## 3. Farben

Alle Farben als OKLCH in `:root`. Der Grundton ist rein neutral (Chroma 0), nur die Signalfarben haben Farbe.

```css
:root {
  --background: oklch(0.981 0 0);   /* Seitenhintergrund, sehr helles Grau */
  --foreground: oklch(0.24 0 0);    /* Text, fast schwarz, nie reines Schwarz */
  --card: oklch(1 0 0);             /* weiße Karten auf grauem Grund */
  --popover: oklch(1 0 0);
  --primary: oklch(0.2 0 0);        /* schwarze Hauptknöpfe */
  --primary-foreground: oklch(0.985 0 0);
  --secondary: oklch(0.955 0 0);    /* graue Nebenknöpfe */
  --muted: oklch(0.955 0 0);        /* graue Kacheln ohne Rahmen */
  --muted-foreground: oklch(0.52 0 0); /* leiser Text */
  --accent: oklch(0.94 0 0);        /* Hover auf grauen Flächen */
  --border: oklch(0.915 0 0);
  --input: oklch(0.9 0 0);
  --ring: oklch(0.62 0.15 145);     /* Fokusring, grünlich */
  --destructive: oklch(0.56 0.19 27);

  --brand: oklch(0.67 0.19 143);    /* Grün: läuft, erledigt, Hauptaktion mit Wirkung */
  --brand-ink: oklch(0.5 0.14 145); /* Grün als Textfarbe (lesbar auf Weiß) */
  --brand-soft: oklch(0.95 0.05 145); /* grüner Hintergrund für Hinweise und Chips */
  --warn: oklch(0.62 0.14 65);
  --warn-soft: oklch(0.96 0.04 85);

  --radius: 0.625rem;               /* 10 px, Grundradius */
}
```

Eigene Farben in Tailwind 4 freischalten:

```css
@theme inline {
  --font-sans: 'Inter Variable', system-ui, sans-serif;
  --color-brand: var(--brand);
  --color-brand-ink: var(--brand-ink);
  --color-brand-soft: var(--brand-soft);
  --color-warn: var(--warn);
  --color-warn-soft: var(--warn-soft);
}
```

Regeln:

- Grün sparsam. Pro Bildschirm höchstens ein grüner Knopf. Grün als Text immer `brand-ink`, nie `brand` (zu hell).
- Status immer mit Wort, nie nur Farbe: „läuft“ mit grünem Punkt, nicht nur der Punkt.
- Weichtöne (`brand-soft`, `warn-soft`) für Flächen, kräftige Töne für kleine Elemente (Punkte, Zähler, Balken).
- Für eine eigene Marke nur `--brand*` tauschen. Der neutrale Rest bleibt.

## 4. Schrift

- Inter Variable für alles, auch Überschriften. Keine Serifen. Mono nur für echten Code oder YAML.
- Grundgröße 15 px (`html { font-size: 15px }`), geglättet, mit den Inter-Varianten `cv11` und `ss01`
  (einstöckiges a, ruhigere Ziffern).
- Überschriften `font-weight: 600`, Laufweite `-0.025em`.
- Größen, die wir benutzen:
  - Seitentitel: 2.4rem, semibold, `leading-none`. Daneben optional eine leise Zahl („Bewerbungen 38“).
  - Abschnittstitel: 15 px, semibold. Klein, aber fett, statt groß und dünn.
  - Kennzahlen: 2 bis 3.2rem, semibold, `tracking-tight`, `tabular-nums`.
  - Fließtext 15 px, Nebeninfos 14 px (`text-sm text-muted-foreground`), Mini-Labels 12 px.
- Zahlen in Tabellen und Kacheln immer `tabular-nums`, damit sie untereinander stehen.
- Bei `truncate` auf großen Titeln nicht `leading-none` nehmen, sonst werden Unterlängen (g, p, y) abgeschnitten.
  `leading-tight` plus etwas Abstand unten.

## 5. Flächen und Abstände

- Seite: zentriert, `max-w-4xl` für Lesestoff, `max-w-6xl` für Listen und Dashboards, `px-8`, oben `pt-28` (Platz für
  die schwebende Leiste), unten `pb-24`.
- Karte: weiß, `rounded-xl`, statt Rahmen ein 1-px-Ring als Schatten:
  `shadow-[0_0_0_1px_var(--border)]`. Hover darf einen weichen Schatten dazunehmen:
  `hover:shadow-[0_0_0_1px_var(--border),0_8px_24px_-14px_rgb(0_0_0/0.2)]`.
- Kachel: grau gefüllt (`bg-muted`), `rounded-xl`, `p-4` bis `p-5`, kein Rahmen. Klickbare Kacheln werden beim
  Hover etwas dunkler (`hover:bg-accent`) und zeigen einen kleinen Pfeil oben rechts.
- Wechsel zwischen weißen Karten und grauen Kacheln schafft Struktur, nicht Linien und Rahmen.
- Abstände: zwischen Abschnitten `mt-10` bis `mt-14`, in Listen `space-y-2`, in Karten `p-4` bis `p-5`.
- Radien: Knöpfe und Felder `rounded-lg` (10 px), Karten und Kacheln `rounded-xl` (14 px), Leiste `rounded-2xl`.

## 6. Bausteine

### Navigation

Eine schwebende Leiste oben in der Mitte, wie bei o11: weiße, leicht durchscheinende Pille
(`bg-card/90 backdrop-blur-md rounded-2xl p-1.5`, Ring plus weicher Schatten), darin nur Icons in 44-px-Feldern
(`size-11 rounded-xl`). Der Name kommt als Tooltip beim Drüberfahren. Aktiver Eintrag: graue Fläche (`bg-muted`) und
dunkles Icon, die anderen grau. Zähler als kleiner grüner Punkt mit Zahl oben rechts am Icon. Rechts nach einem
dünnen Trenner die Suche (⌘K). Keine Nummerierung der Schritte („1, 2, 3“ sah billig aus), keine Textlabels.

### Knöpfe

- Haupt: schwarz (`bg-primary`), weiße Schrift, `rounded-lg`, Höhe 36 bis 44 px.
- Aktion mit Wirkung (z. B. „23 abarbeiten“, „von Claude vorbereiten“): grün (`bg-brand text-white`), mit Icon.
- Neben: grau (`secondary`) oder `ghost`. Löschen nur als `ghost` mit roter Schrift oder im Menü.
- Seltene Aktionen hinter ein „⋯“-Menü, das erst beim Hover über der Zeile sichtbar wird
  (`opacity-0 group-hover:opacity-100`).
- Tastenkürzel direkt im Knopf zeigen: „Einreihen ⌘↵“.

### Felder

- Umrandet, weiß, `rounded-lg`, Innenabstand `px-3`, Höhe 40 px, Rahmen `border-input`, Fokus mit Rand in Ringfarbe
  und weichem Ring (`focus-visible:ring-3 ring-ring/15`).
- Auswahllisten genauso, Pfeil rechts, `gap-2`.
- In farbigen Flächen (z. B. Status-Auswahl in Grün) Rahmen weg, Innenabstand bleibt.
- Ein großes Eingabefeld darf randlos in einer Karte sitzen, die beim Fokus einen dunklen Ring bekommt
  (`focus-within:shadow-[0_0_0_2px_var(--foreground)]`), Knöpfe in der Fußzeile der Karte.

### Schalter

Rund: Spur `rounded-full`, 40 × 24 px, `p-0.5`, Knopf rund und weiß mit kleinem Schatten, 20 px, gleitet 16 px.
An = `bg-brand`, aus = `bg-input`. Nie ein eckiger Knopf in einer runden Spur.

### Segmentierte Umschalter

Statt Tabs mit Unterstrich: graue Pille (`bg-muted rounded-lg p-1`), aktives Segment weiß mit kleinem Schatten
(`bg-card shadow-sm rounded-md`). Zahl daneben leise (`opacity-50`). Für Filter, Unterreiter und Ansichten.

### Listenzeilen

Jede Zeile eine eigene weiße Karte mit `rounded-xl` und Ring, Raster mit festen Spalten:
Symbol (z. B. Firmenlogo, 32 px) · Titel fett mit leiser Unterzeile (`truncate` und `title`-Attribut für den vollen
Text) · Datum rechtsbündig · Status-Auswahl · „⋯“. Lange Namen in Seitenleisten lieber auf zwei Zeilen
(`line-clamp-2 leading-snug`) als hart abschneiden.

### Kennzahlen-Kacheln

Graue Kachel, oben kleiner leiser Titel, darunter die große Zahl (NumberFlow), darunter eine leise Zeile Kontext
(„36 insgesamt“). Vier nebeneinander, auf schmalen Bildschirmen zwei.

### Leer, Fehler, Laden

- Leer: graue, abgerundete Fläche mit einem kurzen Satz und höchstens einem Knopf. „Nichts zu tun. 23 Links warten in
  der Warteschlange.“ statt einer Illustration.
- Fehler: kurzer roter Text, kein Modal.
- Laden: nichts anzeigen statt Spinner, wenn es schnell geht. Lange Läufe als Toast mit Fortschrittszeile.

### Rückmeldung

- Jede Aktion bekommt einen Toast mit dem Ergebnis in Worten („Acme: Abgeschickt“).
- Rückgängig als Knopf im Toast statt Bestätigungsdialog. Dialoge nur für Dinge, die man nicht zurückholen kann.

## 7. Bedienung

- ⌘K öffnet ein Befehlsmenü: Seiten, Aktionen, Einträge, alles durchsuchbar.
- Tastenfolgen für Seiten („g h“ = Heute, „g b“ = Bewerbungen), nie in Eingabefeldern auslösen.
- Kurzbefehle im Feld: ⌘↵ schickt ab.
- Routen über den Hash (`#seite/id`), damit Links teilbar sind und Zurück funktioniert. Beim Seitenwechsel nach oben
  scrollen.
- Selten genutzte Seiten per `React.lazy` nachladen. Wenn ein alter Tab nach einem neuen Build Dateien nicht mehr
  findet, einmal neu laden statt eine weiße Seite zu zeigen.

## 8. Texte

- Kurz und konkret. Knöpfe sagen, was passiert: „23 abarbeiten“, „Mappe exportieren“, nicht „Weiter“ oder „OK“.
- Zahlen in den Text: „3 Schritte für dich“ statt „Du hast offene Aufgaben“.
- Keine KI-Floskeln, keine Gedankenstriche als Stilmittel, keine fett gesetzten Labels vor jedem Satz, keine
  Ausrufezeichen. Der Claude-Skill `humanizer` hilft beim Prüfen von Texten.
- Ein Platzhalter darf zeigen, was rein soll („Links zu Stellen einfügen, einer pro Zeile“), ein Absatz darüber nicht.

## 9. Diagramme

Nach dem Claude-Skill `dataviz`:

- Erst die Form wählen (Zahl, Balken, Verlauf, Fluss), dann erst Farben.
- Dünne Balken mit leicht gerundeten Enden, 2 px Abstand zwischen Flächen, dezente Achsen, kein Gitternetz.
- Jeder Balken und Knoten hat einen Tooltip mit dem genauen Wert.
- Beschriftung direkt an den Daten statt Legende, wo es passt. Text immer in Textfarben, nie in der Serienfarbe.
- Zustandsfarben (grün, gelb, rot) nur für Zustände, nicht als „Serie 4“.
- Sankey für „wohin gehen die Dinge“: Knoten als schmale Balken, Verbindungen in der Farbe des Ziels mit niedriger
  Deckkraft, Name und Zahl rechts neben dem Knoten.

## 10. Prüfen, bevor man fertig ist

- Im Browser ansehen, nicht nur den Build. Breite 1440 und schmal testen.
- Text, der nicht passt, findet dieses Skript in der Browser-Konsole:

  ```js
  [...document.querySelectorAll("body *")].filter(el => {
    const cs = getComputedStyle(el)
    return el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0
      && !["auto", "scroll"].includes(cs.overflowX) && !el.matches(".truncate, .line-clamp-2")
  }).map(el => [el, el.textContent.trim().slice(0, 50)])
  ```

- Scrollbare Seitenleisten brauchen Platz für die Scrollleiste (`pr-3` und `scrollbar-gutter: stable`), sonst liegt
  sie über Einträgen und Knöpfen.
- Hilfreiche Claude-Skills: `dataviz` (Diagramme), `humanizer` (Texte), `ux-audit` (Bewertung nach Screenshots).

## 11. Was wir verworfen haben

- Serifenschrift und Papierton (zu „Zeitung“, zu leise für ein Werkzeug).
- Nummerierte Schritte in der Navigation.
- Eine eigene Seite zum Bewerten einzelner Einträge, als Quantität wichtiger wurde als Auswahl.
- Felder nur mit Unterstrich, eckige Schalterknöpfe, Erklärabsätze unter jedem Titel.
