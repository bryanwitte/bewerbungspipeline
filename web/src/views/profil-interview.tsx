import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { ErsterHinweis, INTERVIEW_HINWEIS, zumVorschlag } from "@/components/erster-hinweis"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { api, fehlertext, jobStarten, post, put } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { cn } from "@/lib/utils"

export type InterviewStand = {
  id?: string
  verlauf: { frage: string; antwort?: string | null; uebersprungen?: boolean }[]
  fortschritt?: number
  fertig?: boolean
  vorschlag?: unknown
  rueckfragen?: string[]
  uebernommen?: boolean
  laeuft?: boolean
}

/** Kurzes Interview als Chat (Suchprofil, Motivation). Unabgeschickte Antworten werden unter schluessel zwischengespeichert. */
export function Interview({ iv, neu, pfad, schluessel }: { iv: InterviewStand; neu: () => Promise<void>; pfad: string; schluessel: string }) {
  const [text, setText] = useState("")
  const [denkt, setDenkt] = useState(false)
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const unten = useRef<HTMLDivElement>(null)
  const timer = useRef<number>(0)
  const beantwortet = iv.verlauf.filter((v) => v.antwort).length
  const gesperrt = denkt || !!schritte || iv.laeuft

  useEffect(() => {
    api<Record<string, string>>("/api/interviews/entwuerfe")
      .then((e) => e[schluessel] && setText(e[schluessel]))
      .catch(() => {})
  }, [schluessel])
  useEffect(() => { void unten.current?.scrollIntoView({ block: "nearest" }) }, [iv.verlauf.length, denkt])

  const entwurf = (t: string, sofort = false) => {
    setText(t)
    window.clearTimeout(timer.current)
    const speichern = () => put("/api/interviews/entwurf", { key: schluessel, text: t }).catch(() => {})
    if (sofort) void speichern()
    else timer.current = window.setTimeout(speichern, 700)
  }
  const senden = async (ueberspringen: boolean) => {
    await diktatBeenden()
    if (!ueberspringen && !text.trim()) return
    setDenkt(true)
    try {
      await jobStarten(`${pfad}/antwort`, { antwort: text, ueberspringen })
      entwurf("", true)
    } catch (e) {
      toast.error(fehlertext(e))
    }
    await neu()
    setDenkt(false)
  }
  const auswerten = async () => {
    setSchritte([])
    let da = false
    try {
      await jobStarten(`${pfad}/auswerten`, {}, setSchritte)
      da = true
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
    await neu()
    if (da) zumVorschlag()
  }

  return (
    <ErsterHinweis {...INTERVIEW_HINWEIS} zeigen={!beantwortet && !iv.vorschlag}>
    <div className="rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
      <div className="mb-4 flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-brand transition-all" style={{ width: `${iv.fertig ? 100 : iv.fortschritt ?? 0}%` }} />
        </div>
        <span className="text-sm text-muted-foreground tabular-nums">{beantwortet} {beantwortet === 1 ? "Antwort" : "Antworten"}</span>
        {iv.id && (
          <Button
            size="xs"
            variant="ghost"
            disabled={gesperrt}
            onClick={() =>
              post(`${pfad}/neu`)
                .then(() => neu())
                .catch((e) => toast.error(fehlertext(e)))
            }
          >
            Neu starten
          </Button>
        )}
      </div>
      <div className="max-h-[28rem] space-y-3 overflow-y-auto">
        {iv.verlauf.map((v, i) => (
          <div key={i} className="space-y-2">
            <p className="max-w-[85%] rounded-2xl rounded-tl-sm bg-muted px-4 py-2.5 text-[15px]">{v.frage}</p>
            {(v.antwort || v.uebersprungen) && (
              <p className={cn("ml-auto max-w-[85%] rounded-2xl rounded-tr-sm px-4 py-2.5 text-[15px]", v.uebersprungen ? "bg-muted text-muted-foreground italic" : "bg-primary text-primary-foreground")}>
                {v.uebersprungen ? "übersprungen" : v.antwort}
              </p>
            )}
          </div>
        ))}
        {denkt && <p className="animate-pulse text-sm text-muted-foreground">Claude überlegt …</p>}
        <div ref={unten} />
      </div>
      <div className="mt-4">
        <DiktatFeld
          rows={3}
          wert={text}
          setWert={(t) => entwurf(t)}
          disabled={gesperrt}
          placeholder="Antwort tippen oder diktieren"
          onKeyDown={(e) => e.key === "Enter" && (e.metaKey || e.ctrlKey) && void senden(false)}
        />
      </div>
      {schritte && <JobZeilen schritte={schritte} />}
      <div className="mt-3 flex gap-2">
        <Button disabled={gesperrt || !text.trim()} onClick={() => senden(false)}>
          Antworten ⌘↵
        </Button>
        <Button variant="ghost" disabled={gesperrt} onClick={() => senden(true)}>
          Überspringen
        </Button>
        <span className="flex-1" />
        <Button variant={iv.fertig ? "default" : "secondary"} className={iv.fertig ? "bg-brand text-white hover:bg-brand/90" : ""} disabled={gesperrt || !beantwortet || !iv.id} onClick={auswerten}>
          Auswerten
        </Button>
      </div>
      {!!iv.rueckfragen?.length && !iv.uebernommen && <p className="mt-3 text-sm text-muted-foreground">Noch offen: {iv.rueckfragen.join(" ")}</p>}
    </div>
    </ErsterHinweis>
  )
}
