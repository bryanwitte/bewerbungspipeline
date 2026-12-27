import { useState } from "react"
import { Fehler } from "@/components/seite"
import { useDaten } from "@/lib/daten"
import { cn } from "@/lib/utils"
import type { Vorschau } from "./bewerbung-typen"

type Dok = "cv" | "anschreiben"

/** Kurze Ansicht von Lebenslauf und Anschreiben als Seitenbilder, zum Prüfen ohne die Seite zu wechseln. */
export function PdfVorschau({ bid }: { bid: string }) {
  const enc = encodeURIComponent(bid)
  const cv = useDaten<Vorschau>(`/api/bewerbungen/${enc}/vorschau?dok=cv`)
  const brief = useDaten<Vorschau>(`/api/bewerbungen/${enc}/vorschau?dok=anschreiben`)
  const [dok, setDok] = useState<Dok>("cv")
  const v = dok === "cv" ? cv : brief
  const mitBrief = !!brief.daten?.pdf

  return (
    <div className="mt-3">
      {mitBrief && (
        <div className="mb-3 flex w-fit gap-1 rounded-lg bg-muted p-1 text-sm font-medium">
          {(["cv", "anschreiben"] as const).map((d) => (
            <button
              key={d}
              onClick={() => setDok(d)}
              className={cn("rounded-md px-3 py-1 transition-colors", d === dok ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}
            >
              {d === "cv" ? "Lebenslauf" : "Anschreiben"}
            </button>
          ))}
        </div>
      )}
      {v.fehler && <Fehler>{v.fehler}</Fehler>}
      {!v.daten && !v.fehler && <div className="aspect-[1/1.414] w-full animate-pulse rounded-lg bg-muted" />}
      {v.daten && !v.daten.seiten?.length && (
        <p className="rounded-lg bg-muted px-3 py-2 text-sm text-muted-foreground">{v.daten.fehler || "Noch kein PDF vorhanden."}</p>
      )}
      <div className="space-y-3">
        {v.daten?.seiten?.map((s, i) => (
          <img
            key={s.bild}
            src={`/vorschau/${enc}/${encodeURIComponent(s.bild)}`}
            alt={`${dok === "cv" ? "Lebenslauf" : "Anschreiben"}, Seite ${i + 1}`}
            className="w-full rounded-lg bg-white shadow-[0_0_0_1px_var(--border)]"
            style={{ aspectRatio: `${s.breite} / ${s.hoehe}` }}
          />
        ))}
      </div>
    </div>
  )
}
