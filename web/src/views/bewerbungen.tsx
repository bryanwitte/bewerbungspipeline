import { useCallback, useMemo, useState } from "react"
import { MoreHorizontal } from "lucide-react"
import { toast } from "sonner"
import { Fehler, Leer, Seite } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { entfernen, fehlertext, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { datum } from "@/lib/format"
import { gehe } from "@/lib/router"
import { STATUS_TEXT, type Ablauf, type Bewerbung, type BewStatus } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { NeueBewerbung } from "./bewerbung-neu"
import { FirmaZeile, type Aktion } from "./heute-firma"
import { Sperrliste } from "./sperrliste"
import { Links } from "./warteschlange"
import { Firmenlogo } from "@/components/firmenlogo"

const TON: Record<BewStatus, string> = {
  entwurf: "bg-muted",
  abgeschickt: "bg-muted",
  rueckmeldung: "bg-warn-soft text-warn",
  gespraech: "bg-brand-soft text-brand-ink",
  angebot: "bg-brand text-white",
  abgelehnt: "bg-transparent text-muted-foreground",
  zurueckgezogen: "bg-transparent text-muted-foreground",
}

export function Bewerbungen({ neu }: { neu: boolean }) {
  const liste = useDaten<Bewerbung[]>("/api/bewerbungen")
  const ablauf = useDaten<Ablauf>("/api/ablauf")
  const [filter, setFilter] = useState<BewStatus | "alle">("alle")
  const [beendete, setBeendete] = useState(false)
  const neuLaden = useCallback(() => {
    void liste.neu()
    void ablauf.neu()
  }, [liste, ablauf])
  useBeiAenderung(neuLaden)
  const aktion: Aktion = async (text, fn) => {
    let ok = true
    try {
      await fn()
      toast.success(text)
    } catch (e) {
      ok = false
      toast.error(fehlertext(e))
    }
    geaendert()
    return ok
  }
  const fertig = (ablauf.daten?.firmen ?? []).filter((f) => f.zustand === "fertig" || f.zustand === "gesperrt")

  const zaehler = useMemo(() => {
    const z: Partial<Record<BewStatus, number>> = {}
    for (const b of liste.daten ?? []) z[b.status] = (z[b.status] ?? 0) + 1
    return z
  }, [liste.daten])
  const zeigen = (liste.daten ?? []).filter((b) => filter === "alle" || b.status === filter)

  const status = async (b: Bewerbung, s: BewStatus) => {
    try {
      await put(`/api/bewerbungen/${encodeURIComponent(b.id)}/status`, { status: s })
      toast.success(`${b.firma}: ${STATUS_TEXT[s]}`)
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const loeschen = async (b: Bewerbung) => {
    try {
      await entfernen(`/api/bewerbungen/${encodeURIComponent(b.id)}`)
      toast.success(`${b.firma} liegt im Papierkorb`, { description: "bewerbungen/_papierkorb" })
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }

  return (
    <Seite
      breit
      titel="Bewerbungen"
      zahl={liste.daten?.length}
      aktionen={<NeueBewerbung offen={neu} setOffen={(o) => gehe(o ? "liste/neu" : "liste")} />}
    >
      <Links />

      <nav className="mt-12 mb-5 flex w-fit flex-wrap gap-1 rounded-lg bg-muted p-1 text-sm font-medium">
        {(["alle", ...Object.keys(STATUS_TEXT)] as (BewStatus | "alle")[])
          .filter((k) => k === "alle" || zaehler[k as BewStatus])
          .map((k) => (
            <button
              key={k}
              onClick={() => setFilter(k)}
              className={cn("rounded-md px-3 py-1 transition-colors", filter === k ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}
            >
              {k === "alle" ? "Alle" : STATUS_TEXT[k]}
              <span className="ml-1.5 tabular-nums opacity-50">{k === "alle" ? liste.daten?.length ?? "" : zaehler[k]}</span>
            </button>
          ))}
      </nav>

      {liste.fehler && <Fehler>{liste.fehler}</Fehler>}
      {liste.daten && !zeigen.length && <Leer>{liste.daten.length ? "Keine mit diesem Stand." : "Noch keine Bewerbungen."}</Leer>}
      <ol className="space-y-2">
        {zeigen.map((b) => (
          <li key={b.id} className="group grid grid-cols-[2rem_1fr_auto_auto] items-center gap-4 rounded-xl bg-card px-4 py-3 shadow-[0_0_0_1px_var(--border)]">
            <Firmenlogo bid={b.id} firma={b.firma} />
            <a href={`#b/${encodeURIComponent(b.id)}`} className="min-w-0 text-foreground no-underline">
              <span className="font-semibold">{b.firma || "ohne Firma"}</span>
              <span className="block truncate text-sm text-muted-foreground" title={b.rolle}>{b.rolle}</span>
            </a>
            <span className="text-right text-sm text-muted-foreground tabular-nums">{datum(b.erstellt)}</span>
            <div className="flex items-center gap-1">
              <Select value={b.status} onValueChange={(s) => status(b, s as BewStatus)}>
                <SelectTrigger size="sm" className={cn("w-36 border-transparent shadow-none", TON[b.status])}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {Object.entries(STATUS_TEXT).map(([k, v]) => (
                    <SelectItem key={k} value={k}>
                      {v}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <DropdownMenu>
                <DropdownMenuTrigger asChild>
                  <Button variant="ghost" size="icon-xs" className="opacity-0 group-hover:opacity-100 aria-expanded:opacity-100" aria-label="Mehr">
                    <MoreHorizontal />
                  </Button>
                </DropdownMenuTrigger>
                <DropdownMenuContent align="end">
                  <DropdownMenuItem asChild>
                    <a href={`#b/${encodeURIComponent(b.id)}`}>Öffnen</a>
                  </DropdownMenuItem>
                  <DropdownMenuItem variant="destructive" onSelect={() => loeschen(b)}>
                    In den Papierkorb
                  </DropdownMenuItem>
                </DropdownMenuContent>
              </DropdownMenu>
            </div>
          </li>
        ))}
      </ol>

      {!!fertig.length && ablauf.daten && (
        <div className="mt-14">
          <button className="text-sm font-medium text-muted-foreground hover:text-foreground" onClick={() => setBeendete(!beendete)}>
            {beendete ? "Beendete Abläufe ausblenden" : `Beendete Abläufe (${fertig.length})`}
          </button>
          {beendete && (
            <div className="mt-3 rounded-xl bg-card px-4 py-2 shadow-[0_0_0_1px_var(--border)]">
              {fertig.map((f) => (
                <FirmaZeile key={f.id} f={f} wege={ablauf.daten!.wege} aktion={aktion} rechts={f.beendet ? "beendet" : "fertig"} />
              ))}
            </div>
          )}
        </div>
      )}
      {ablauf.daten && <Sperrliste gesperrt={ablauf.daten.gesperrt} aktion={aktion} />}
    </Seite>
  )
}

