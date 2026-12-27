import { toast } from "sonner"
import { fehlertext, jobStarten } from "./api"
import { geaendert } from "./daten"

/** Dauerhaften Fortschritt zeigt Heute, das Ergebnis bleibt eine kurze Meldung. */
export async function imHintergrund<T>(titel: string, pfad: string, body: unknown, fertig: (r: T) => string, methode: "POST" | "PUT" = "POST"): Promise<T | null> {
  try {
    const r = await jobStarten<T>(pfad, body, undefined, methode)
    toast.success(fertig(r), { duration: 4500 })
    return r
  } catch (e) {
    toast.error(titel + " ist fehlgeschlagen", { description: fehlertext(e), duration: 12000 })
    return null
  } finally {
    geaendert()
  }
}
