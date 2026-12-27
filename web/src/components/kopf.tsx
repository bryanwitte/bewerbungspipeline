import { useCallback } from "react"
import { ChartNoAxesColumn, House, IdCard, Layers, Search, Settings, Users, type LucideIcon } from "lucide-react"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { umgesehen, type Route } from "@/lib/router"
import type { Ablauf, Einrichtung, Warteschlange } from "@/lib/typen"
import { cn } from "@/lib/utils"

type Reiter = { ziel: string; text: string; icon: LucideIcon; gehoert: string[] }

/** Heute zuerst, dann die Arbeitsbereiche, Einstellungen zuletzt. */
export const REITER: Reiter[] = [
  { ziel: "heute", text: "Heute", icon: House, gehoert: ["heute"] },
  { ziel: "liste", text: "Bewerbungen", icon: Layers, gehoert: ["liste", "b"] },
  { ziel: "kontakte", text: "Kontakte", icon: Users, gehoert: ["kontakte"] },
  { ziel: "daten", text: "Daten", icon: IdCard, gehoert: ["daten"] },
  { ziel: "statistik", text: "Statistik", icon: ChartNoAxesColumn, gehoert: ["statistik"] },
  { ziel: "einstellungen", text: "Einstellungen", icon: Settings, gehoert: ["einstellungen", "profil", "verbrauch"] },
]

export function Kopf({ route, befehle, ki }: {
  route: Route
  befehle: () => void
  ki: { anbieter: string; modelle: string[] } | null
}) {
  const ablauf = useDaten<Ablauf>("/api/ablauf")
  const ws = useDaten<Warteschlange>("/api/warteschlange")
  const ein = useDaten<Einrichtung>("/api/einrichtung")
  const neu = useCallback(() => {
    void ablauf.neu()
    void ws.neu()
    void ein.neu()
  }, [ablauf, ws, ein])
  const punkte = ein.daten?.punkte ?? []
  useBeiAenderung(neu)

  const zahl: Record<string, number | undefined> = {
    heute: ablauf.daten?.heute,
    liste: ws.daten?.eintraege.filter((e) => e.status === "wartet" || e.status === "laeuft").length,
  }

  return (
    <div className="pointer-events-none fixed inset-x-0 top-[max(1rem,env(safe-area-inset-top))] z-40 flex justify-center">
      <nav data-tour="navigation" className="pointer-events-auto flex items-center gap-1 rounded-2xl bg-card p-1.5 shadow-[0_0_0_1px_var(--border),0_8px_24px_-12px_rgb(0_0_0/0.15)]">
        {REITER.map((r) => (
          <Knopf key={r.ziel} text={r.text} an={r.gehoert.includes(route.ansicht)} zahl={zahl[r.ziel]} href={`#${r.ziel}`}>
            <r.icon className="size-5" strokeWidth={2.2} />
          </Knopf>
        ))}
        <span className="mx-1 h-6 w-px bg-border" />
        <Knopf text="Suchen ⌘K" onClick={befehle}>
          <Search className="size-5" strokeWidth={2.2} />
        </Knopf>
      </nav>
      {ein.daten && !ein.daten.fertig && route.ansicht !== "einrichten" && !(route.ansicht === "heute" && !ein.daten.bereit && !umgesehen()) && (
        <a href="#einrichten" className="pointer-events-auto absolute top-15 left-4 flex items-center gap-2 rounded-full bg-card/95 px-3 py-1 text-xs font-medium text-foreground no-underline shadow-[0_0_0_1px_var(--border)] hover:bg-muted md:top-3 md:left-6">
          Einrichten
          <span className="text-muted-foreground tabular-nums">{punkte.filter((p) => p.erledigt || p.uebersprungen).length} von {punkte.length}</span>
        </a>
      )}
      {ki && (
        <a data-tour="modell" href="#verbrauch" aria-label={`KI-Verbrauch anzeigen, ${ki.modelle.join(", ") || ki.anbieter + " bereit"}`}
          className="pointer-events-auto absolute top-15 flex items-center gap-2 rounded-full bg-card/95 px-3 py-1 text-xs font-medium text-muted-foreground no-underline shadow-[0_0_0_1px_var(--border)] hover:text-foreground md:top-3 md:right-6">
          <span className={cn("size-1.5 rounded-full bg-muted-foreground/50", ki.modelle.length > 0 && "bg-brand motion-safe:animate-pulse")} />
          <span className="flex flex-col">{ki.modelle.length ? ki.modelle.map((m) => <span key={m}>{m}</span>) : ki.anbieter === "codex" ? "Codex" : "Claude"}</span>
        </a>
      )}
    </div>
  )
}

function Knopf({ text, an = false, zahl, href, onClick, children }: { text: string; an?: boolean; zahl?: number; href?: string; onClick?: () => void; children: React.ReactNode }) {
  const klasse = cn(
    "relative flex size-9 sm:size-11 items-center justify-center rounded-xl text-muted-foreground no-underline transition-colors hover:bg-muted hover:text-foreground",
    an && "bg-muted text-foreground",
  )
  const inhalt = (
    <>
      {children}
      {!!zahl && <span className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-brand px-1 text-[10px] font-semibold text-white tabular-nums">{zahl}</span>}
    </>
  )
  return href ? (
    <a href={href} className={klasse} aria-label={text} aria-current={an ? "page" : undefined}>{inhalt}</a>
  ) : (
    <button onClick={onClick} className={klasse} aria-label={text}>{inhalt}</button>
  )
}
