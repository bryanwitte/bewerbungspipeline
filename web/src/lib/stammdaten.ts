import { useCallback, useEffect, useState } from "react"
import { toast } from "sonner"
import { api, fehlertext } from "./api"

export type Sprache = { de: string; en: string; niveau_de: string; niveau_en: string }
export type Motiv = { id: string; text: string }
export type StammdatenStand = {
  name: string; email: string; telefon: string; linkedin: string
  ort_de: string; ort_en: string; beruf_de: string; beruf_en: string
  sprachen: Sprache[]; motivation: Motiv[]
}

/** Lädt die Stammdaten einmal, damit das Nachladen im Hintergrund keine Eingaben überschreibt. neu() nach dem Speichern. */
export function useStammdaten() {
  const [daten, setDaten] = useState<StammdatenStand | null>(null)
  const neu = useCallback(() => api<StammdatenStand>("/api/einrichtung/person").then(setDaten).catch((e) => { toast.error(fehlertext(e)) }), [])
  useEffect(() => { void neu() }, [neu])
  return { daten, neu }
}
