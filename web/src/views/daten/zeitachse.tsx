import { ArrowRight, Check } from "lucide-react"
import type { Einrichtung } from "@/lib/typen"
import { cn } from "@/lib/utils"

export type Abschnitt = "stationen" | "motivation" | "suchprofil"

/** Drei Interviews auf einer Zeitachse: der Weg bis heute, der Antrieb, das Ziel. Groß im Profil, schmal über jedem Interview. */
export function Zeitachse({ stand, gross = false, aktiv }: { stand: Einrichtung; gross?: boolean; aktiv?: Abschnitt }) {
  const da = (id: Abschnitt) => !!stand.punkte.find((p) => p.id === id)?.erledigt
  const punkte = [
    { id: "stationen", ziel: "daten/fehlt", zeit: "Bis heute", titel: "Deine Stationen", frage: "Was hast du gemacht?",
      stand: `${stand.stationen} ${stand.stationen === 1 ? "Station" : "Stationen"}, ${stand.stationen_gut} vollständig`, knopf: "Weiter erzählen" },
    { id: "motivation", ziel: "daten/motivation", zeit: "Heute", titel: "Deine Motivation", frage: "Was treibt dich an?",
      stand: `${stand.motive} ${stand.motive === 1 ? "Punkt" : "Punkte"}`, knopf: "Ansehen" },
    { id: "suchprofil", ziel: "daten/suche", zeit: "Morgen", titel: "Was du suchst", frage: "Wo willst du hin?", stand: "Suchprofil steht", knopf: "Ansehen" },
  ] as const
  return (
    <ol aria-label="Interviews" className="grid grid-cols-3">
      {punkte.map((p, i) => {
        const fertig = da(p.id)
        return (
          <li key={p.id} className="relative">
            {/* Linie zum nächsten Punkt, grün sobald dieser Abschnitt steht */}
            <span aria-hidden className={cn("absolute right-0 left-1/2 h-0.5", gross ? "top-13" : "top-3.5", fertig ? "bg-brand" : "bg-border", i === 2 && "hidden")} />
            <span aria-hidden className={cn("absolute right-1/2 left-0 h-0.5", gross ? "top-13" : "top-3.5", i > 0 && da(punkte[i - 1].id) ? "bg-brand" : "bg-border", i === 0 && "hidden")} />
            <a href={`#${p.ziel}`} aria-current={aktiv === p.id ? "step" : undefined}
              className="group relative flex h-full flex-col items-center rounded-xl px-2 text-center text-foreground no-underline outline-none focus-visible:ring-3 focus-visible:ring-ring/30">
              {gross && <span className="mb-3 flex h-6 items-center text-sm font-medium text-muted-foreground">{p.zeit}</span>}
              <span className={cn("flex items-center justify-center rounded-full border-2 transition-transform group-hover:scale-105", gross ? "size-9" : "size-7",
                fertig ? "border-brand bg-brand text-white" : "border-input bg-background text-muted-foreground", aktiv === p.id && "ring-4 ring-brand/20")}>
                {fertig ? <Check className="size-4" strokeWidth={3} /> : <span className="text-sm font-semibold tabular-nums">{i + 1}</span>}
              </span>
              <span className={cn("font-semibold", gross ? "mt-4 text-[17px]" : "mt-2 text-sm", !gross && aktiv !== p.id && "text-muted-foreground")}>{p.titel}</span>
              {gross && (
                <>
                  <span className="mt-1 text-sm text-muted-foreground">{fertig ? p.stand : p.frage}</span>
                  <span className={cn("mt-4 inline-flex h-9 items-center gap-1.5 rounded-lg px-4 text-sm font-medium", fertig ? "bg-secondary group-hover:bg-accent" : "bg-primary text-primary-foreground")}>
                    {fertig ? p.knopf : "Erzählen"} <ArrowRight className="size-3.5" />
                  </span>
                </>
              )}
            </a>
          </li>
        )
      })}
    </ol>
  )
}
