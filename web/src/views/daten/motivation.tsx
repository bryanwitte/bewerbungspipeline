import { useCallback, useState } from "react"
import { Plus, X } from "lucide-react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { Button } from "@/components/ui/button"
import { fehlertext, post, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { useStammdaten, type Motiv } from "@/lib/stammdaten"
import { Interview, type InterviewStand } from "../profil-interview"

const PFAD = "/api/einrichtung/motivation/interview"

/** Motivation: im Gespräch entstehen ein paar Sätze, die später in Anschreiben einfließen. Danach frei bearbeitbar. */
export function Motivation() {
  const { daten: person, neu: personNeu } = useStammdaten()
  const iv = useDaten<InterviewStand>(PFAD)
  useBeiAenderung(iv.neu)
  const [gespraech, setGespraech] = useState(false)
  const uebernehmen = useCallback(async () => {
    try {
      await post(`${PFAD}/uebernehmen`)
      await personNeu()
      setGespraech(false)
      toast.success("Motivation gespeichert")
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }, [personNeu])
  if (!person || !iv.daten) return null
  const vorschlag = iv.daten.vorschlag && !iv.daten.uebernommen ? (iv.daten.vorschlag as Motiv[]) : null
  const da = person.motivation.length > 0
  return (
    <div className="space-y-6">
      {vorschlag && (
        <div className="rounded-xl bg-brand-soft p-5">
          <div className="mb-3 flex items-center justify-between gap-4">
            <h3 className="text-lg font-semibold">Das treibt dich an</h3>
            <Button onClick={uebernehmen}>Übernehmen</Button>
          </div>
          <ul className="space-y-2">{vorschlag.map((m, i) => <li key={i} className="rounded-lg bg-card px-4 py-3 text-[15px]">{m.text}</li>)}</ul>
        </div>
      )}
      {da && <Punkte key={JSON.stringify(person.motivation)} start={person.motivation} neu={personNeu} />}
      {!da || gespraech || vorschlag ? (
        <Interview iv={iv.daten} neu={iv.neu} pfad={PFAD} schluessel="motivation" />
      ) : (
        <Button variant="secondary" onClick={() => setGespraech(true)}>Im Gespräch ergänzen</Button>
      )}
    </div>
  )
}

function Punkte({ start, neu }: { start: Motiv[]; neu: () => Promise<void> }) {
  const [liste, setListe] = useState(start)
  const offen = JSON.stringify(liste) !== JSON.stringify(start)
  const speichern = async () => {
    try {
      await put("/api/einrichtung/motivation", { motivation: liste })
      toast.success("Motivation gespeichert")
      await neu()
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <div className="space-y-2">
      {liste.map((m, i) => (
        <div key={i} className="flex items-start gap-2">
          <div className="flex-1">
            <DiktatFeld rows={2} maxLength={600} aria-label={`Punkt ${i + 1}`} placeholder="Was treibt dich an?" wert={m.text} setWert={(text) => setListe((l) => l.map((x, j) => (j === i ? { ...x, text } : x)))} />
          </div>
          <Button variant="ghost" size="icon" aria-label={`Punkt ${i + 1} entfernen`} onClick={() => setListe((l) => l.filter((_, j) => j !== i))}><X /></Button>
        </div>
      ))}
      <div className="flex gap-2 pt-1">
        <Button disabled={!offen} onClick={speichern}>{offen ? "Speichern" : "Gespeichert"}</Button>
        {liste.length < 8 && <Button variant="ghost" onClick={() => setListe((l) => [...l, { id: "", text: "" }])}><Plus /> Punkt</Button>}
      </div>
    </div>
  )
}
