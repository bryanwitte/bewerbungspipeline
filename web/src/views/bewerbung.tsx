import { useCallback, useEffect, useState } from "react"
import { ArrowLeft, ArrowUpRight, Download, MoreHorizontal } from "lucide-react"
import { toast } from "sonner"
import { Fehler } from "@/components/seite"
import { AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent, AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle } from "@/components/ui/alert-dialog"
import { Button } from "@/components/ui/button"
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuSeparator, DropdownMenuTrigger } from "@/components/ui/dropdown-menu"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { api, entfernen, fehlertext, post, put } from "@/lib/api"
import { geaendert, useBeiAenderung } from "@/lib/daten"
import { datum } from "@/lib/format"
import { imHintergrund } from "@/lib/hintergrund"
import { gehe, vorigeAnsicht } from "@/lib/router"
import { cn } from "@/lib/utils"
import { Aenderungen } from "./bewerbung-aenderungen"
import { Mappe } from "./bewerbung-mappe"
import { FirmaReiter, KontaktReiter, PassungReiter, VerlaufReiter } from "./bewerbung-reiter"
import { DOKS, offene, type Anmerkung, type Detail, type Dok } from "./bewerbung-typen"
import { Vorschau } from "./bewerbung-vorschau"
import { Firmenlogo } from "@/components/firmenlogo"

const REITER = [
  ["aenderungen", "Ändern"],
  ["passung", "Passung"],
  ["kontakt", "Kontakt"],
  ["firma", "Firma"],
  ["verlauf", "Verlauf"],
] as const
type Reiter = (typeof REITER)[number][0]

