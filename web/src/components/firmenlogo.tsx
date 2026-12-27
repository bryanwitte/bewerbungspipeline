import { useState } from "react"
import { cn } from "@/lib/utils"

/** Firmenlogo einer Bewerbung als kleine Kachel. Ohne Bewerbung oder Logo steht der Anfangsbuchstabe da. */
export function Firmenlogo({ bid, firma, groesse = "md", className }: { bid?: string; firma: string; groesse?: "sm" | "md" | "lg"; className?: string }) {
  const [fehlt, setFehlt] = useState(false)
  const masse = { sm: "size-6 rounded-md text-xs", md: "size-8 rounded-lg text-sm", lg: "size-11 rounded-xl text-lg" }[groesse]
  const rahmen = cn("flex shrink-0 items-center justify-center overflow-hidden bg-white shadow-[0_0_0_1px_var(--border)]", masse, className)
  if (fehlt || !bid)
    return (
      <span className={cn(rahmen, "bg-muted font-semibold text-muted-foreground")} aria-hidden>
        {(firma.trim()[0] ?? "?").toUpperCase()}
      </span>
    )
  return (
    <span className={rahmen}>
      <img src={`/api/bewerbungen/${encodeURIComponent(bid)}/logo?v=2`} alt="" loading="lazy" className="size-full object-cover" onError={() => setFehlt(true)} />
    </span>
  )
}
