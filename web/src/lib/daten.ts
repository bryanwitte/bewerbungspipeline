import { useCallback, useEffect, useRef, useState } from "react"
import { api, fehlertext } from "./api"

export type Geladen<T> = { daten: T | null; fehler: string; laedt: boolean; neu: () => Promise<void> }

/** Lädt einen GET-Endpunkt. neu() lädt still nach (ohne die Anzeige zu leeren). */
export function useDaten<T>(pfad: string | null): Geladen<T> {
  const [daten, setDaten] = useState<T | null>(null)
  const [fehler, setFehler] = useState("")
  const [laedt, setLaedt] = useState(true)

  const version = useRef(0)
  const neu = useCallback(async () => {
    if (!pfad) return
    const anfrage = ++version.current
    try {
      const antwort = await api<T>(pfad)
      if (anfrage !== version.current) return
      setDaten(antwort)
      setFehler("")
    } catch (e) {
      if (anfrage === version.current) setFehler(fehlertext(e))
    } finally {
      if (anfrage === version.current) setLaedt(false)
    }
  }, [pfad])

  useEffect(() => {
    void neu()
    const anfragen = version
    return () => { anfragen.current++ }
  }, [neu])

  return { daten, fehler, laedt, neu }
}

/** Benachrichtigt andere Teile der App (Seitenleiste, Befehlsmenü), dass sich Daten geändert haben. */
const KANAL = "cvpipe:geaendert"
export const geaendert = () => window.dispatchEvent(new Event(KANAL))
export function useBeiAenderung(fn: () => void) {
  useEffect(() => {
    window.addEventListener(KANAL, fn)
    return () => window.removeEventListener(KANAL, fn)
  }, [fn])
}
