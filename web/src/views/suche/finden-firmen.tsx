import { useState } from "react"
import { X } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { entfernen, fehlertext, post } from "@/lib/api"
import { useDaten } from "@/lib/daten"
import { kurzUrl } from "@/lib/format"

type Firma = { id: string; name: string; karriere_url: string; ats?: string; hinweis?: string; quelle?: string; warum?: string }
const ATS: Record<string, string> = { greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", personio: "Personio", getro: "Getro" }

/** Firmen, deren Karriereseiten bei jedem Suchlauf mit abgefragt werden. */
export function Firmenliste() {
  const [auf, setAuf] = useState(false)
  const liste = useDaten<Firma[]>(auf ? "/api/suche/firmen" : null)
  const [name, setName] = useState("")
  const [url, setUrl] = useState("")

  const dazu = async (e: React.FormEvent) => {
    e.preventDefault()
    try {
      const f = await post<Firma>("/api/suche/firmen", { name, url })
      if (f.hinweis) toast.warning(f.hinweis)
      else toast.success(`${f.name} kommt beim nächsten Suchlauf mit`)
      setName("")
      setUrl("")
      void liste.neu()
    } catch (err) {
      toast.error(fehlertext(err))
    }
  }
  const weg = async (f: Firma) => {
    try {
      await entfernen(`/api/suche/firmen/${encodeURIComponent(f.id)}`)
      void liste.neu()
    } catch (err) {
      toast.error(fehlertext(err))
    }
  }

  if (!auf)
    return (
      <button className="mt-8 text-sm font-medium text-muted-foreground hover:text-foreground" onClick={() => setAuf(true)}>
        Firmen-Merkliste
      </button>
    )
  return (
    <section className="mt-8">
      <button className="text-sm font-medium text-muted-foreground hover:text-foreground" onClick={() => setAuf(false)}>
        Firmen-Merkliste ausblenden
      </button>
      <form onSubmit={dazu} className="mt-3 flex gap-2">
        <Input className="max-w-48" placeholder="Firma" value={name} onChange={(e) => setName(e.target.value)} />
        <Input type="url" placeholder="Karriereseite oder Jobboard" value={url} onChange={(e) => setUrl(e.target.value)} />
        <Button type="submit" variant="secondary" disabled={!name.trim() || !url.trim()}>
          Hinzufügen
        </Button>
      </form>
      <ul className="mt-3">
        {(liste.daten ?? []).map((f) => (
          <li key={f.id} className="group flex items-center gap-4 border-b py-2 text-[15px] last:border-b-0">
            <span className="w-44 truncate font-semibold" title={f.warum}>
              {f.name}
            </span>
            <span className={f.ats && !f.hinweis ? "w-24 text-sm text-brand-ink" : "w-24 text-sm text-warn"} title={f.hinweis}>
              {f.ats ? ATS[f.ats] ?? f.ats : "nicht abfragbar"}
            </span>
            <a href={f.karriere_url} target="_blank" rel="noopener" className="min-w-0 flex-1 truncate text-sm text-muted-foreground">
              {kurzUrl(f.karriere_url)}
            </a>
            <Button variant="ghost" size="icon-xs" className="opacity-0 group-hover:opacity-100" aria-label="Entfernen" onClick={() => weg(f)}>
              <X />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}
