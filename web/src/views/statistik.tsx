import { useState } from "react"
import NumberFlow from "@number-flow/react"
import { Abschnitt, Fehler, Leer, Seite } from "@/components/seite"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { datum, prozent } from "@/lib/format"
import { cn } from "@/lib/utils"
import { Saeulen, Waerme, type Tag } from "./statistik-diagramme"
import { Sankey, type Fluss } from "./statistik-sankey"

type Dim = { name: string; anzahl: number; antworten: number; gespraeche: number; antwortquote: number }
type Daten = {
  stand: string
  kennzahlen: Record<string, number> & { tage_bis_antwort: number | null }
  tage: Tag[]
  heatmap: { zeilen: string[]; spalten: string[]; werte: number[][] }
  aufschluesselung: Record<string, Dim[]>
  fakten: { serie: { laengste: number; aktuell: number }; rekordtag?: { datum: string; anzahl: number }; lieblingsfirmen: { firma: string; anzahl: number }[]; mit_anschreiben: number; erste?: string }
  suche: Record<string, number>
  ki: { aufrufe: number; tokens: number; minuten: number; tokens_pro_bewerbung: number }
  sankey?: { links: Fluss[] }
}

const ZEITRAUM = [[30, "30 Tage"], [90, "90 Tage"], [0, "alles"]] as const