export function Bewerbung({ id }: { id: string }) {
  const [vonHeute] = useState(() => vorigeAnsicht() === "heute")
  const [d, setD] = useState<Detail | null>(null)
  const [fehler, setFehler] = useState("")
  const [version, setVersion] = useState<number | null>(null)
  const [dok, setDok] = useState<Dok>("cv")
  const [reiter, setReiter] = useState<Reiter>("aenderungen")
  const [mappe, setMappe] = useState(false)
  const [loeschen, setLoeschen] = useState(false)
  const enc = encodeURIComponent(id)

  const laden = useCallback(async () => {
    try {
      setD(await api<Detail>(`/api/bewerbungen/${enc}${version ? `?version=${version}` : ""}`))
      setFehler("")
    } catch (e) {
      setFehler(fehlertext(e))
    }
  }, [enc, version])
  useEffect(() => {
    void laden()
  }, [laden])
  useBeiAenderung(laden)

  if (fehler)
    return (
      <div className="mx-auto max-w-4xl px-8 pt-28">
        <Fehler>{fehler}</Fehler>
      </div>
    )
  if (!d) return null
  const m = d.meta
  const aktuell = d.version === m.version
  const job = (titel: string, pfad: string, body?: unknown, methode: "post" | "put" = "post") =>
    imHintergrund(titel, pfad, body ?? {}, () => `${titel}: fertig`, methode === "put" ? "PUT" : "POST")
  const status = async (s: string) => {
    try {
      await put(`/api/bewerbungen/${enc}/status`, { status: s })
      toast.success(d.status_liste[s])
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }

  return (
    <div className="mx-auto w-full max-w-[90rem] px-8 pt-24 pb-24">
      <header className="mb-6 flex items-end justify-between gap-6">
        <div className="min-w-0">
          <a
            href={vonHeute ? "#heute" : "#liste"}
            onClick={(e) => {
              if (!vonHeute) return
              e.preventDefault()
              history.back()
            }}
            className="mb-3 inline-flex items-center gap-1 text-sm text-muted-foreground no-underline hover:text-foreground"
          >
            <ArrowLeft className="size-3.5" /> {vonHeute ? "Heute" : "Bewerbungen"}
          </a>
          <div className="flex min-w-0 items-center gap-4">
            <Firmenlogo bid={id} firma={m.firma} groesse="lg" />
            <h1 className="min-w-0 truncate pb-1 text-[2.2rem] leading-tight font-semibold" title={m.firma}>{m.firma}</h1>
          </div>
          <p className="mt-2 truncate text-muted-foreground">
            {m.rolle} · {(m.sprache || "").toUpperCase()} · {datum(m.erstellt)}
            {m.quelle && (
              <>
                {" · "}
                <a href={m.quelle} target="_blank" rel="noopener" className="text-muted-foreground">
                  Anzeige
                </a>
              </>
            )}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          <Select value={m.status} onValueChange={status}>
            <SelectTrigger className="w-44">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {Object.entries(d.status_liste).map(([k, v]) => (
                <SelectItem key={k} value={k}>
                  {v}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          {m.formular && (
            <Button variant="secondary" asChild>
              <a href={m.formular} target="_blank" rel="noopener">
                Formular <ArrowUpRight />
              </a>
            </Button>
          )}
          {m.mail?.datei && (
            <Button variant="secondary" onClick={() => post(`/api/bewerbungen/${enc}/mail/oeffnen`).catch((e) => toast.error(fehlertext(e)))}>
              Mail öffnen
            </Button>
          )}
          <Button size="lg" className="h-10" onClick={() => setMappe(true)}>
            Mappe exportieren
          </Button>
          <DropdownMenu>
            <DropdownMenuTrigger asChild>
              <Button variant="ghost" size="icon" aria-label="Mehr">
                <MoreHorizontal />
              </Button>
            </DropdownMenuTrigger>
            <DropdownMenuContent align="end" className="w-64">
              <DropdownMenuItem onSelect={() => post(`/api/bewerbungen/${enc}/oeffnen`)}>Ordner öffnen</DropdownMenuItem>
              <DropdownMenuItem onSelect={() => job("Mail-Entwurf", `/api/bewerbungen/${enc}/mail`).then(() => post(`/api/bewerbungen/${enc}/mail/oeffnen`).catch(() => {}))}>
                {m.mail?.datei ? "Mail-Entwurf neu erstellen" : "Mail-Entwurf erstellen"}
              </DropdownMenuItem>
              <DropdownMenuItem
                onSelect={() =>
                  post(`/api/bewerbungen/${enc}/neu-rendern`)
                    .then(() => {
                      toast.success("Word und PDF neu erzeugt")
                      geaendert()
                    })
                    .catch((e) => toast.error(fehlertext(e)))
                }
              >
                Word und PDF neu erzeugen
              </DropdownMenuItem>
              <DropdownMenuItem onSelect={() => job("Komplett neu", `/api/bewerbungen/${enc}/neu-erstellen`)}>Komplett neu erstellen</DropdownMenuItem>
              <DropdownMenuSeparator />
              <DropdownMenuItem variant="destructive" onSelect={() => setLoeschen(true)}>
                In den Papierkorb
              </DropdownMenuItem>
            </DropdownMenuContent>
          </DropdownMenu>
        </div>
      </header>

      <div className="grid grid-cols-[minmax(0,1fr)_24rem] items-start gap-8">
        <section className="min-w-0">
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <div className="flex rounded-lg bg-muted p-1 text-sm font-medium">
              {DOKS.map(([k, t]) => {
                const n = offene(d, k).length
                return (
                  <button key={k} onClick={() => setDok(k)} className={cn("rounded-md px-3 py-1", dok === k ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground")}>
                    {t}
                    {!!n && <span className="ml-1.5 rounded-full bg-foreground px-1.5 text-[11px] text-background">{n}</span>}
                  </button>
                )
              })}
            </div>
            <span className="flex-1" />
            <DokLeiste d={d} dok={dok} setVersion={setVersion} job={job} />
          </div>
          {dok === "cv" && !aktuell && (
            <div className="mb-3 flex items-center gap-3 rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">
              <span className="flex-1">Ältere Version, nur zum Ansehen.</span>
              <Button
                size="xs"
                variant="outline"
                onClick={() =>
                  put(`/api/bewerbungen/${enc}/version`, { version: d.version })
                    .then(() => {
                      setVersion(null)
                      toast.success(`Weiter mit Version ${d.version}`)
                    })
                    .catch((e) => toast.error(fehlertext(e)))
                }
              >
                Mit v{d.version} weiterarbeiten
              </Button>
              <Button size="xs" variant="ghost" onClick={() => setVersion(null)}>
                Zur aktuellen
              </Button>
            </div>
          )}
          {dok === "anschreiben" && !d.anschreiben ? (
            <div className="rounded-xl bg-muted p-8">
              <p className="mb-4 font-semibold">Noch kein Anschreiben.</p>
              <KontaktReiter d={d} neuLaden={laden} />
            </div>
          ) : (
            <Vorschau d={d} dok={dok} nurLesen={dok === "cv" && !aktuell} setAnmerkungen={(a: Anmerkung[]) => setD({ ...d, anmerkungen: a })} neuLaden={laden} />
          )}
        </section>

        <aside className="sticky top-20 max-h-[calc(100vh-6rem)] overflow-y-auto rounded-xl bg-card p-4 shadow-[0_0_0_1px_var(--border)]">
          <div className="mb-4 flex rounded-lg bg-muted p-1 text-[13px] font-medium">
            {REITER.map(([k, t]) => (
              <button key={k} onClick={() => setReiter(k)} className={cn("flex-1 rounded-md py-1", reiter === k ? "bg-card shadow-sm" : "text-muted-foreground hover:text-foreground")}>
                {t}
                {k === "aenderungen" && !!offene(d).length && <span className="ml-1 tabular-nums opacity-50">{offene(d).length}</span>}
              </button>
            ))}
          </div>
          {reiter === "aenderungen" && <Aenderungen d={d} setDok={setDok} setAnmerkungen={(a) => setD({ ...d, anmerkungen: a })} neuLaden={laden} />}
          {reiter === "passung" && <PassungReiter d={d} />}
          {reiter === "kontakt" && <KontaktReiter d={d} neuLaden={laden} />}
          {reiter === "firma" && <FirmaReiter bid={id} />}
          {reiter === "verlauf" && <VerlaufReiter d={d} />}
        </aside>
      </div>

      {mappe && <Mappe d={d} offen={mappe} setOffen={setMappe} neuLaden={laden} />}
      <AlertDialog open={loeschen} onOpenChange={setLoeschen}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle>{m.firma} in den Papierkorb?</AlertDialogTitle>
            <AlertDialogDescription>Der Ordner landet in bewerbungen/_papierkorb.</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel>Abbrechen</AlertDialogCancel>
            <AlertDialogAction
              onClick={() =>
                entfernen(`/api/bewerbungen/${enc}`)
                  .then(() => {
                    geaendert()
                    gehe("liste")
                  })
                  .catch((e) => toast.error(fehlertext(e)))
              }
            >
              Papierkorb
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  )
}

/** Version, Sprache, Foto und Downloads des gerade gezeigten Dokuments. */
function DokLeiste({ d, dok, setVersion, job }: { d: Detail; dok: Dok; setVersion: (v: number | null) => void; job: (t: string, p: string, b?: unknown, m?: "post" | "put") => Promise<unknown> }) {
  const m = d.meta
  const enc = encodeURIComponent(m.id)
  const av = m.anschreiben_version
  const foto = m.foto === true ? "an" : m.foto === false ? "aus" : "std"
  const klein = "h-8 w-auto border-0 bg-muted shadow-none text-sm"
  if (dok === "email") return null
  if (dok === "anschreiben" && !d.anschreiben) return null
  return (
    <>
      {dok === "cv" && d.versionen.length > 1 && (
        <Select value={String(d.version)} onValueChange={(v) => setVersion(+v === m.version ? null : +v)}>
          <SelectTrigger size="sm" className={klein}>
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {[...d.versionen].reverse().map((v) => (
              <SelectItem key={v} value={String(v)}>
                Version {v}
                {m.basis?.[v] ? ` (aus ${m.basis[v]})` : ""}
                {v === m.version ? " · aktuell" : ""}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      )}
      <Select value={m.sprache === "en" ? "en" : "de"} onValueChange={(s) => job(s === "de" ? "Auf Deutsch übertragen" : "Auf Englisch übertragen", `/api/bewerbungen/${enc}/sprache`, { sprache: s }, "put")}>
        <SelectTrigger size="sm" className={klein}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="de">Deutsch</SelectItem>
          <SelectItem value="en">Englisch</SelectItem>
        </SelectContent>
      </Select>
      <Select value={foto} onValueChange={(v) => job("Foto", `/api/bewerbungen/${enc}/foto`, { foto: v === "std" ? null : v === "an" }, "put")}>
        <SelectTrigger size="sm" className={klein}>
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          <SelectItem value="std">Foto: Standard ({d.foto_standard ? "an" : "aus"})</SelectItem>
          <SelectItem value="an">Foto an</SelectItem>
          <SelectItem value="aus">Foto aus</SelectItem>
        </SelectContent>
      </Select>
      <Button variant="ghost" size="sm" asChild>
        <a href={dok === "cv" ? `/dateien/${enc}/v${d.version}.docx` : `/dateien/${enc}/anschreiben_v${av}.docx`}>
          <Download /> Word
        </a>
      </Button>
      {(dok === "cv" ? d.pdf : d.anschreiben_pdf) && (
        <Button variant="ghost" size="sm" asChild>
          <a href={dok === "cv" ? `/dateien/${enc}/v${d.version}.pdf` : `/dateien/${enc}/anschreiben_v${av}.pdf`} target="_blank" rel="noopener">
            PDF <ArrowUpRight />
          </a>
        </Button>
      )}
    </>
  )
}
