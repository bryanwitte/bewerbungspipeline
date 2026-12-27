import { useState } from "react"
import { toast } from "sonner"
import { Leer, Seite, Weiter } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { fehlertext, post, put } from "@/lib/api"
import { geaendert, useDaten } from "@/lib/daten"
import type { Ablauf, Treffer } from "@/lib/typen"
import { slug } from "@/lib/typen"
import { Passung } from "@/components/passung"

/** Gemerkte Stellen: jede mit einem Klick in den Ablauf (Kaltmail und Bewerbung nach Plan). */
export function Gemerkt({ treffer, reiter }: { treffer: Treffer[]; reiter: React.ReactNode }) {
  const ablauf = useDaten<Ablauf>("/api/ablauf")
  const [laeuft, setLaeuft] = useState(false)
  const imAblauf = new Set((ablauf.daten?.firmen ?? []).filter((f) => !f.beendet).map((f) => f.id))
  const sortiert = [...treffer].sort((a, b) => (b.urteil === "top" ? 1 : 0) - (a.urteil === "top" ? 1 : 0) || (b.bewertung?.passung ?? 0) - (a.bewertung?.passung ?? 0))
  const offen = sortiert.filter((t) => !imAblauf.has(slug(t.firma)))
  const drin = sortiert.filter((t) => imAblauf.has(slug(t.firma)))

  const starten = async (liste: Treffer[]) => {
    setLaeuft(true)
    let ok = 0
    for (const t of liste) {
      try {
        await post("/api/ablauf/start", { firma: t.firma, treffer_id: t.id })
        ok++
      } catch (e) {
        toast.error(`${t.firma}: ${fehlertext(e)}`)
      }
    }
    setLaeuft(false)
    if (ok) toast.success(ok === 1 ? `${liste[0].firma} ist im Ablauf` : `${ok} Firmen im Ablauf`)
    geaendert()
    void ablauf.neu()
  }
  const entfernen = async (t: Treffer) => {
    try {
      await put("/api/suche/treffer/urteil", { id: t.id, urteil: "dislike", grund: "" })
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }

  return (
    <Seite
      titel="Sichten"
      aktionen={
        <>
          {reiter}
          {offen.length > 1 && (
            <Button disabled={laeuft} onClick={() => starten(offen)}>
              Alle {offen.length} starten
            </Button>
          )}
        </>
      }
    >
      {!treffer.length && <Leer>Noch nichts gemerkt.</Leer>}
      <ul className="space-y-2">
        {offen.map((t) => (
          <Zeile key={t.id} t={t}>
            <Button variant="ghost" size="sm" className="text-muted-foreground opacity-0 group-hover:opacity-100" onClick={() => entfernen(t)}>
              Entfernen
            </Button>
            <Button size="sm" disabled={laeuft} onClick={() => starten([t])}>
              Ablauf starten
            </Button>
          </Zeile>
        ))}
      </ul>
      {!!drin.length && (
        <>
          <h2 className="mt-10 mb-3 text-[15px] font-semibold">
            Im Ablauf <span className="font-normal text-muted-foreground">{drin.length}</span>
          </h2>
          <ul className="space-y-2 opacity-70">
            {drin.map((t) => (
              <Zeile key={t.id} t={t}>
                <span className="text-sm text-brand-ink">läuft</span>
              </Zeile>
            ))}
          </ul>
        </>
      )}
      {!!drin.length && <Weiter ziel="heute" text="Weiter zu Heute" />}
    </Seite>
  )
}

function Zeile({ t, children }: { t: Treffer; children: React.ReactNode }) {
  return (
    <li className="group flex items-center gap-4 rounded-xl bg-card px-4 py-3 shadow-[0_0_0_1px_var(--border)]">
      <Passung wert={t.bewertung?.passung} klein />
      <div className="min-w-0 flex-1">
        <div className="truncate font-semibold">
          {t.urteil === "top" && <span className="mr-2 rounded bg-brand px-1.5 py-0.5 text-xs text-white">Top</span>}
          {t.typ === "firma" ? t.firma : t.titel}
        </div>
        <div className="truncate text-sm text-muted-foreground">{t.typ === "firma" ? `Initiativ · ${t.ort}` : `${t.firma} · ${t.ort}`}</div>
      </div>
      {children}
    </li>
  )
}