export function Statistik() {
  const s = useDaten<Daten>("/api/statistik")
  useBeiAenderung(s.neu)
  const [zeitraum, setZeitraum] = useState<number>(30)
  const [dim, setDim] = useState("")
  if (s.fehler) return <Seite titel="Statistik"><Fehler>{s.fehler}</Fehler></Seite>
  if (!s.daten) return <Seite titel="Statistik"><Leer>wird berechnet …</Leer></Seite>
  const d = s.daten, k = d.kennzahlen
  if (!k.erstellt) return <Seite titel="Statistik"><Leer>Noch keine Bewerbungen. Sobald welche abgeschickt sind, steht hier, wie es läuft.</Leer></Seite>
  const dimension = dim || Object.keys(d.aufschluesselung)[0]
  const tage = zeitraum ? d.tage.slice(-zeitraum) : d.tage

  return (
    <Seite breit titel="Statistik">
      <div className="mb-4 grid grid-cols-4 border-y divide-x">
        <Gross wert={k.abgeschickt} titel="abgeschickt" unter={k.entwuerfe ? `${k.entwuerfe} noch Entwurf` : `${k.erstellt} erstellt`} />
        <Gross wert={k.antwortquote} prozent titel="antworten" unter={`${k.antworten} Rückmeldungen`} />
        <Gross wert={k.gespraechsquote} prozent titel="zum Gespräch" unter={`${k.gespraeche} Gespräche`} gruen />
        <Gross wert={k.offen} titel="noch offen" unter={k.keine_antwort ? `${k.keine_antwort} seit 30 Tagen still` : "warten auf Antwort"} />
      </div>
      <p className="mb-12 text-xs text-muted-foreground">
        Absagen {prozent(k.absagequote)} · Angebote {k.angebote} · Median bis zur Antwort {k.tage_bis_antwort == null ? "–" : `${String(k.tage_bis_antwort).replace(".", ",")} Tage`}
      </p>

      <Abschnitt titel="Wohin die Bewerbungen gehen" aktionen={<Legende />}>
        <div className="pt-5">
          <Sankey links={d.sankey?.links ?? []} />
        </div>
      </Abschnitt>

      <Abschnitt titel="Abgeschickt pro Tag" aktionen={<Umschalter werte={ZEITRAUM.map(([v, l]) => [v, l])} aktiv={zeitraum} setzen={setZeitraum} />}>
        <div className="pt-5">
          <Saeulen tage={tage} />
        </div>
      </Abschnitt>

      <div className="mt-12 grid grid-cols-2 gap-14">
        <Abschnitt titel="Wann du abschickst" className="mt-0">
          <div className="pt-4">
            <Waerme {...d.heatmap} />
          </div>
        </Abschnitt>
        <Abschnitt titel="Nebenbei bemerkt" className="mt-0">
          <Fakten d={d} />
        </Abschnitt>
      </div>

      <Abschnitt titel="Wo es klappt" aktionen={<Umschalter werte={Object.keys(d.aufschluesselung).map((n) => [n, n])} aktiv={dimension} setzen={setDim} />}>
        <table className="mt-2 w-full text-[15px]">
          <thead className="text-xs text-muted-foreground">
            <tr className="border-b">
              <th className="py-2 text-left font-normal" />
              <th className="py-2 text-right font-normal">abgeschickt</th>
              <th className="py-2 text-right font-normal">Rückmeldung</th>
              <th className="py-2 text-right font-normal">Gespräch</th>
              <th className="py-2 text-right font-normal">Quote</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {(d.aufschluesselung[dimension] ?? []).map((z) => (
              <tr key={z.name}>
                <td className="py-2">{z.name}</td>
                <td className="py-2 text-right text-sm tabular-nums">{z.anzahl}</td>
                <td className="py-2 text-right text-sm tabular-nums">{z.antworten}</td>
                <td className="py-2 text-right text-sm tabular-nums">{z.gespraeche}</td>
                <td className={cn("py-2 text-right text-sm tabular-nums", z.antwortquote >= 0.2 && "text-brand-ink")}>{prozent(z.antwortquote)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Abschnitt>

      <Abschnitt titel="Stellensuche und KI">
        <dl className="mt-3 grid grid-cols-4 gap-y-4 text-[15px]">
          <Wert titel="gefunden" wert={d.suche.gefunden} />
          <Wert titel="gemerkt" wert={d.suche.gemerkt} />
          <Wert titel="Kontakte" wert={d.suche.kontakte} />
          <Wert titel="angeschrieben" wert={d.suche.kontakte_angeschrieben} />
          <Wert titel="KI-Aufrufe" wert={d.ki.aufrufe} />
          <Wert titel="Minuten Rechenzeit" wert={d.ki.minuten} />
          <Wert titel="Mio. Tokens" wert={Math.round(d.ki.tokens / 100_000) / 10} />
          <Wert titel="Tokens je Bewerbung" wert={Math.round(d.ki.tokens_pro_bewerbung / 1000)} nach="k" />
        </dl>
      </Abschnitt>
    </Seite>
  )
}

function Gross({ wert, titel, unter, prozent: p = false, gruen = false }: { wert: number; titel: string; unter: string; prozent?: boolean; gruen?: boolean }) {
  return (
    <div className="px-6 py-6 first:pl-0">
      <NumberFlow
        value={wert}
        format={p ? { style: "percent", maximumFractionDigits: 0 } : undefined}
        locales="de-DE"
        className={cn("text-[3.2rem] leading-none font-semibold tracking-tight tabular-nums", gruen && "text-brand-ink")}
      />
      <div className="mt-2 text-[15px]">{titel}</div>
      <div className="text-sm text-muted-foreground">{unter}</div>
    </div>
  )
}

function Wert({ titel, wert, nach = "" }: { titel: string; wert: number; nach?: string }) {
  return (
    <div>
      <dd className="text-2xl font-semibold tabular-nums">
        <NumberFlow value={wert} locales="de-DE" suffix={nach} />
      </dd>
      <dt className="text-sm text-muted-foreground">{titel}</dt>
    </div>
  )
}

function Umschalter<T extends string | number>({ werte, aktiv, setzen }: { werte: (readonly [T, string])[]; aktiv: T; setzen: (v: T) => void }) {
  return (
    <div className="flex gap-3 text-sm">
      {werte.map(([v, l]) => (
        <button key={String(v)} onClick={() => setzen(v)} className={cn("transition-colors", v === aktiv ? "text-foreground underline underline-offset-4" : "text-muted-foreground hover:text-foreground")}>
          {l}
        </button>
      ))}
    </div>
  )
}

function Fakten({ d }: { d: Daten }) {
  const f = d.fakten
  const tag = d.heatmap.werte.map((r) => r.reduce((a, b) => a + b, 0))
  const lieblingstag = tag.indexOf(Math.max(...tag))
  const zeilen: [string, string][] = []
  if (f.rekordtag) zeilen.push(["Rekordtag", `${f.rekordtag.anzahl} Bewerbungen am ${datum(f.rekordtag.datum)}`])
  zeilen.push(["Serie", `${f.serie.aktuell} ${f.serie.aktuell === 1 ? "Tag" : "Tage"} in Folge, Bestwert ${f.serie.laengste}`])
  if (Math.max(...tag)) zeilen.push(["Lieblingstag", `${["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][lieblingstag]}, ${tag[lieblingstag]} abgeschickt`])
  if (f.lieblingsfirmen.length) zeilen.push(["Öfter beworben", f.lieblingsfirmen.map((x) => `${x.firma} (${x.anzahl}×)`).join(", ")])
  zeilen.push(["Mit Anschreiben", `${f.mit_anschreiben} von ${d.kennzahlen.erstellt}`])
  return (
    <dl className="divide-y text-[15px]">
      {zeilen.map(([t, w]) => (
        <div key={t} className="grid grid-cols-[9rem_1fr] gap-3 py-2.5">
          <dt className="text-muted-foreground">{t}</dt>
          <dd>{w}</dd>
        </div>
      ))}
    </dl>
  )
}

const LEGENDE = [
  ["var(--brand-ink)", "läuft"],
  ["var(--warn)", "in Prüfung"],
  ["var(--destructive)", "Absage"],
  ["oklch(0.72 0 0)", "ruht"],
] as const

function Legende() {
  return (
    <div className="flex items-center gap-4 text-xs text-muted-foreground">
      {LEGENDE.map(([f, t]) => (
        <span key={t} className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-[3px]" style={{ background: f }} />
          {t}
        </span>
      ))}
    </div>
  )
}
