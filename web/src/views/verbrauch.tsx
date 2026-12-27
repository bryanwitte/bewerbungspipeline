import { Abschnitt, Fehler, EinstellungsReiter, Seite } from "@/components/seite"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { cn } from "@/lib/utils"

type Zeile = { anbieter?: string; schritt: string; modell: string; aufrufe: number; neu: number; cache: number; aus: number }
type Aufruf = { anbieter?: string; zeit: string; schritt: string; modell: string; neu?: number; cache?: number; aus?: number; sek?: number }
type Nutzung = { summen: Zeile[]; letzte?: Aufruf[]; modelle: Record<string, string> }

const k = (n: number) => (n >= 1000 ? (n / 1000).toFixed(1) + "k" : String(n))
const anbieter = (name?: string) => name === "codex" ? "Codex" : "Claude"

/** Tokens je Arbeitsschritt der letzten 7 Tage. */
export function Verbrauch() {
  const n = useDaten<Nutzung>("/api/nutzung?tage=7")
  useBeiAenderung(n.neu)
  const d = n.daten
  const summe = (f: keyof Zeile) => (d?.summen ?? []).reduce((a, x) => a + (x[f] as number), 0)
  return (
    <Seite titel="Einstellungen">
      <EinstellungsReiter aktiv="verbrauch" />
      <h2 className="mb-4 text-lg font-semibold">KI-Verbrauch der letzten 7 Tage</h2>
      {n.fehler && <Fehler>{n.fehler}</Fehler>}
      {d && (
        <>
          <div className="mb-10 grid grid-cols-4 gap-2">
            {[
              ["Aufrufe", String(summe("aufrufe"))],
              ["Eingabe neu", k(summe("neu"))],
              ["aus Cache", k(summe("cache"))],
              ["Ausgabe", k(summe("aus"))],
            ].map(([t, w]) => (
              <div key={t} className="rounded-xl bg-muted p-4">
                <div className="text-2xl font-semibold tabular-nums">{w}</div>
                <div className="text-sm text-muted-foreground">{t}</div>
              </div>
            ))}
          </div>
          <Abschnitt titel="Je Schritt">
            <Tabelle kopf={["Schritt", "Modell", "Aufrufe", "Neu", "Cache", "Aus", "Ø neu"]} zeilen={d.summen.map((x) => [x.schritt, <Modell m={`${anbieter(x.anbieter)} · ${x.modell}`} />, x.aufrufe, k(x.neu), k(x.cache), k(x.aus), k(Math.round(x.neu / x.aufrufe))])} />
          </Abschnitt>
          <Abschnitt titel="Einzelne Aufrufe">
            <Tabelle
              kopf={["Zeit", "Schritt", "Modell", "Neu", "Cache", "Aus", "Dauer"]}
              zeilen={(d.letzte ?? []).map((x) => [(x.zeit || "").replace("T", " ").slice(5, 16), x.schritt, <Modell m={`${anbieter(x.anbieter)} · ${x.modell}`} />, k(x.neu ?? 0), k(x.cache ?? 0), k(x.aus ?? 0), x.sek ? `${Math.round(x.sek)} s` : ""])}
            />
          </Abschnitt>
          <Abschnitt titel="Claude-Modelle je Aufgabe" aktionen={<span className="text-sm text-muted-foreground">config.yaml → modelle</span>}>
            <div className="flex flex-wrap gap-2">
              {Object.entries(d.modelle).map(([r, m]) => (
                <span key={r} className="rounded-md bg-muted px-2 py-1 text-sm">
                  {r}: <Modell m={m} />
                </span>
              ))}
            </div>
          </Abschnitt>
        </>
      )}
    </Seite>
  )
}

const Modell = ({ m }: { m: string }) => <span className={cn("font-medium", /opus/.test(m) && "text-warn")}>{m}</span>

function Tabelle({ kopf, zeilen }: { kopf: string[]; zeilen: React.ReactNode[][] }) {
  return (
    <div className="overflow-hidden rounded-xl shadow-[0_0_0_1px_var(--border)]">
      <table className="w-full text-sm">
        <thead className="bg-muted text-left text-muted-foreground">
          <tr>
            {kopf.map((h, i) => (
              <th key={h} className={cn("px-3 py-2 font-medium", i > 1 && "text-right")}>
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {zeilen.map((z, i) => (
            <tr key={i} className="border-t bg-card">
              {z.map((c, j) => (
                <td key={j} className={cn("px-3 py-2", j > 1 && "text-right tabular-nums")}>
                  {c}
                </td>
              ))}
            </tr>
          ))}
          {!zeilen.length && (
            <tr className="bg-card">
              <td colSpan={kopf.length} className="px-3 py-4 text-muted-foreground">
                Noch keine Daten.
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  )
}
