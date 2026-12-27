import { useState } from "react"
import { Search } from "lucide-react"
import { Fehler, Leer } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { datum } from "@/lib/format"
import { imHintergrund } from "@/lib/hintergrund"
import { gehe } from "@/lib/router"
import { cn } from "@/lib/utils"
import { KontaktKarte } from "./kontakte-karte"
import type { FirmaVoll, KontakteDaten } from "./kontakte-typen"

/** Ansprechpartner je Firma: links die Firmen, rechts die Personen mit je einem nächsten Schritt. */
export function Kontakte({ firma }: { firma: string }) {
  const k = useDaten<KontakteDaten>("/api/suche/kontakte")
  useBeiAenderung(k.neu)
  const [suche, setSuche] = useState("")
  const firmen = k.daten?.firmen ?? []
  const f = firmen.find((x) => x.id === firma) ?? (firma ? undefined : firmen[0])

  const recherche = async (name: string, treffer_id?: string) => {
    if (!name.trim()) return
    const r = await imHintergrund<FirmaVoll>(`Kontakte bei ${name}`, "/api/suche/kontakte/recherche", { firma: name.trim(), treffer_id }, (x) => `${x.kontakte.length} Kontakte bei ${x.name}`)
    if (r) gehe(`kontakte/${r.id}`)
    setSuche("")
  }

  return (
    <div className="mx-auto grid w-full max-w-6xl grid-cols-1 gap-6 px-4 pt-28 pb-24 md:grid-cols-[15rem_minmax(0,1fr)] md:gap-8 md:px-8">
      <aside>
        <h1 className="mb-5 text-[2.4rem] leading-none font-semibold">Kontakte</h1>
        <form
          className="mb-4 flex gap-1"
          onSubmit={(e) => {
            e.preventDefault()
            void recherche(suche)
          }}
        >
          <Input placeholder="Firma recherchieren" value={suche} onChange={(e) => setSuche(e.target.value)} />
          <Button type="submit" size="icon" variant="secondary" disabled={!suche.trim()} aria-label="Recherchieren">
            <Search />
          </Button>
        </form>
        <ul className="max-h-40 space-y-0.5 overflow-y-auto md:max-h-none">
          {firmen.map((x) => {
            const nach = x.kontakte.filter((y) => y.nachfassen).length
            return (
              <li key={x.id}>
                <a
                  href={`#kontakte/${x.id}`}
                  className={cn("flex items-center justify-between gap-3 rounded-lg px-3 py-2 text-sm text-foreground no-underline", f?.id === x.id ? "bg-primary text-primary-foreground" : "hover:bg-muted")}
                >
                  <span className="min-w-0 truncate font-medium">{x.name}</span>
                  {nach ? <span className="shrink-0 rounded bg-warn px-1.5 text-xs text-white">{nach}</span> : <span className="shrink-0 text-xs opacity-50">{x.kontakte.length}</span>}
                </a>
              </li>
            )
          })}
        </ul>
      </aside>

      <section className="min-w-0 pt-1">
        {k.fehler && <Fehler>{k.fehler}</Fehler>}
        {k.daten && !firmen.length && <Leer>Noch keine Kontakte. Links eine Firma eintippen.</Leer>}
        {k.daten && firma && !f && (
          <Leer aktion={<Button onClick={() => recherche(firma.replace(/-/g, " "))}>Kontakte recherchieren</Button>}>Zu dieser Firma gibt es noch keine Kontakte.</Leer>
        )}
        {f && k.daten && <Firma f={f} d={k.daten} recherche={recherche} />}
      </section>
    </div>
  )
}

function Firma({ f, d, recherche }: { f: FirmaVoll; d: KontakteDaten; recherche: (n: string) => void }) {
  return (
    <>
      <div className="mb-2 flex items-end justify-between gap-4">
        <h2 className="text-2xl font-semibold">{f.name}</h2>
        <Button variant="ghost" size="sm" className="text-muted-foreground" onClick={() => recherche(f.name)}>
          Neu recherchieren
        </Button>
      </div>
      <p className="text-sm text-muted-foreground">
        {f.domain ? `@${f.domain}` : "Domain unbekannt"}
        {f.muster ? ` · meist ${f.muster.replace("{first}", "vorname").replace("{last}", "nachname").replace("{f}", "v").replace("{l}", "n")}` : ""} · {datum(f.recherche)}
      </p>
      {f.hinweise && <p className="mt-3 text-[15px]">{f.hinweise}</p>}
      <div className="mt-6 space-y-3">
        {f.kontakte.map((k) => (
          <KontaktKarte key={k.id} f={f} k={k} d={d} />
        ))}
        {!f.kontakte.length && <Leer>Keine Kontakte gefunden.</Leer>}
      </div>
      <details className="mt-6 text-sm">
        <summary className="cursor-pointer font-medium text-muted-foreground">Selbst auf LinkedIn suchen</summary>
        <div className="mt-2 flex flex-wrap gap-2">
          {f.linkedin_suchen?.map((s) => (
            <a key={s.url} href={s.url} rel="noreferrer" className="rounded-md bg-muted px-2 py-1 text-foreground no-underline hover:bg-accent">
              {s.titel.split(": ").pop()}
            </a>
          ))}
        </div>
      </details>
    </>
  )
}
