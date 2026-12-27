# Neue Oberfläche (React)

Quelle der Oberfläche unter `/app/`. Gebaut wird nach `cvpipe/static/app/`, das Build liegt im Repo. Wer das Tool nur
benutzt, braucht kein Node; nur wer hier etwas ändert.

```bash
cd web
npm install          # einmalig
npm run dev          # http://localhost:5173/app/ mit Live-Neuladen, API geht an den laufenden Server auf 8765
npm run build        # nach Änderungen: Typprüfung und Build nach cvpipe/static/app
```

Aufbau:

- Komponenten: shadcn/ui auf Radix (`src/components/ui`, per `npx shadcn@latest add …` ergänzen), Toasts mit Sonner,
  Befehlsmenü (⌘K) mit cmdk, animierte Zahlen mit NumberFlow.
- Gestaltung: `src/index.css`. Neutrales Grau, weiße Karten, Inter, schwarze Hauptknöpfe, Radius 0,625 rem, Grün
  (`brand`) für „dran“, „läuft“ und „erledigt“. Vorbild war der Ablauf von o11.ai: wenig Text, ein klarer nächster Schritt.
- Rahmen: `src/components/kopf.tsx` (schwebende Icon-Leiste wie bei o11, Name beim Drüberfahren) und
  `src/components/seite.tsx` (Seite, Abschnitt, Leer, Unterreiter der Einstellungen).
- Felder (`components/ui/input`, `textarea`, `select`) sind umrandete Kästen mit Innenabstand, nicht mehr nur eine Linie.
- Ansichten: `src/views`. Heute (Dashboard), Bewerbungen mit Warteschlange (`warteschlange.tsx`) und Sperrliste,
  Bewerbung (Vorschau, Anmerkungen, Mappe), Kontakte, Daten (`views/daten/`), Statistik, Einstellungen mit Profil und
  Verbrauch. Stellensuche und Sichten liegen ausgeschaltet in `views/suche/`, eingebunden sind sie nicht.
- Statistik: Sankey in `views/statistik-sankey.tsx` (Layout mit d3-sankey, eigenes SVG in den Farbtokens, Hover zeigt
  den Fluss), Firmenlogos über `components/firmenlogo.tsx` (`/api/bewerbungen/<id>/logo`, sonst Anfangsbuchstabe).
- Routen über den Hash (`#heute`, `#liste`, `#b/<id>`, `#daten/<station>`). `/` leitet auf `/app/` um und behält das
  Ziel, alte Links wie `/#b/<id>` funktionieren also weiter; `#finden`, `#sichten` und `#warteschlange` führen zu
  `#liste`. Die alte Oberfläche liegt noch unter `/klassisch`.
