import { useState } from "react"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { UMSEHEN, umgesehen } from "@/lib/router"
import type { Einrichtung, KiStatus } from "@/lib/typen"
import { Einrichten } from "./einrichten"
import { Heute } from "./heute"

/** Startseite: Solange Stammdaten oder Stationen fehlen, steht hier das Einrichten statt eines leeren Dashboards. */
export function Start({ ki }: { ki: KiStatus | null }) {
  const e = useDaten<Einrichtung>("/api/einrichtung")
  useBeiAenderung(e.neu)
  const [umsehen, setUmsehen] = useState(umgesehen)
  // Wer beim Einrichten ist, bleibt dort, auch wenn der letzte nötige Schritt gerade fertig wurde
  const [einrichten, setEinrichten] = useState(false)
  if (!e.daten && !e.fehler) return null
  if (e.daten && !e.daten.bereit && !umsehen && !einrichten) setEinrichten(true)
  if (einrichten)
    return (
      <Einrichten
        umsehen={() => {
          sessionStorage.setItem(UMSEHEN, "1")
          setUmsehen(true)
          setEinrichten(false)
          geaendert()
        }}
      />
    )
  return <Heute ki={ki} />
}
