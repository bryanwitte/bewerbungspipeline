import type { ReactNode } from "react"
import { ArrowRight } from "lucide-react"
import { cn } from "@/lib/utils"

/** Seite: großer Titel, optional Zahl, Aktionen rechts. Kein Erklärtext, die Oberfläche soll sich selbst erklären. */
export function Seite({ titel, zahl, aktionen, children, breit = false, unter }: {
  titel: ReactNode
  zahl?: number
  aktionen?: ReactNode
  children: ReactNode
  breit?: boolean
  unter?: ReactNode
}) {
  return (
    <div className={cn("mx-auto w-full px-8 pt-28 pb-24", breit ? "max-w-6xl" : "max-w-4xl")}>
      <header className="mb-8 flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-[2.4rem] leading-none font-semibold">
            {titel}
            {zahl !== undefined && <span className="ml-3 text-muted-foreground/60 tabular-nums">{zahl}</span>}
          </h1>
          {unter && <div className="mt-2 text-muted-foreground">{unter}</div>}
        </div>
        {aktionen && <div className="flex shrink-0 items-center gap-2">{aktionen}</div>}
      </header>
      {children}
    </div>
  )
}

/** Gruppe mit kleiner Überschrift. */
export function Abschnitt({ titel, zahl, aktionen, children, className }: {
  titel: ReactNode
  zahl?: number
  aktionen?: ReactNode
  children: ReactNode
  className?: string
}) {
  return (
    <section className={cn("mt-10 first:mt-0", className)}>
      <div className="mb-3 flex items-center justify-between gap-4">
        <h2 className="text-[15px] font-semibold">
          {titel}
          {zahl !== undefined && <span className="ml-2 font-normal text-muted-foreground tabular-nums">{zahl}</span>}
        </h2>
        {aktionen}
      </div>
      {children}
    </section>
  )
}

/** Graue Fläche ohne Rahmen, wie bei o11. */
export function Kachel({ children, className, onClick }: { children: ReactNode; className?: string; onClick?: () => void }) {
  return (
    <div onClick={onClick} className={cn("rounded-xl bg-muted p-5", onClick && "cursor-pointer transition-colors hover:bg-accent", className)}>
      {children}
    </div>
  )
}

/** Weiße Karte für Listeneinträge. */
export function Karte({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cn("rounded-xl bg-card p-4 shadow-[0_0_0_1px_var(--border)]", className)}>{children}</div>
}

export function Leer({ children, aktion }: { children: ReactNode; aktion?: ReactNode }) {
  return (
    <div className="flex flex-col items-center gap-4 rounded-xl bg-muted px-6 py-14 text-center">
      <p className="text-muted-foreground">{children}</p>
      {aktion}
    </div>
  )
}

export function Fehler({ children }: { children: ReactNode }) {
  return <p className="my-3 rounded-lg bg-destructive/8 px-3 py-2 text-sm text-destructive">{children}</p>
}

/** Weiter zum nächsten Schritt im Ablauf: führt am Ende jeder Seite dorthin, wo als Nächstes Arbeit wartet. */
export function Weiter({ ziel, text, zahl }: { ziel: string; text: string; zahl?: number }) {
  return (
    <a
      href={`#${ziel}`}
      className="group mt-14 flex items-center justify-between rounded-xl bg-primary px-6 py-5 text-primary-foreground no-underline transition-transform hover:-translate-y-0.5"
    >
      <span className="text-lg font-semibold">
        {text}
        {!!zahl && <span className="ml-2 text-primary-foreground/60 tabular-nums">{zahl}</span>}
      </span>
      <ArrowRight className="size-5 transition-transform group-hover:translate-x-1" />
    </a>
  )
}

/** Fortschrittszeilen eines laufenden Claude-Jobs. */
export function JobZeilen({ schritte, laeuft = true }: { schritte: string[]; laeuft?: boolean }) {
  if (!schritte.length && !laeuft) return null
  const zeilen = schritte.length ? schritte : ["startet …"]
  return (
    <ol className="my-3 space-y-0.5 rounded-lg bg-muted px-3 py-2 font-mono text-xs text-muted-foreground">
      {zeilen.slice(-5).map((s, i, a) => (
        <li key={i} className={cn(i === a.length - 1 && laeuft && "text-foreground")}>
          {s}
          {i === a.length - 1 && laeuft && <span className="ml-2 inline-block size-1.5 animate-pulse rounded-full bg-brand align-middle" />}
        </li>
      ))}
    </ol>
  )
}

const TON = { gut: "bg-brand", mittel: "bg-warn", schlecht: "bg-destructive", leise: "bg-muted-foreground/40", laeuft: "bg-brand animate-pulse" } as const
export type Ton = keyof typeof TON
export function Punkt({ ton, children, className }: { ton: Ton; children?: ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-sm whitespace-nowrap", className)}>
      <span className={cn("size-1.5 shrink-0 rounded-full", TON[ton])} />
      {children}
    </span>
  )
}

const EINSTELLUNGEN = [
  ["einstellungen", "Allgemein"],
  ["profil", "Profil"],
  ["verbrauch", "Verbrauch"],
] as const

/** Unterreiter der Einstellungen. */
export function EinstellungsReiter({ aktiv }: { aktiv: (typeof EINSTELLUNGEN)[number][0] }) {
  return (
    <nav className="mb-8 flex w-fit gap-1 rounded-lg bg-muted p-1 text-sm font-medium">
      {EINSTELLUNGEN.map(([ziel, text]) => (
        <a
          key={ziel}
          href={`#${ziel}`}
          className={cn("rounded-md px-3 py-1 no-underline transition-colors", ziel === aktiv ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}
        >
          {text}
        </a>
      ))}
    </nav>
  )
}
