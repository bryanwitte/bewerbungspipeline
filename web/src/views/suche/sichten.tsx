import { useCallback, useEffect, useMemo, useState } from "react"
import { ArrowDown, ArrowLeft, ArrowRight, ArrowUp, ExternalLink } from "lucide-react"
import { toast } from "sonner"
import { Fehler, Leer, Seite, Weiter } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { fehlertext, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { datum } from "@/lib/format"
import { ART_TEXT, QUELLE_TEXT, TYP_TEXT, slug, type Firmenprofil, type Treffer } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { Passung } from "@/components/passung"
import { Gemerkt } from "./sichten-gemerkt"

type Urteil = "like" | "top" | "dislike"
const URTEIL_TEXT: Record<Urteil, string> = { like: "Gemerkt", top: "Als Top gemerkt", dislike: "Aussortiert" }

export function Sichten({ arg }: { arg: string }) {
  const daten = useDaten<{ treffer: Treffer[] }>("/api/suche/treffer")
  const profile = useDaten<{ profile: Record<string, Firmenprofil> }>("/api/suche/firmenprofile")
  const [spaeter, setSpaeter] = useState<string[]>([])
  useBeiAenderung(daten.neu)

  const alle = daten.daten?.treffer ?? []
  const stapel = useMemo(() => {
    const offen = alle
      .filter((t) => t.status === "neu" && !t.urteil)
      .sort((a, b) => (b.bewertung?.passung ?? -1) - (a.bewertung?.passung ?? -1))
    return [...offen.filter((t) => !spaeter.includes(t.id)), ...spaeter.map((id) => offen.find((t) => t.id === id)).filter((t): t is Treffer => !!t)]
  }, [alle, spaeter])
  const gemerkt = alle.filter((t) => t.status === "gemerkt")

  const urteilen = useCallback(
    async (t: Treffer, u: Urteil | "") => {
      try {
        await put("/api/suche/treffer/urteil", { id: t.id, urteil: u, grund: "" })
        setSpaeter((s) => s.filter((id) => id !== t.id))
        geaendert()
        if (u)
          toast(URTEIL_TEXT[u], {
            description: titel(t),
            action: { label: "Rückgängig", onClick: () => void urteilen(t, "") },
          })
      } catch (e) {
        toast.error(fehlertext(e))
      }
    },
    [],
  )

  const t = stapel[0]
  useEffect(() => {
    if (!t || arg === "gemerkt") return
    const taste = (e: KeyboardEvent) => {
      if ((e.target as HTMLElement).closest("input, textarea, select, [contenteditable], [role=dialog]")) return
      const aktion: Record<string, () => void> = {
        ArrowLeft: () => urteilen(t, "dislike"),
        ArrowRight: () => urteilen(t, "like"),
        ArrowUp: () => urteilen(t, "top"),
        ArrowDown: () => setSpaeter((s) => [...s.filter((id) => id !== t.id), t.id]),
      }
      if (aktion[e.key]) {
        e.preventDefault()
        aktion[e.key]()
      }
    }
    window.addEventListener("keydown", taste)
    return () => window.removeEventListener("keydown", taste)
  }, [t, arg, urteilen])

  const reiter = (
    <div className="flex rounded-lg bg-muted p-1 text-sm font-medium">
      <a href="#sichten" className={cn("rounded-md px-3 py-1 no-underline", arg !== "gemerkt" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground")}>
        Offen <span className="tabular-nums opacity-50">{stapel.length}</span>
      </a>
      <a href="#sichten/gemerkt" className={cn("rounded-md px-3 py-1 no-underline", arg === "gemerkt" ? "bg-card text-foreground shadow-sm" : "text-muted-foreground")}>
        Gemerkt <span className="tabular-nums opacity-50">{gemerkt.length}</span>
      </a>
    </div>
  )

  if (arg === "gemerkt") return <Gemerkt treffer={gemerkt} reiter={reiter} />

  return (
    <Seite titel="Sichten" aktionen={reiter}>
      {daten.fehler && <Fehler>{daten.fehler}</Fehler>}
      {daten.daten && !t && (
        <>
          <Leer aktion={<Button variant="outline" asChild><a href="#finden">Neue Stellen suchen</a></Button>}>Alles gesichtet.</Leer>
          {!!gemerkt.length && <Weiter ziel="sichten/gemerkt" text="Gemerkte Stellen in den Ablauf" zahl={gemerkt.length} />}
        </>
      )}
      {t && <Karte t={t} profil={profile.daten?.profile[slug(t.firma)]} />}
      {t && (
        <div className="mt-5 grid grid-cols-4 gap-2">
          <Knopf taste={<ArrowLeft />} text="Passt nicht" onClick={() => urteilen(t, "dislike")} />
          <Knopf taste={<ArrowDown />} text="Später" onClick={() => setSpaeter((s) => [...s.filter((id) => id !== t.id), t.id])} />
          <Knopf taste={<ArrowRight />} text="Merken" onClick={() => urteilen(t, "like")} dunkel />
          <Knopf taste={<ArrowUp />} text="Top" onClick={() => urteilen(t, "top")} gruen />
        </div>
      )}
    </Seite>
  )
}

const titel = (t: Treffer) => (t.typ === "firma" ? t.firma : t.titel)

function Karte({ t, profil }: { t: Treffer; profil?: Firmenprofil }) {
  const b = t.bewertung
  const firma = t.typ === "firma"
  const meta = [firma ? "Initiativ" : t.firma, t.ort + (t.remote ? " · remote" : ""), ART_TEXT[t.art ?? ""], TYP_TEXT[b?.firmentyp ?? ""], t.veroeffentlicht && datum(t.veroeffentlicht)]
    .filter(Boolean)
    .join("  ·  ")
  return (
    <div key={t.id} className="animate-in rounded-2xl bg-card p-8 shadow-[0_0_0_1px_var(--border),0_12px_32px_-16px_rgb(0_0_0/0.12)] duration-200 fade-in slide-in-from-bottom-2">
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0">
          <h2 className="text-2xl leading-tight font-semibold">{titel(t)}</h2>
          <p className="mt-2 text-sm text-muted-foreground">{meta}</p>
        </div>
        <Passung wert={b?.passung} />
      </div>
      {b?.begruendung ? <p className="mt-6 text-[17px] leading-relaxed">{b.begruendung}</p> : <p className="mt-6 text-muted-foreground">Noch nicht bewertet.</p>}
      {(b?.bereich || b?.zeitraum === "passt_nicht") && (
        <div className="mt-4 flex flex-wrap gap-2 text-sm">
          {b?.bereich && <span className="rounded-md bg-muted px-2 py-0.5">{b.bereich}</span>}
          {b?.zeitraum === "passt_nicht" && <span className="rounded-md bg-destructive/10 px-2 py-0.5 text-destructive">Zeitraum passt nicht</span>}
        </div>
      )}
      {profil?.kurz && (
        <p className="mt-6 rounded-lg bg-muted px-4 py-3 text-sm">
          <span className="font-semibold">{profil.name}</span> {profil.kurz}
        </p>
      )}
      <div className="mt-6 flex flex-wrap gap-2">
        {t.quellen.map((q) => (
          <a key={q.url} href={q.url} target="_blank" rel="noopener" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
            {QUELLE_TEXT[q.quelle] ?? q.quelle} <ExternalLink className="size-3" />
          </a>
        ))}
      </div>
    </div>
  )
}

function Knopf({ taste, text, onClick, dunkel, gruen }: { taste: React.ReactNode; text: string; onClick: () => void; dunkel?: boolean; gruen?: boolean }) {
  return (
    <button
      onClick={onClick}
      className={cn(
        "flex h-14 items-center justify-center gap-2 rounded-xl text-[15px] font-semibold transition-all active:scale-[0.98] [&_svg]:size-4 [&_svg]:opacity-50",
        dunkel ? "bg-primary text-primary-foreground hover:bg-primary/90" : gruen ? "bg-brand text-white hover:bg-brand/90" : "bg-muted hover:bg-accent",
      )}
    >
      {taste}
      {text}
    </button>
  )
}
