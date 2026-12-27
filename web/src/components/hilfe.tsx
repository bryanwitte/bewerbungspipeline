import { useEffect, useLayoutEffect, useRef, useState } from "react"
import { CircleHelp, X } from "lucide-react"
import { Button } from "@/components/ui/button"
import { put } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import type { Ablauf } from "@/lib/typen"

type Station = { ziel: string; titel: string; text: string }

export function Rundgang({ fristen, sofort = false }: { fristen: Ablauf["fristen"]; sofort?: boolean }) {
  const [tour, setTour] = useState<Station[]>([])
  const [index, setIndex] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  const rahmen = useRef<HTMLDivElement>(null)
  const karte = useRef<HTMLDivElement>(null)
  const schritt = tour[index]
  const starten = () => {
    const stationen = [
      { ziel: "navigation", titel: "Deine Arbeitsbereiche", text: "Von links nach rechts findest du Heute, Bewerbungen, Kontakte, Profil und Daten, Statistik und Einstellungen. Mit der Lupe oder ⌘K suchst du und startest Aktionen." },
      { ziel: "modell", titel: "Welche KI arbeitet?", text: "Grün bedeutet aktiv. Wenn Claude sein Limit erreicht, kann Codex übernehmen. Ein Klick zeigt den Verbrauch." },
      { ziel: "zahlen", titel: "Dein Überblick", text: "Links siehst du offene Aufgaben und wartende Links. Rechts stehen die Bewerbungen der letzten sieben Tage und die Antwortquote inklusive Absagen." },
      { ziel: "links", titel: "Neue Stellen hinzufügen", text: "Füge pro Zeile einen Link ein. Erst einreihen, dann abarbeiten. Je Stelle erstellt die App deine Unterlagen und bereitet die Firma gleich mit vor: Kontakte recherchieren und für bis zu zwei Personen eine LinkedIn-Notiz mit maximal 300 Zeichen. Bricht etwas am Limit ab, macht die App später von selbst weiter." },
      { ziel: "aktiv", titel: "Gerade in Arbeit", text: "Hier siehst du den aktuellen Schritt je Firma. Du kannst währenddessen andere Aufgaben erledigen oder die Seite wechseln." },
      { ziel: "aufgaben", titel: "Was du selbst erledigst", text: "Öffne rechts die nächste Aufgabe. Kopiere deine Notiz, öffne LinkedIn und sende die Einladung selbst. Mit „Zurück“ kannst du hier den Versand bestätigen. Die App verschickt nichts automatisch." },
      { ziel: "aufgaben", titel: "Welcher Weg passt?", text: `Parallel heißt, dass du dich direkt bewerben und am selben Tag einen Kontakt anschreiben kannst. Bei „Kontakt zuerst“ wartest du bis zu ${fristen.kontakt_zuerst_tage} Tage, bei „Initiativ“ in der Regel ${fristen.initiativ_tage}. Über ⋯ änderst du den Weg.` },
      { ziel: "listen", titel: "Deine Firmen im Blick", text: "Hier findest du offene Vorbereitungen, laufende Fristen und die neuesten Bewerbungen. Bei einer Antwort pausiert die Firma. Über ⋯ kannst du sie fortsetzen oder beenden." },
    ]
    setIndex(0)
    setTour(stationen.filter((s) => ziel(s)))
    dialog.current?.showModal()
  }

  const beenden = () => {
    setTour([])
    // Hakt den Punkt in „Erste Schritte“ ab. Schlägt das fehl, bleibt er einfach offen.
    put("/api/einrichtung/rundgang").then(geaendert).catch(() => {})
  }
  // Aufruf über #heute/rundgang (Erste Schritte). Die Adresse danach zurücksetzen, damit ein zweiter Klick wieder startet.
  useEffect(() => {
    if (!sofort || dialog.current?.open) return
    starten()
    location.replace("#heute")
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sofort])

  useLayoutEffect(() => {
    if (!schritt) return
    const el = ziel(schritt) ?? ziel({ ziel: "links" })!
    const box = karte.current!
    const messen = () => {
      const r = el.getBoundingClientRect()
      const h = Math.min(r.height, Math.max(50, innerHeight - box.offsetHeight - 150))
      const oben = Math.max(8, Math.min(r.top, innerHeight - h - 8))
      Object.assign(rahmen.current!.style, {
        left: r.left - 5 + "px", top: oben - 5 + "px", width: r.width + 10 + "px", height: h + 10 + "px",
      })
      const y = oben + h + 20
      box.style.top = Math.max(10, y + box.offsetHeight < innerHeight - 8 ? y : oben - box.offsetHeight - 20) + "px"
      box.style.left = Math.max(12, Math.min(innerWidth - box.offsetWidth - 12, r.left + (r.width - box.offsetWidth) / 2)) + "px"
    }
    if (!el.closest(".fixed")) {
      const r = el.getBoundingClientRect()
      window.scrollBy({ top: r.top - Math.max(112, (innerHeight - box.offsetHeight - Math.min(140, r.height)) / 2), behavior: "instant" })
    }
    messen()
    const observer = new ResizeObserver(messen)
    observer.observe(document.body)
    observer.observe(el)
    window.addEventListener("resize", messen)
    window.addEventListener("scroll", messen)
    return () => {
      observer.disconnect()
      window.removeEventListener("resize", messen)
      window.removeEventListener("scroll", messen)
    }
  }, [schritt])

  return (
    <>
      <Button variant="ghost" size="icon" className="text-muted-foreground" aria-label="Rundgang starten" onClick={starten}>
        <CircleHelp className="size-5" />
      </Button>
      <dialog ref={dialog} aria-labelledby="tour-titel" onClose={beenden}
        onClick={(e) => { if (e.target === dialog.current) dialog.current.close() }}
        className="fixed inset-0 m-0 h-dvh max-h-none w-screen max-w-none overflow-hidden bg-transparent text-foreground backdrop:bg-transparent">
        <div ref={rahmen} className="pointer-events-none absolute rounded-xl ring-2 ring-brand" style={{ boxShadow: "0 0 0 200vmax rgb(8 18 14 / 0.46)" }} />
        <div ref={karte} className="absolute max-h-[60dvh] w-[min(22rem,calc(100vw-24px))] overflow-auto rounded-2xl bg-card p-5 shadow-xl">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium text-muted-foreground">{index + 1} von {tour.length}</span>
            <Button size="icon" variant="ghost" aria-label="Rundgang schließen" onClick={() => dialog.current?.close()}><X /></Button>
          </div>
          <div aria-live="polite">
            <h2 id="tour-titel" className="font-semibold">{schritt?.titel}</h2>
            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{schritt?.text}</p>
          </div>
          <div className="mt-5 flex justify-end gap-2">
            {index > 0 && <Button variant="ghost" size="sm" onClick={() => setIndex(index - 1)}>Zurück</Button>}
            <Button size="sm" onClick={() => index + 1 < tour.length ? setIndex(index + 1) : dialog.current?.close()}>
              {index + 1 < tour.length ? "Weiter" : "Fertig"}
            </Button>
          </div>
        </div>
      </dialog>
    </>
  )
}

function ziel({ ziel }: Pick<Station, "ziel">) {
  return document.querySelector<HTMLElement>(`[data-tour="${ziel}"]`)
}
