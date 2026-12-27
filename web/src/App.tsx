import { lazy, Suspense, useEffect, useMemo, useState } from "react"
import { toast } from "sonner"
import { Befehle } from "@/components/befehle"
import { Kopf } from "@/components/kopf"
import { Toaster } from "@/components/ui/sonner"
import { TooltipProvider } from "@/components/ui/tooltip"
import { api } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import type { KiStatus } from "@/lib/typen"
import { gehe, scrollWiederherstellen, useRoute } from "@/lib/router"
import { Bewerbungen } from "@/views/bewerbungen"
import { Einrichten } from "@/views/einrichten"
import { Start } from "@/views/start"

// Nach einem neuen Build gibt es die alten Teildateien nicht mehr. Ein offener alter Tab lädt dann einmal neu statt weiß zu bleiben.
const NEU_GELADEN = "cvpipe:neu-geladen"
function nachladen<T>(laden: () => Promise<T>): Promise<T> {
  return laden().catch((e) => {
    if (!sessionStorage.getItem(NEU_GELADEN)) {
      sessionStorage.setItem(NEU_GELADEN, "1")
      location.reload()
    }
    throw e
  })
}
window.setTimeout(() => sessionStorage.removeItem(NEU_GELADEN), 10_000)

// Selten gebrauchte Ansichten laden erst beim Öffnen
const Bewerbung = lazy(() => nachladen(() => import("@/views/bewerbung")).then((m) => ({ default: m.Bewerbung })))
const Kontakte = lazy(() => nachladen(() => import("@/views/kontakte")).then((m) => ({ default: m.Kontakte })))
const Profil = lazy(() => nachladen(() => import("@/views/profil")).then((m) => ({ default: m.Profil })))
const Daten = lazy(() => nachladen(() => import("@/views/daten")).then((m) => ({ default: m.Daten })))
const Statistik = lazy(() => nachladen(() => import("@/views/statistik")).then((m) => ({ default: m.Statistik })))
const Einstellungen = lazy(() => nachladen(() => import("@/views/einstellungen")).then((m) => ({ default: m.Einstellungen })))
const Verbrauch = lazy(() => nachladen(() => import("@/views/verbrauch")).then((m) => ({ default: m.Verbrauch })))


const ANSICHTEN: Record<string, (arg: string, ki: KiStatus | null) => React.ReactNode> = {
  heute: (_, ki) => <Start ki={ki} />,
  einrichten: () => <Einrichten />,
  liste: (arg) => <Bewerbungen neu={arg === "neu"} />,
  b: (arg) => <Bewerbung id={arg} />,
  kontakte: (arg) => <Kontakte firma={arg} />,
  profil: () => <Profil />,
  daten: (arg) => <Daten auswahl={arg} />,
  statistik: () => <Statistik />,
  einstellungen: () => <Einstellungen />,
  verbrauch: () => <Verbrauch />,
}
// Alte Adressen. Stellensuche und Sichten sind vorerst aus, die Warteschlange liegt bei den Bewerbungen.
const UMLEITUNG: Record<string, string> = { warteschlange: "liste", finden: "liste", sichten: "liste", suche: "liste", interview: "profil" }

export default function App() {
  const route = useRoute()
  const [befehleOffen, setBefehleOffen] = useState(false)
  useTastenfolgen()
  const ki = useAnbieterwechsel()
  useLiveDaten(ki)

  useEffect(() => {
    if (UMLEITUNG[route.ansicht]) {
      const unter = route.arg.split("/")[0]
      const ziel = route.ansicht === "suche" ? ({ kontakte: "kontakte", profil: "profil" }[unter] ?? "liste") : UMLEITUNG[route.ansicht]
      location.replace(`#${ziel}`)
    } else if (!ANSICHTEN[route.ansicht]) location.replace("#heute")
    scrollWiederherstellen()
  }, [route.ansicht, route.arg])

  const aktionen = useMemo(
    () => [
      { text: "Neue Bewerbung aus Link", tun: () => gehe("liste/neu") },
      { text: "Links einreihen", tun: () => gehe("liste") },
    ],
    [],
  )

  return (
    <TooltipProvider delayDuration={300}>
      <Kopf route={route} befehle={() => setBefehleOffen(true)} ki={ki} />
      <main className="min-h-screen">
        <Suspense fallback={null}>{(ANSICHTEN[route.ansicht] ?? ANSICHTEN.heute)(route.arg, ki)}</Suspense>
      </main>
      <Befehle offen={befehleOffen} setOffen={setBefehleOffen} aktionen={aktionen} />
      <Toaster position="bottom-center" visibleToasts={4} />
    </TooltipProvider>
  )
}

// Dateiänderungen und Jobwechsel gelten auch außerhalb von Heute. Für Fristen und externe Änderungen
// gelegentlich still nachladen, ohne die Seite, den Scrollstand oder offene Eingaben zurückzusetzen.
function useLiveDaten(ki: KiStatus | null) {
  const jobs = ki?.jobs.map((j) => j.id).join()
  useEffect(() => {
    if (ki?.stand && !document.hidden) geaendert()
  }, [jobs, ki?.stand])
  useEffect(() => {
    const laden = () => { if (!document.hidden) geaendert() }
    const timer = window.setInterval(laden, 15000)
    document.addEventListener("visibilitychange", laden)
    window.addEventListener("focus", laden)
    window.addEventListener("pageshow", laden)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", laden)
      window.removeEventListener("focus", laden)
      window.removeEventListener("pageshow", laden)
    }
  }, [])
}

function useAnbieterwechsel() {
  const [ki, setKi] = useState<KiStatus | null>(null)
  useEffect(() => {
    const schluessel = "cvpipe:anbieterwechsel"
    let vorher = sessionStorage.getItem(schluessel)
    let beendet = false
    let timer: number

    async function pruefen() {
      try {
        const wechsel = await api<KiStatus>("/api/ki/anbieter")
        wechsel.modelle ??= []
        if (beendet) return
        wechsel.jobs ??= []
        wechsel.firmen ??= []
        setKi((alt) => JSON.stringify(alt) === JSON.stringify(wechsel) ? alt : wechsel)
        if (wechsel.id && wechsel.id !== vorher && (vorher !== null || wechsel.anbieter === "codex")) {
          toast.info(wechsel.meldung, { duration: 6500 })
        }
        vorher = wechsel.id
        sessionStorage.setItem(schluessel, vorher)
      } catch {
        if (!beendet) setKi(null)
      }
      if (!beendet) timer = window.setTimeout(pruefen, 1500)
    }

    void pruefen()
    return () => {
      beendet = true
      window.clearTimeout(timer)
    }
  }, [])
  return ki
}

/** Tastenfolgen: g h Heute, g b Bewerbungen, g k Kontakte, g d Daten (nicht in Eingabefeldern). */
function useTastenfolgen() {
  useEffect(() => {
    let g = 0
    const ziele: Record<string, string> = { h: "heute", b: "liste", k: "kontakte", d: "daten" }
    const taste = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (e.metaKey || e.ctrlKey || e.altKey || el.closest("input, textarea, select, [contenteditable]")) return
      if (e.key === "g") {
        g = Date.now()
        return
      }
      if (Date.now() - g < 1000 && ziele[e.key]) gehe(ziele[e.key])
      g = 0
    }
    window.addEventListener("keydown", taste)
    return () => window.removeEventListener("keydown", taste)
  }, [])
}
