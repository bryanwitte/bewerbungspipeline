import { useEffect, useState } from "react"
import { Button } from "@/components/ui/button"

const schluessel = (id: string) => `cvpipe:hinweis:${id}`

/** Hebt einen Bereich beim ersten Mal hervor und erklärt ihn kurz. Der Rest der Seite wird so lange abgedunkelt. */
export function ErsterHinweis({ id, titel, text, zeigen = true, children }: { id: string; titel: string; text: string; zeigen?: boolean; children: React.ReactNode }) {
  const [offen, setOffen] = useState(() => localStorage.getItem(schluessel(id)) !== "1")
  const sichtbar = offen && zeigen
  const zu = () => {
    localStorage.setItem(schluessel(id), "1")
    setOffen(false)
  }
  useEffect(() => {
    if (!sichtbar) return
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") zu() }
    window.addEventListener("keydown", esc)
    return () => window.removeEventListener("keydown", esc)
  })
  return (
    <>
      {sichtbar && <div aria-hidden className="fixed inset-0 z-40 m-0! bg-[rgb(8_18_14/0.46)]" onClick={zu} />}
      <div className={sichtbar ? "relative z-50 rounded-2xl ring-2 ring-brand ring-offset-4 ring-offset-transparent" : undefined}>
        {sichtbar && (
          <div role="note" className="mb-3 flex flex-wrap items-center gap-x-6 gap-y-3 rounded-xl bg-card p-5 shadow-xl">
            <div className="min-w-0 flex-1 basis-64">
              <p className="font-semibold">{titel}</p>
              <p className="mt-1 text-[15px] leading-relaxed text-muted-foreground">{text}</p>
            </div>
            <Button onClick={zu}>Verstanden</Button>
          </div>
        )}
        {children}
      </div>
    </>
  )
}

export const INTERVIEW_HINWEIS = {
  id: "interview",
  titel: "So läuft das Interview",
  text: "Claude fragt, du erzählst, getippt oder per Mikrofon. Je ausführlicher, desto besser. Mit „Auswerten“ macht Claude daraus einen Vorschlag, den du prüfst und in deine Daten speicherst.",
}

/** Nach dem Auswerten zum Vorschlag springen. Er erscheint erst nach dem Nachladen, deshalb kurz darauf warten. */
export function zumVorschlag() {
  const ende = Date.now() + 3000
  const suchen = () => {
    const el = document.getElementById("vorschlag")
    if (el) el.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })
    else if (Date.now() < ende) requestAnimationFrame(suchen)
  }
  requestAnimationFrame(suchen)
}
