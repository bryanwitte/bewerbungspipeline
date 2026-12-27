import { cn } from "@/lib/utils"

/** Passung 0–100 als farbige Zahl: grün ab 75, gelb ab 50, sonst rot. */
export function Passung({ wert, klein = false }: { wert?: number | null; klein?: boolean }) {
  if (wert == null) return <span className="text-muted-foreground">?</span>
  const ton = wert >= 75 ? "text-brand-ink bg-brand-soft" : wert >= 50 ? "text-warn bg-warn-soft" : "text-destructive bg-destructive/10"
  return <span className={cn("shrink-0 rounded-lg font-semibold tabular-nums", ton, klein ? "px-1.5 py-0.5 text-sm" : "px-3 py-1.5 text-2xl")}>{wert}</span>
}
