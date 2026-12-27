import { useState } from "react"
import { RotateCcw, X } from "lucide-react"
import { toast } from "sonner"
import { Fehler, Punkt, type Ton } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { entfernen, fehlertext, post } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { kurzUrl } from "@/lib/format"
import { imHintergrund } from "@/lib/hintergrund"
import type { Warteschlange, WsEintrag } from "@/lib/typen"

const STATUS: Record<WsEintrag["status"], [string, Ton]> = {
  wartet: ["wartet", "leise"],
  laeuft: ["läuft", "laeuft"],
  fertig: ["fertig", "gut"],
  fehler: ["Fehler", "schlecht"],
}

/** Links einfügen: je Stelle entstehen Bewerbung und Ablauf, „initiativ: Firma URL“ startet mit Kaltmail.
 *  Kompakt (auf Heute) nur das Eingabefeld, die Liste steht bei den Bewerbungen. */
export function Links({ kompakt = false }: { kompakt?: boolean }) {
  const ws = useDaten<Warteschlange>("/api/warteschlange")
  const [text, setText] = useState("")
  const [alle, setAlle] = useState(false)
  useBeiAenderung(ws.neu)

  const eintraege = [...(ws.daten?.eintraege ?? [])].reverse()
  const offen = eintraege.filter((e) => e.status === "wartet").length
  const inArbeit = eintraege.filter((e) => e.status === "laeuft").length
  const kaputt = eintraege.filter((e) => e.status === "fehler").length
  const RANG = { laeuft: 0, fehler: 1, wartet: 2, fertig: 3 }
  const sortiert = [...eintraege].sort((a, b) => RANG[a.status] - RANG[b.status])
  const nichtFertig = sortiert.filter((e) => e.status !== "fertig")
  const zeigen = alle ? sortiert : nichtFertig.slice(0, 5)

  const dazu = async () => {
    try {
      const r = await post<{ neu: number; doppelt: string[] }>("/api/warteschlange", { text })
      toast.success(`${r.neu} eingereiht`, r.doppelt.length ? { description: `${r.doppelt.length} waren schon da` } : undefined)
      setText("")
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const abarbeiten = () =>
    imHintergrund<{ fertig: number; fehler: number; angehalten: string }>("Links werden abgearbeitet", "/api/warteschlange/start", {}, (r) =>
      r.angehalten ? `Angehalten: ${r.angehalten.split(":")[0]}, ${r.fertig} fertig` : `${r.fertig} fertig${r.fehler ? `, ${r.fehler} mit Fehler` : ""}`,
    )
  const alleNochmal = async () => {
    try {
      const r = await post<{ anzahl: number }>("/api/warteschlange/erneut")
      geaendert()
      toast.success(`${r.anzahl} wieder eingereiht`)
      if (!ws.daten?.laeuft) abarbeiten()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const tun = (fn: () => Promise<unknown>) => async () => {
    try {
      await fn()
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }

  return (
    <section>
      <div className="flex flex-col items-stretch gap-2 rounded-xl bg-card p-2 sm:flex-row sm:items-end shadow-[0_0_0_1px_var(--border)] focus-within:shadow-[0_0_0_2px_var(--foreground)]">
        <Textarea
          rows={1}
          className="max-h-60 min-h-9 sm:flex-1 resize-none border-0 bg-transparent py-2 text-[15px] leading-5 shadow-none focus-visible:ring-0"
          placeholder="Links zu Stellen einfügen, einer pro Zeile · initiativ: Firma https://website"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => (e.metaKey || e.ctrlKey) && e.key === "Enter" && text.trim() && dazu()}
        />
        {text.trim() ? (
          <Button className="shrink-0" onClick={dazu}>Einreihen ⌘↵</Button>
        ) : (
            <Button className="shrink-0 bg-brand text-white hover:bg-brand/90" disabled={!offen || ws.daten?.laeuft} onClick={abarbeiten}>
              {ws.daten?.laeuft ? (inArbeit ? `${inArbeit} in Arbeit` : "Läuft …") : offen ? `${offen} abarbeiten` : "Nichts in der Schlange"}
            </Button>
        )}
      </div>

      {kaputt > 0 && (
        <div className="mt-3 flex items-center gap-3 rounded-xl bg-destructive/[0.06] py-2 pr-2 pl-4 text-[15px]">
          <Punkt ton="schlecht">
            {kaputt === 1 ? "1 Link mit Fehler" : `${kaputt} Links mit Fehler`}
          </Punkt>
          <Button size="sm" variant="secondary" className="ml-auto bg-card" onClick={alleNochmal}>
            <RotateCcw />
            {ws.daten?.laeuft ? "Alle wieder einreihen" : "Alle nochmal versuchen"}
          </Button>
        </div>
      )}
      {ws.fehler && <Fehler>{ws.fehler}</Fehler>}
      {!kompakt && !!zeigen.length && (
        <ol className="mt-3 rounded-xl bg-card px-4 py-1 shadow-[0_0_0_1px_var(--border)]">
          {zeigen.map((e) => (
            <li key={e.id} className="group flex items-start gap-4 border-b py-2 last:border-b-0">
              <Punkt ton={STATUS[e.status][1]} className="w-16 pt-0.5 text-muted-foreground">
                {STATUS[e.status][0]}
              </Punkt>
              <div className="min-w-0 flex-1 text-[15px]">
                <Titel e={e} />
                {e.notiz && (
                  <div className="truncate text-sm text-muted-foreground" title={e.notiz}>
                    {e.notiz}
                  </div>
                )}
                {e.lead?.details && (
                  <div className="truncate text-sm text-muted-foreground" title={e.lead.details}>
                    Kontakt: {e.lead.details}
                  </div>
                )}
                {e.fehler && <div className="line-clamp-2 text-sm text-destructive" title={e.fehler}>{e.fehler}</div>}
                {e.hinweis && <div className="text-sm text-warn">{e.hinweis}</div>}
              </div>
              <div className="flex gap-1 opacity-0 transition-opacity group-hover:opacity-100">
                {e.status === "fehler" && (
                  <Button variant="ghost" size="icon-xs" aria-label="Nochmal" onClick={tun(() => post(`/api/warteschlange/${e.id}/erneut`))}>
                    <RotateCcw />
                  </Button>
                )}
                {e.status !== "laeuft" && (
                  <Button variant="ghost" size="icon-xs" aria-label="Entfernen" onClick={tun(() => entfernen(`/api/warteschlange/${e.id}`))}>
                    <X />
                  </Button>
                )}
              </div>
            </li>
          ))}
        </ol>
      )}
      {!kompakt && eintraege.length > zeigen.length && (
        <button className="mt-2 text-sm text-muted-foreground hover:text-foreground" onClick={() => setAlle(true)}>
          {nichtFertig.length > zeigen.length ? `${nichtFertig.length - zeigen.length} weitere in der Warteschlange` : `Alle ${eintraege.length} zeigen, auch erledigte`}
        </button>
      )}
      {!kompakt && alle && (
        <button className="mt-2 text-sm text-muted-foreground hover:text-foreground" onClick={() => setAlle(false)}>
          Weniger
        </button>
      )}
    </section>
  )
}

function Titel({ e }: { e: WsEintrag }) {
  if (e.bewerbung)
    return (
      <a href={`#b/${encodeURIComponent(e.bewerbung)}`} className="block truncate text-foreground" title={`${e.firma} · ${e.rolle}`}>
        <span className="font-semibold">{e.firma}</span> · {e.rolle}
      </a>
    )
  if (e.art === "initiativ")
    return (
      <span>
        <span className="font-semibold">{e.firma}</span> <span className="text-sm text-muted-foreground">initiativ</span>
      </span>
    )
  if (!e.url)
    return (
      <span className="block truncate" title={e.text}>
        {e.text?.trim().slice(0, 80)} <span className="text-sm text-muted-foreground">Anzeigentext</span>
      </span>
    )
  return (
    <a href={e.url} target="_blank" rel="noopener" className="block truncate text-foreground" title={e.url}>
      {kurzUrl(e.url)}
    </a>
  )
}
