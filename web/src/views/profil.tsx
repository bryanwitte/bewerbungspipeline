import { useState } from "react"
import { toast } from "sonner"
import { EinstellungsReiter, Fehler, Seite } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Textarea } from "@/components/ui/textarea"
import { fehlertext, post, put } from "@/lib/api"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { ART_TEXT } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { Interview, type InterviewStand } from "./profil-interview"

export type Suchprofil = {
  zusammenfassung?: string
  hart: { start_fruehestens?: string; start_spaetestens?: string; dauer_monate?: number; umfang: string; arten: string[]; orte: string[]; remote: string; sprachen: string[]; ausschluss: string[] }
  weich: { text: string; gewicht: string }[]
  kategorien: { id: string; name: string; beschreibung?: string; warum?: string; suchbegriffe: string[]; aktiv?: boolean }[]
  stand?: string
}
type ProfilAntwort = { profil: Suchprofil | null; yaml: string; fehler: string | null }
// Gelernte Vorlieben aus dem Sichten, vorerst nicht angezeigt
export type Geschmack = { geschmack: { text: string; mag: string[]; mag_nicht: string[]; urteile: number; stand: string } | null; faellig: boolean; urteile: number }

const UMFANG: Record<string, string> = { vollzeit: "Vollzeit", teilzeit: "Teilzeit", egal: "Umfang egal" }
const REMOTE: Record<string, string> = { egal: "Remote egal", bevorzugt: "Remote bevorzugt", nur: "nur remote", nein: "nicht remote" }
const monat = (s?: string) => {
  if (!s) return ""
  const d = new Date(s + "-01T12:00:00")
  return isNaN(+d) ? s : d.toLocaleDateString("de-DE", { month: "short", year: "numeric" })
}

/** Suchprofil: was gesucht wird. Entsteht im Interview, lässt sich als YAML direkt ändern. */
export function Profil() {
  const p = useDaten<ProfilAntwort>("/api/suche/profil")
  const iv = useDaten<InterviewStand>("/api/suche/interview")
  useBeiAenderung(iv.neu)
  useBeiAenderung(p.neu)
  const [yaml, setYaml] = useState<string | null>(null)
  const [gespraech, setGespraech] = useState(false)
  const profil = p.daten?.profil
  const vorschlag = iv.daten?.vorschlag && !iv.daten.uebernommen ? (iv.daten.vorschlag as Suchprofil) : null

  const setzen = async (fn: () => Promise<unknown>) => {
    try {
      await fn()
      toast.success("Profil gespeichert")
      setYaml(null)
      void p.neu()
      void iv.neu()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }

  if (p.daten && !profil && !vorschlag)
    return (
      <Seite titel="Einstellungen">
        <EinstellungsReiter aktiv="profil" />
        {iv.daten && <Interview iv={iv.daten} neu={iv.neu} />}
      </Seite>
    )

  return (
    <Seite
      titel="Einstellungen"
      aktionen={
        <>
          <Button variant="secondary" onClick={() => setGespraech(!gespraech)}>
            Im Gespräch anpassen
          </Button>
          <Button variant="secondary" onClick={() => setYaml(yaml === null ? p.daten?.yaml ?? "" : null)}>
            {yaml === null ? "YAML" : "Ansicht"}
          </Button>
        </>
      }
    >
      <EinstellungsReiter aktiv="profil" />
      {p.fehler && <Fehler>{p.fehler}</Fehler>}
      {p.daten?.fehler && <Fehler>{p.daten.fehler}</Fehler>}
      {gespraech && iv.daten && (
        <div className="mb-10">
          <Interview iv={iv.daten} neu={iv.neu} />
        </div>
      )}
      {vorschlag && (
        <div className="mb-10 rounded-xl bg-brand-soft p-5">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="text-lg font-semibold">Neuer Vorschlag aus dem Interview</h2>
            <Button onClick={() => setzen(() => post("/api/suche/interview/uebernehmen"))}>Übernehmen</Button>
          </div>
          <Ansicht p={vorschlag} />
        </div>
      )}
      {yaml !== null ? (
        <>
          <Textarea className="min-h-[32rem] font-mono text-[13px]" value={yaml} onChange={(e) => setYaml(e.target.value)} />
          <Button className="mt-3" onClick={() => setzen(() => put("/api/suche/profil", { text: yaml }))}>
            Speichern
          </Button>
        </>
      ) : (
        profil && <Ansicht p={profil} />
      )}
    </Seite>
  )
}

function Ansicht({ p }: { p: Suchprofil }) {
  const h = p.hart
  const hart = [
    [h.start_fruehestens && `ab ${monat(h.start_fruehestens)}`, h.start_spaetestens && `bis ${monat(h.start_spaetestens)}`].filter(Boolean).join(" ") || "Start offen",
    h.dauer_monate ? `${h.dauer_monate} Monate` : "",
    UMFANG[h.umfang] ?? h.umfang,
    h.arten.map((a) => ART_TEXT[a] ?? a).join(", ") || "alle Arten",
    h.orte.join(", ") || "überall",
    REMOTE[h.remote] ?? h.remote,
    h.sprachen.join(", ").toUpperCase(),
  ].filter(Boolean)
  return (
    <div className="space-y-8">
      {p.zusammenfassung && <p className="text-[17px] leading-relaxed">{p.zusammenfassung}</p>}
      <div className="flex flex-wrap gap-1.5">
        {hart.map((x) => (
          <span key={x} className="rounded-lg bg-primary px-2.5 py-1 text-sm font-medium text-primary-foreground">
            {x}
          </span>
        ))}
        {h.ausschluss.map((x) => (
          <span key={x} className="rounded-lg bg-destructive/10 px-2.5 py-1 text-sm text-destructive line-through">
            {x}
          </span>
        ))}
      </div>
      {!!p.weich.length && (
        <div className="flex flex-wrap gap-1.5">
          {p.weich.map((w) => (
            <span key={w.text} className={cn("rounded-lg px-2.5 py-1 text-sm", w.gewicht === "hoch" ? "bg-brand-soft text-brand-ink" : "bg-muted")}>
              {w.text}
            </span>
          ))}
        </div>
      )}
      <div className="grid grid-cols-2 gap-2">
        {p.kategorien.map((k) => (
          <div key={k.id} className={cn("rounded-xl bg-muted p-4", k.aktiv === false && "opacity-50")}>
            <div className="font-semibold">
              {k.name}
              {k.aktiv === false && <span className="ml-2 text-sm font-normal text-muted-foreground">pausiert</span>}
            </div>
            {k.beschreibung && <p className="mt-1 text-sm">{k.beschreibung}</p>}
            <p className="mt-2 text-sm text-muted-foreground">{k.suchbegriffe.join(", ")}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
