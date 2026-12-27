import { useEffect, useState } from "react"
import { AppWindow, Loader2, RotateCcw, Sparkles } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { fehlertext, jobStarten } from "@/lib/api"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { imHintergrund } from "@/lib/hintergrund"

type Stand = {
  status?: "wartet" | "laeuft" | "bereit" | "login" | "pruefung" | "kein_formular" | "fehler"
  ausgefuellt?: number
  felder?: number
  pruefen?: string[]
  gelernt?: number
  hinweis?: string
  offen?: boolean
}

/** Formular der Stelle: füllt sich meist schon von selbst im Hintergrund aus (Einstellung). „Formular öffnen“ zeigt es
 *  in einem eigenen Chromium-Fenster, ausgefüllt aus den gemerkten Antworten. Abschicken bleibt beim Bewerber. */
export function FormularKnopf({ bid }: { bid: string }) {
  const pfad = `/api/bewerbungen/${encodeURIComponent(bid)}/formular`
  const stand = useDaten<Stand>(pfad)
  const [laeuft, setLaeuft] = useState<"" | "fuellen" | "oeffnen">("")
  useBeiAenderung(stand.neu)
  const s = stand.daten ?? {}
  const imGang = s.status === "wartet" || s.status === "laeuft"

  useEffect(() => {
    if (!imGang) return
    const t = window.setInterval(() => void stand.neu(), 3000)
    return () => window.clearInterval(t)
  }, [imGang, stand])

  const ausfuellen = async () => {
    setLaeuft("fuellen")
    await imHintergrund<Stand>("Formular ausfüllen", pfad, {}, (r) =>
      r.status === "bereit" ? `Formular ausgefüllt, ${r.pruefen?.length ?? 0} Felder zum Prüfen` : r.hinweis || "Formular nicht ausgefüllt",
    )
    setLaeuft("")
  }
  const ansehen = async () => {
    setLaeuft("oeffnen")
    try {
      const r = await jobStarten<Stand>(`${pfad}/fenster`, {})
      if (r.status === "bereit") toast.success("Im Fenster ausgefüllt", { description: r.pruefen?.length ? `${r.pruefen.length} Felder gelb zum Prüfen` : "Alles grün" })
      else if (r.hinweis) toast.message(r.hinweis)
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setLaeuft("")
    void stand.neu()
  }
  const fensterKnopf = (variante: "default" | "outline") => (
    <Button variant={variante} onClick={ansehen}>
      <AppWindow /> {s.offen ? "Im Fenster ausfüllen" : "Formular öffnen"}
    </Button>
  )

  if (laeuft || imGang)
    return (
      <Button className="mt-3 flex" disabled>
        <Loader2 className="animate-spin" />
        {laeuft === "oeffnen" ? "Formular wird im Fenster ausgefüllt …" : "Claude füllt das Formular aus …"}
      </Button>
    )
  if (s.status === "bereit")
    return (
      <div className="mt-3 space-y-2">
        <p className="text-sm text-muted-foreground">
          {s.ausgefuellt} von {s.felder} Feldern ausgefüllt
          {s.pruefen?.length ? `, ${s.pruefen.length} gelb markiert zum Prüfen` : ", alles grün"}
          {s.gelernt ? `. ${s.gelernt} ${s.gelernt === 1 ? "Antwort" : "Antworten"} aus früheren Formularen übernommen` : ""}.
        </p>
        <div className="flex gap-2">
          {fensterKnopf("default")}
          <Button variant="ghost" onClick={ausfuellen}>
            <RotateCcw /> Neu ausfüllen
          </Button>
        </div>
        {s.hinweis && <p className="text-sm text-warn">{s.hinweis}</p>}
      </div>
    )
  return (
    <div className="mt-3 space-y-2">
      {s.status && <p className="text-sm text-warn">{s.hinweis}</p>}
      <div className="flex gap-2">
        <Button className="bg-brand text-white hover:bg-brand/90" onClick={ausfuellen}>
          <Sparkles /> {s.status ? "Nochmal ausfüllen lassen" : "Formular ausfüllen lassen"}
        </Button>
        {s.status && s.status !== "fehler" && fensterKnopf("outline")}
      </div>
    </div>
  )
}
