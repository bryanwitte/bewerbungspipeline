import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { ErsterHinweis, INTERVIEW_HINWEIS, zumVorschlag } from "@/components/erster-hinweis"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { VorschlagKasten } from "@/components/vorschlag"
import { Checkbox } from "@/components/ui/checkbox"
import { api, entfernen, fehlertext, jobStarten, post, put, warteAufJob } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { cn } from "@/lib/utils"
import { StationKarte, type KarteSteuerung } from "./station"
import type { Auswertung, Sitzung } from "./typen"

const ART: Record<string, string> = { basis: "Basisfrage", vertiefung: "Vertiefung", abschluss: "Abschluss" }
const schluesselVon = (s: Sitzung, stationKey: string) => s.id || `neu:${stationKey === "__entdecken" ? "__entdecken" : stationKey === "__neu" ? "__neu" : stationKey}`

/** Befragung zu einer Station (oder „Was fehlt noch?“). Auswerten macht daraus Vorschläge für die Daten. */
export function DatenInterview({ stationKey, start, geaendert }: { stationKey: string; start?: Sitzung; geaendert: () => void }) {
  const [s, setS] = useState<Sitzung | null>(start ?? null)
  const [text, setText] = useState("")
  const [denkt, setDenkt] = useState(false)
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const [ergebnis, setErgebnis] = useState<Auswertung | null>(null)
  const timer = useRef(0)
  const unten = useRef<HTMLDivElement>(null)

  const laden = async (neu = false) => {
    const x = await api<Sitzung>(`/api/interviews/fuer?station=${encodeURIComponent(stationKey)}${neu ? "&neu=true" : ""}`)
    setS(x)
    setErgebnis(x.auswertung && !x.uebernommen ? x.auswertung : null)
    return x
  }
  useEffect(() => {
    if (start) setErgebnis(start.auswertung && !start.uebernommen ? start.auswertung : null)
    else void laden().catch((e) => toast.error(fehlertext(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stationKey, start?.id])
  useEffect(() => {
    if (!s) return
    api<Record<string, string>>("/api/interviews/entwuerfe")
      .then((e) => setText(e[schluesselVon(s, stationKey)] ?? ""))
      .catch(() => {})
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [s?.id])
  // Klammern nötig: Neuere Browser geben hier ein Promise zurück, React hielte es für eine Aufräumfunktion
  useEffect(() => { void unten.current?.scrollIntoView({ block: "nearest" }) }, [s?.verlauf.length, denkt])

  if (!s) return null
  const key = schluesselVon(s, stationKey)
  const beantwortet = s.verlauf.filter((v) => v.antwort).length
  const gesperrt = denkt || !!schritte || !!s.laeuft

  const entwurf = (t: string, sofort = false) => {
    setText(t)
    window.clearTimeout(timer.current)
    const speichern = () => put("/api/interviews/entwurf", { key, text: t }).catch(() => {})
    if (sofort) void speichern()
    else timer.current = window.setTimeout(speichern, 700)
  }
  const senden = async (ueberspringen: boolean) => {
    await diktatBeenden()
    if (!ueberspringen && !text.trim()) return
    setDenkt(true)
    try {
      const { job } = s.id
        ? await post<{ job: string }>(`/api/interviews/${s.id}/antwort`, { antwort: text, ueberspringen })
        : await post<{ job: string }>("/api/interviews", { station_id: stationKey, antwort: text, ueberspringen })
      setS(await warteAufJob<Sitzung>(job))
      entwurf("", true)
    } catch (e) {
      toast.error(fehlertext(e))
      if (s.id) setS(await api<Sitzung>(`/api/interviews/${s.id}`))
      else await laden()
    }
    setDenkt(false)
    geaendert()
  }
  const auswerten = async () => {
    setSchritte([])
    try {
      setErgebnis(await jobStarten<Auswertung>(`/api/interviews/${s.id}/auswerten`, {}, setSchritte))
      zumVorschlag()
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
    geaendert()
  }
  const loeschen = async () => {
    await entfernen(`/api/interviews/${s.id}`)
    toast.success("Befragung im Papierkorb")
    geaendert()
    await laden()
  }

  return (
    <div className="space-y-4">
      <ErsterHinweis {...INTERVIEW_HINWEIS} zeigen={!beantwortet && !ergebnis}>
      <div className="rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
        <div className="mb-4 flex items-center gap-3">
          <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
            <div className="h-full rounded-full bg-brand transition-all" style={{ width: `${s.fertig ? 100 : s.fortschritt ?? 0}%` }} />
          </div>
          <span className="text-sm text-muted-foreground tabular-nums">{beantwortet} {beantwortet === 1 ? "Antwort" : "Antworten"}</span>
          {s.id && s.modus !== "neu" && (
            <Button size="xs" variant="ghost" disabled={gesperrt} onClick={() => laden(true)}>
              Neue Befragung
            </Button>
          )}
          {s.id && (
            <Button size="xs" variant="ghost" className="text-destructive" disabled={gesperrt} onClick={loeschen}>
              Löschen
            </Button>
          )}
        </div>
        <div className="max-h-[30rem] space-y-3 overflow-y-auto">
          {s.verlauf.map((v, i) => (
            <div key={i} className="space-y-2">
              <div className="max-w-[85%] rounded-2xl rounded-tl-sm bg-muted px-4 py-2.5">
                <div className="text-xs text-muted-foreground">
                  {ART[v.art ?? ""] ?? v.art}
                  {v.thema ? ` · ${v.thema}` : ""}
                </div>
                <p className="text-[15px]">{v.frage}</p>
              </div>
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
        {s.laeuft && !schritte && <JobZeilen schritte={["Auswertung läuft im Hintergrund"]} />}
        <div className="mt-3 flex gap-2">
          <Button disabled={gesperrt || !text.trim()} onClick={() => senden(false)}>
            Antworten ⌘↵
          </Button>
          <Button variant="ghost" disabled={gesperrt} onClick={() => senden(true)}>
            Überspringen
          </Button>
          <span className="flex-1" />
          <Button variant={s.fertig ? "default" : "secondary"} className={s.fertig ? "bg-brand text-white hover:bg-brand/90" : ""} disabled={gesperrt || !beantwortet || !s.id} onClick={auswerten}>
            Auswerten
          </Button>
        </div>
      </div>
      </ErsterHinweis>
      {ergebnis && s.id && (
        <Vorschlag
          key={JSON.stringify(ergebnis)}
          r={ergebnis}
          iid={s.id}
          fertig={() => {
            setErgebnis(null)
            geaendert()
          }}
        />
      )}
    </div>
  )
}

function Vorschlag({ r, iid, fertig }: { r: Auswertung; iid: string; fertig: () => void }) {
  const karten = useRef<KarteSteuerung[]>([])
  const [wahl, setWahl] = useState(() => new Set(r.kenntnisse_neu.map((_, i) => i)))
  const [kenntnisseDa, setKenntnisseDa] = useState(!r.kenntnisse_neu.length)
  const [laedt, setLaedt] = useState(false)
  // Erst wenn alles gespeichert ist, gilt der Vorschlag als übernommen. Sonst wäre der Rest nach dem Neuladen weg.
  const offen = useRef(new Set<number | "kenntnisse">([...r.stationen.map((_, i) => i), ...(r.kenntnisse_neu.length ? ["kenntnisse" as const] : [])]))
  const abschliessen = () =>
    post(`/api/interviews/${iid}/uebernommen`)
      .then(fertig)
      .catch((e) => toast.error(fehlertext(e)))
  const erledigt = (teil: number | "kenntnisse") => {
    if (offen.current.delete(teil) && !offen.current.size) void abschliessen()
  }
  const kenntnisse = async () => {
    if (kenntnisseDa) return
    try {
      const x = await post<{ hinzugefuegt: string[] }>("/api/daten/kenntnisse", { kenntnisse: r.kenntnisse_neu.filter((_, i) => wahl.has(i)) })
      toast.success(x.hinzugefuegt.length ? `Kenntnisse: ${x.hinzugefuegt.join(", ")}` : "Keine neuen Kenntnisse")
      setKenntnisseDa(true)
      erledigt("kenntnisse")
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const alle = async () => {
    setLaedt(true)
    for (const k of karten.current) await k.speichern()
    await kenntnisse()
    setLaedt(false)
  }
  return (
    <VorschlagKasten
      titel="Vorschlag"
      knopf="Alle speichern"
      aktionen={
        <>
          <Button variant="ghost" disabled={laedt} onClick={abschliessen}>Verwerfen</Button>
          <Button disabled={laedt} onClick={alle}>Alle speichern</Button>
        </>
      }
    >
      {r.stationen.map((x, i) => (
        <StationKarte
          key={i}
          obj={x.station}
          vorher={x.vorher}
          altId={x.vorher?.id ?? null}
          basis={x.vorher}
          kopf={<p className="mb-3 text-sm text-muted-foreground">{x.neu ? "Neue Station" : "Ergänzung"}: {x.zusammenfassung}</p>}
          gespeichert={() => erledigt(i)}
          steuerung={(k) => (karten.current[i] = k)}
        />
      ))}
      {!!r.kenntnisse_neu.length && (
        <div className="rounded-xl bg-card p-4">
          <div className="mb-2 font-semibold">Neue Kenntnisse</div>
          {r.kenntnisse_neu.map((k, i) => (
            <label key={k.name} className="flex items-center gap-2 py-1 text-sm">
              <Checkbox checked={wahl.has(i)} onCheckedChange={(c) => setWahl((w) => (c ? new Set([...w, i]) : new Set([...w].filter((x) => x !== i))))} />
              <span className="font-medium">{k.name}</span>
              <span className="text-muted-foreground">
                {k.niveau} · {k.kategorie}
              </span>
            </label>
          ))}
          <Button size="sm" variant="secondary" className="mt-2" disabled={kenntnisseDa} onClick={kenntnisse}>
            {kenntnisseDa ? "Hinzugefügt" : "Hinzufügen"}
          </Button>
        </div>
      )}
      {!!r.rueckfragen.length && <p className="text-sm text-muted-foreground">Noch offen: {r.rueckfragen.join(" ")}</p>}
    </VorschlagKasten>
  )
}
