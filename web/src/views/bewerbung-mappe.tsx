import { useState } from "react"
import { toast } from "sonner"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { fehlertext, jobStarten, put } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import { DOKART, type Detail } from "./bewerbung-typen"

type Ergebnis = { datei: string; groesse: number; fehlend?: string[] }
const SPRACHE: Record<string, string> = { de: "Deutsch", en: "Englisch" }

/** Bewerbungsmappe als ein PDF: Anschreiben, Lebenslauf, Anlagen. Danach direkt „Abgeschickt“. */
export function Mappe({ d, offen, setOffen, neuLaden }: { d: Detail; offen: boolean; setOffen: (o: boolean) => void; neuLaden: () => void }) {
  const m = d.meta
  const enc = encodeURIComponent(m.id)
  const [mitAn, setMitAn] = useState(Boolean(d.anschreiben))
  const [mitCv, setMitCv] = useState(true)
  const [cvV, setCvV] = useState(String(m.version))
  const [anV, setAnV] = useState(String(m.anschreiben_version ?? ""))
  const [anlagen, setAnlagen] = useState<Set<string>>(() => new Set(d.mappe_vorschlag ?? []))
  const [sprachen, setSprachen] = useState<Record<string, string>>(() =>
    Object.fromEntries(d.dokumente.filter((x) => x.sprachteile?.length).map((x) => [x.id, d.mappe_sprachen?.[x.id] ?? (x.sprachteile!.some((t) => t.sprache === m.sprache) ? m.sprache : "alle")])),
  )
  const [zeile, setZeile] = useState(d.anschreiben?.anlagenzeile ?? d.anlagenzeile_standard ?? true)
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const [r, setR] = useState<Ergebnis | null>(null)

  const los = async () => {
    setSchritte([])
    setR(null)
    try {
      setR(
        await jobStarten<Ergebnis>(
          `/api/bewerbungen/${enc}/mappe`,
          {
            anlagen: [...anlagen].map((id) => (sprachen[id] ? `${id}@${sprachen[id]}` : id)),
            mit_anschreiben: mitAn,
            mit_lebenslauf: mitCv,
            cv_version: d.versionen.length > 1 ? +cvV : null,
            anschreiben_version: (d.anschreiben_versionen?.length ?? 0) > 1 ? +anV : null,
            anlagenzeile: d.anschreiben ? zeile : null,
          },
          setSchritte,
        ),
      )
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
  }
  const abgeschickt = async () => {
    try {
      await put(`/api/bewerbungen/${enc}/status`, { status: "abgeschickt" })
      toast.success("Abgeschickt")
      geaendert()
      setOffen(false)
      neuLaden()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const umschalten = (id: string) => setAnlagen((s) => (s.has(id) ? new Set([...s].filter((x) => x !== id)) : new Set([...s, id])))
  const url = r ? `/dateien/${enc}/${encodeURIComponent(r.datei)}` : ""
  const mb = r ? r.groesse / 1048576 : 0

  return (
    <Dialog open={offen} onOpenChange={(o) => !schritte && setOffen(o)}>
      <DialogContent className="sm:max-w-lg">
        <DialogHeader>
          <DialogTitle className="text-xl font-semibold">Bewerbungsmappe</DialogTitle>
        </DialogHeader>
        <div className="space-y-1">
          <Zeile an={mitAn} setAn={setMitAn} aus={!d.anschreiben} titel="Anschreiben">
            <Version liste={d.anschreiben_versionen ?? []} wert={anV} setWert={setAnV} />
          </Zeile>
          <Zeile an={mitCv} setAn={setMitCv} titel="Lebenslauf">
            <Version liste={d.versionen} wert={cvV} setWert={setCvV} />
          </Zeile>
          <div className="pt-3 pb-1 text-xs font-semibold text-muted-foreground uppercase">Anlagen</div>
          {!d.dokumente.length && <p className="text-sm text-muted-foreground">Keine Dokumente. Unter Daten hinzufügen.</p>}
          {d.dokumente.map((x) => (
            <Zeile key={x.id} an={anlagen.has(x.id)} setAn={() => umschalten(x.id)} titel={x.titel} unter={`${DOKART[x.art] ?? x.art}${(d.mappe_vorschlag ?? []).includes(x.id) ? " · empfohlen" : ""}`}>
              {x.sprachteile?.length ? (
                <Select value={sprachen[x.id]} onValueChange={(v) => setSprachen((s) => ({ ...s, [x.id]: v }))}>
                  <SelectTrigger size="sm" className="w-auto">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {x.sprachteile.map((t) => (
                      <SelectItem key={t.sprache} value={t.sprache}>
                        {SPRACHE[t.sprache] ?? t.sprache}
                      </SelectItem>
                    ))}
                    <SelectItem value="alle">Alle Sprachen</SelectItem>
                  </SelectContent>
                </Select>
              ) : null}
            </Zeile>
          ))}
          {d.anschreiben && (
            <label className="flex items-center gap-3 pt-3 text-sm">
              <Checkbox checked={zeile} onCheckedChange={(c) => setZeile(c === true)} />
              Zeile „Anlagen“ im Anschreiben
            </label>
          )}
        </div>
        {schritte && <JobZeilen schritte={schritte} />}
        {r && (
          <div className="rounded-lg bg-brand-soft p-3 text-sm">
            <div className="font-semibold">{r.datei}</div>
            <div className={mb > 5 ? "text-warn" : "text-muted-foreground"}>
              {mb.toFixed(1)} MB{mb > 5 ? ", manche Portale nehmen nur bis 5 MB" : ""}
              {r.fehlend?.length ? `, ${r.fehlend.length} Anlagen fehlen` : ""}
            </div>
          </div>
        )}
        <DialogFooter>
          {r ? (
            <>
              <Button variant="secondary" asChild>
                <a href={url} target="_blank" rel="noopener">
                  Ansehen
                </a>
              </Button>
              <Button variant="secondary" asChild>
                <a href={url} download>
                  Herunterladen
                </a>
              </Button>
              {m.status === "entwurf" && (
                <Button className="bg-brand text-white hover:bg-brand/90" onClick={abgeschickt}>
                  Abgeschickt
                </Button>
              )}
            </>
          ) : (
            <Button disabled={!!schritte || (!mitAn && !mitCv && !anlagen.size)} onClick={los}>
              PDF erstellen
            </Button>
          )}
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

function Zeile({ an, setAn, aus, titel, unter, children }: { an: boolean; setAn: (a: boolean) => void; aus?: boolean; titel: string; unter?: string; children?: React.ReactNode }) {
  return (
    <label className={`flex items-center gap-3 rounded-lg px-2 py-1.5 hover:bg-muted ${aus ? "opacity-50" : ""}`}>
      <Checkbox checked={an && !aus} disabled={aus} onCheckedChange={(c) => setAn(c === true)} />
      <span className="min-w-0 flex-1">
        <span className="block truncate text-sm font-medium">{titel}</span>
        {unter && <span className="block text-xs text-muted-foreground">{unter}</span>}
      </span>
      {children}
    </label>
  )
}

function Version({ liste, wert, setWert }: { liste: number[]; wert: string; setWert: (v: string) => void }) {
  if (liste.length < 2) return liste.length ? <span className="text-xs text-muted-foreground">v{liste[0]}</span> : null
  return (
    <Select value={wert} onValueChange={setWert}>
      <SelectTrigger size="sm" className="w-auto">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {[...liste].reverse().map((v) => (
          <SelectItem key={v} value={String(v)}>
            v{v}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}
