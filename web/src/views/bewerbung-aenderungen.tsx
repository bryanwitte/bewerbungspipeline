import { useState } from "react"
import { X } from "lucide-react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { fehlertext, jobStarten, put } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { DOKS, offene, type Anmerkung, type Detail, type Dok } from "./bewerbung-typen"

type Allg = Partial<Record<Dok, string>>

/** Angemerkte Stellen und allgemeine Wünsche sammeln, dann alles in einem Claude-Lauf umsetzen. */
export function Aenderungen({ d, setDok, setAnmerkungen, neuLaden }: { d: Detail; setDok: (d: Dok) => void; setAnmerkungen: (a: Anmerkung[]) => void; neuLaden: () => void }) {
  const [allg, setAllg] = useState<Allg>({})
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const enc = encodeURIComponent(d.meta.id)
  const m = d.meta
  const anzahl = offene(d).length + Object.values(allg).filter((t) => t?.trim()).length
  const letzte = (["cv", "anschreiben"] as const)
    .map((dok) => d.feedback.filter((f) => (f.dokument || "cv") === dok && f.version === (dok === "cv" ? m.version : m.anschreiben_version)).slice(-1)[0])
    .filter(Boolean)
  const gestrichen = (m.gestrichen ?? []).filter((x) => x.text || x.titel)

  const weg = async (a: Anmerkung) => {
    try {
      setAnmerkungen(await put<Anmerkung[]>(`/api/bewerbungen/${enc}/anmerkungen`, { anmerkungen: d.anmerkungen.filter((x) => x.id !== a.id) }))
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const umsetzen = async () => {
    await diktatBeenden()
    setSchritte([])
    try {
      await jobStarten(`/api/bewerbungen/${enc}/aenderungen`, { cv: allg.cv ?? "", anschreiben: allg.anschreiben ?? "", email: allg.email ?? "" }, setSchritte)
      setAllg({})
      toast.success("Änderungen umgesetzt")
      neuLaden()
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
  }

  return (
    <div className="space-y-5">
      {letzte.map((f) => (
        <div key={f.id} className="rounded-lg bg-brand-soft p-3 text-sm">
          <div className="font-semibold text-brand-ink">
            {f.dokument === "anschreiben" ? "Anschreiben" : "Lebenslauf"} v{f.version} umgesetzt
          </div>
          <p className="mt-1">{f.aenderungen}</p>
          {f.hinweise?.map((h) => <p key={h} className="mt-1 text-warn">{h}</p>)}
          {!!f.gemerkt?.length && <p className="mt-1 text-muted-foreground">Gemerkt für später: {f.gemerkt.join("; ")}</p>}
        </div>
      ))}

      {DOKS.map(([dok, name]) => {
        const liste = offene(d, dok)
        if (!liste.length) return null
        return (
          <div key={dok}>
            <div className="mb-1 text-xs font-semibold text-muted-foreground uppercase">{name}</div>
            <ul className="space-y-1">
              {liste.map((a, n) => (
                <li key={a.id} className="group flex cursor-pointer gap-2 rounded-lg p-2 hover:bg-muted" onClick={() => setDok(dok)}>
                  <span className="grid size-5 shrink-0 place-items-center rounded-full bg-foreground text-[11px] font-semibold text-background">{n + 1}</span>
                  <div className="min-w-0 flex-1 text-sm">
                    {a.bezug && <div className="truncate text-muted-foreground">„{a.bezug}“</div>}
                    {a.text}
                  </div>
                  <button
                    className="text-muted-foreground opacity-0 group-hover:opacity-100 hover:text-destructive"
                    aria-label="Anmerkung löschen"
                    onClick={(e) => {
                      e.stopPropagation()
                      void weg(a)
                    }}
                  >
                    <X className="size-4" />
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )
      })}
      {!offene(d).length && <p className="text-sm text-muted-foreground">Klick links ins Dokument, um eine Stelle anzumerken.</p>}

      <div className="space-y-2">
        <DiktatFeld rows={2} wert={allg.cv ?? ""} setWert={(t) => setAllg((a) => ({ ...a, cv: t }))} placeholder="Allgemein am Lebenslauf, z. B. Robotik stärker" />
        {d.anschreiben && (
          <>
            <DiktatFeld rows={2} wert={allg.anschreiben ?? ""} setWert={(t) => setAllg((a) => ({ ...a, anschreiben: t }))} placeholder="Allgemein am Anschreiben" />
            <DiktatFeld rows={1} wert={allg.email ?? ""} setWert={(t) => setAllg((a) => ({ ...a, email: t }))} placeholder="An der E-Mail" />
          </>
        )}
      </div>

      {schritte ? (
        <JobZeilen schritte={schritte} />
      ) : (
        <Button className="w-full" size="lg" disabled={!anzahl} onClick={umsetzen}>
          {anzahl ? `${anzahl} ${anzahl === 1 ? "Änderung" : "Änderungen"} umsetzen` : "Änderungen umsetzen"}
        </Button>
      )}

      {!!gestrichen.length && (
        <details className="text-sm">
          <summary className="cursor-pointer font-medium text-muted-foreground">Beim Einpassen gestrichen ({gestrichen.length})</summary>
          <ul className="mt-2 space-y-2">
            {gestrichen.map((x, i) => (
              <li key={i} className="flex items-start gap-2">
                <div className="flex-1">
                  <div className="text-muted-foreground">{x.titel}</div>
                  {x.text || <i>ganzer Eintrag</i>}
                </div>
                <Button
                  size="xs"
                  variant="secondary"
                  onClick={() =>
                    setAllg((a) => ({
                      ...a,
                      cv: `${a.cv?.trim() ? a.cv.trim() + "\n" : ""}${x.text ? `Bitte wieder aufnehmen (${x.titel}): „${x.text}“` : `Bitte den Eintrag „${x.titel}“ wieder aufnehmen.`}`,
                    }))
                  }
                >
                  Wieder rein
                </Button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}
