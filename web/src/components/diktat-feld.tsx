import { useRef, useState } from "react"
import { Mic } from "lucide-react"
import { Textarea } from "@/components/ui/textarea"
import { diktatStarten, spracheLesen, spracheSetzen } from "@/lib/diktat"
import { cn } from "@/lib/utils"

/** Textfeld mit Mikrofon unten rechts. Diktierter Text wird angehängt. */
export function DiktatFeld({ wert, setWert, className, ...rest }: { wert: string; setWert: (t: string) => void } & Omit<React.ComponentProps<"textarea">, "value" | "onChange">) {
  const [an, setAn] = useState(false)
  const [info, setInfo] = useState("")
  const [zwischen, setZwischen] = useState("")
  const [sprache, setSprache] = useState(spracheLesen)
  const stopp = useRef<(() => Promise<void>) | null>(null)
  const aktuell = useRef(wert)
  aktuell.current = wert

  const umschalten = async () => {
    if (an && stopp.current) {
      setAn(false)
      await stopp.current()
      stopp.current = null
      return
    }
    try {
      stopp.current = await diktatStarten({
        sprache,
        anhaengen: (t) => setWert(aktuell.current + (aktuell.current && !/\s$/.test(aktuell.current) ? " " : "") + t),
        zwischen: setZwischen,
        zustand: (z) => {
          setInfo(z)
          if (z === "" || z.startsWith("Diktat") || z === "nichts erkannt" || z === "Mikrofon verweigert") setAn(false)
        },
      })
      setAn(true)
    } catch (e) {
      setInfo(e instanceof Error ? e.message : String(e))
    }
  }

  return (
    <div className="relative">
      <Textarea value={zwischen ? `${wert} ${zwischen}` : wert} onChange={(e) => setWert(e.target.value)} className={cn("pr-20 pb-8", className)} {...rest} />
      <div className="absolute right-2 bottom-2 flex items-center gap-1">
        {info && <span className="max-w-48 truncate text-xs text-muted-foreground">{info}</span>}
        <button
          type="button"
          className="rounded px-1 text-[11px] font-semibold text-muted-foreground hover:text-foreground"
          title="Diktiersprache"
          onClick={() => {
            const neu = sprache === "de-DE" ? "en-US" : "de-DE"
            setSprache(neu)
            spracheSetzen(neu)
          }}
        >
          {sprache.slice(0, 2).toUpperCase()}
        </button>
        <button
          type="button"
          onClick={umschalten}
          title={an ? "Aufnahme beenden" : "Diktieren"}
          className={cn("grid size-7 place-items-center rounded-full transition-colors", an ? "animate-pulse bg-destructive text-white" : "text-muted-foreground hover:bg-muted hover:text-foreground")}
        >
          <Mic className="size-4" />
        </button>
      </div>
    </div>
  )
}
