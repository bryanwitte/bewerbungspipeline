import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { datum } from "@/lib/format"
import { cn } from "@/lib/utils"

// Ein Farbton (Grün-Tinte) für Mengen, Text in Textfarben, feines Raster. Hover zeigt den genauen Wert.

export type Tag = { datum: string; abgeschickt: number; erstellt: number; antworten: number; summe: number }

/** Säulen je Tag: abgeschickte Bewerbungen. Achse mit wenigen Marken, Datum nur an jeder n-ten Säule. */
export function Saeulen({ tage }: { tage: Tag[] }) {
  if (!tage.length) return null
  const max = Math.max(1, ...tage.map((t) => t.abgeschickt))
  const marken = max <= 4 ? Array.from({ length: max + 1 }, (_, i) => i) : [0, Math.round(max / 2), max]
  const jeLabel = Math.ceil(tage.length / 8)
  return (
    <div className="pl-7">
      <div>
        <div className="relative flex h-44 items-end gap-[2px] border-b border-foreground/60">
          {marken.map((m) => (
            <span key={`a${m}`} className="absolute -left-7 w-5 translate-y-1/2 text-right text-[10px] text-muted-foreground" style={{ bottom: `${(m / max) * 100}%` }}>
              {m}
            </span>
          ))}
          {marken.slice(1).map((m) => (
            <span key={m} className="pointer-events-none absolute inset-x-0 border-t border-dashed border-border" style={{ bottom: `${(m / max) * 100}%` }} />
          ))}
          {tage.map((t) => (
            <Tooltip key={t.datum}>
              <TooltipTrigger asChild>
                <div className="group relative flex h-full flex-1 items-end">
                  <div
                    className={cn("w-full rounded-t-[4px] bg-brand-ink transition-opacity group-hover:opacity-80", !t.abgeschickt && "bg-transparent")}
                    style={{ height: `${(t.abgeschickt / max) * 100}%` }}
                  />
                </div>
              </TooltipTrigger>
              <TooltipContent>
                {datum(t.datum)}: {t.abgeschickt} abgeschickt
                {t.erstellt ? `, ${t.erstellt} erstellt` : ""}
                {t.antworten ? `, ${t.antworten} Rückmeldung${t.antworten > 1 ? "en" : ""}` : ""}
              </TooltipContent>
            </Tooltip>
          ))}
        </div>
        <div className="mt-1.5 flex gap-[2px] text-[10px] text-muted-foreground">
          {tage.map((t, i) => (
            <span key={t.datum} className="flex-1 overflow-visible text-center whitespace-nowrap">
              {i % jeLabel === 0 ? datum(t.datum) : ""}
            </span>
          ))}
        </div>
      </div>
    </div>
  )
}

/** Wochentag × Tageszeit, ein Farbton von hell nach dunkel, Zahl in der Zelle. */
export function Waerme({ zeilen, spalten, werte }: { zeilen: string[]; spalten: string[]; werte: number[][] }) {
  const max = Math.max(1, ...werte.flat())
  return (
    <table className="w-full border-separate border-spacing-[2px] text-[11px]">
      <thead>
        <tr>
          <th />
          {spalten.map((s) => (
            <th key={s} className="pb-1 font-normal text-muted-foreground">
              {s}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {zeilen.map((z, i) => (
          <tr key={z}>
            <th className="pr-2 text-left font-normal text-muted-foreground">{z}</th>
            {werte[i].map((v, j) => (
              <td
                key={j}
                title={`${z}, ${spalten[j]}: ${v} abgeschickt`}
                className={cn("h-7 rounded-[3px] text-center", v / max > 0.55 ? "text-white" : "text-foreground")}
                style={{ background: v ? `color-mix(in oklch, var(--brand-ink) ${15 + (85 * v) / max}%, var(--card))` : "var(--muted)" }}
              >
                {v || ""}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
