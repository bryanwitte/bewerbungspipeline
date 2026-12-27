import { ErsterHinweis } from "./erster-hinweis"

/** Grüner Kasten mit dem Ergebnis eines Interviews. Beim ersten Mal mit Hinweis, dass erst der Knopf es speichert. */
export function VorschlagKasten({ titel, knopf, aktionen, children }: { titel: string; knopf: string; aktionen: React.ReactNode; children: React.ReactNode }) {
  return (
    <div id="vorschlag" className="scroll-mt-28">
      <ErsterHinweis id="vorschlag" titel="Noch nicht gespeichert" text={`Das hat Claude aus deinem Interview gemacht. Prüf es kurz. Erst mit „${knopf}“ kommt es in deine Daten und in deine Bewerbungen.`}>
        <div className="space-y-3 rounded-xl bg-brand-soft p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-lg font-semibold">{titel}</h3>
            <div className="flex gap-2">{aktionen}</div>
          </div>
          {children}
        </div>
      </ErsterHinweis>
    </div>
  )
}
