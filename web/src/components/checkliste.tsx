import { useState } from "react"
import { Check, ChevronDown, ChevronRight } from "lucide-react"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { gehe } from "@/lib/router"
import type { Einrichtung } from "@/lib/typen"
import { cn } from "@/lib/utils"

const PUNKTE: Record<Einrichtung["punkte"][number]["id"], { text: string; ziel?: string }> = {
  ki: { text: "KI verbinden", ziel: "verbrauch" },
  pdf: { text: "Word oder LibreOffice installieren" },
  person: { text: "Profil ausfüllen", ziel: "daten" },
  stationen: { text: "Von deinem Weg erzählen", ziel: "daten/fehlt" },
  motivation: { text: "Sagen, was dich antreibt", ziel: "daten/motivation" },
  suchprofil: { text: "Sagen, was du suchst", ziel: "daten/suche" },
  rundgang: { text: "Rundgang machen", ziel: "heute/rundgang" },
}

/** Schwebende Liste unten rechts. Bleibt, bis alles abgehakt ist, sperrt aber nichts. Auf Heute offen, sonst eingeklappt. */
export function Checkliste({ ansicht }: { ansicht: string }) {
  const e = useDaten<Einrichtung>("/api/einrichtung")
  useBeiAenderung(e.neu)
  const [wahl, setWahl] = useState<{ ansicht: string; auf: boolean } | null>(null)
  if (!e.daten || e.daten.fertig) return null
  const { punkte } = e.daten
  const fertig = punkte.filter((p) => p.erledigt).length
  const auf = wahl?.ansicht === ansicht ? wahl.auf : ansicht === "heute"
  const naechster = punkte.find((p) => !p.erledigt)?.id
  return (
    <aside aria-label="Erste Schritte" className={cn("fixed right-4 bottom-4 z-30 overflow-hidden rounded-2xl bg-card shadow-[0_0_0_1px_var(--border),0_12px_32px_-12px_rgb(0_0_0/0.25)] md:right-6 md:bottom-6", auf && "w-76 max-w-[calc(100vw-2rem)]")}>
      <button type="button" aria-expanded={auf} onClick={() => setWahl({ ansicht, auf: !auf })} className="flex w-full items-center gap-3 px-4 py-3 text-left outline-none focus-visible:bg-muted">
        <Ring anteil={fertig / punkte.length} />
        <span className="flex-1 font-semibold">Erste Schritte</span>
        <span className="text-sm text-muted-foreground tabular-nums">{fertig} von {punkte.length}</span>
        <ChevronDown className={cn("size-4 text-muted-foreground transition-transform", !auf && "rotate-180")} />
      </button>
      {auf && (
        <ol className="px-2 pb-2">
          {punkte.map((p) => {
            const { text, ziel } = PUNKTE[p.id]
            const inhalt = (
              <>
                <span className={cn("flex size-5 shrink-0 items-center justify-center rounded-full", p.erledigt ? "bg-brand text-white" : "shadow-[inset_0_0_0_2px_var(--input)]")}>
                  {p.erledigt && <Check className="size-3" strokeWidth={3.5} />}
                </span>
                <span className={cn("flex-1", p.erledigt && "text-muted-foreground")}>{text}</span>
                {ziel && <ChevronRight className="size-4 text-muted-foreground opacity-0 transition-opacity group-hover:opacity-100" />}
              </>
            )
            const klasse = cn("group flex w-full items-center gap-3 rounded-lg px-2 py-2 text-left text-[15px]", p.id === naechster && "bg-muted font-medium")
            return <li key={p.id}>{ziel ? <button type="button" className={cn(klasse, "hover:bg-muted")} onClick={() => gehe(ziel)}>{inhalt}</button> : <div className={klasse}>{inhalt}</div>}</li>
          })}
        </ol>
      )}
    </aside>
  )
}

function Ring({ anteil }: { anteil: number }) {
  const u = 2 * Math.PI * 8
  return (
    <svg viewBox="0 0 20 20" className="size-5 -rotate-90" aria-hidden>
      <circle cx="10" cy="10" r="8" fill="none" strokeWidth="3" className="stroke-muted" />
      <circle cx="10" cy="10" r="8" fill="none" strokeWidth="3" strokeLinecap="round" strokeDasharray={`${u * anteil} ${u}`} className="stroke-brand transition-all duration-500" />
    </svg>
  )
}
