import { useEffect, useState } from "react"
import { Plus } from "lucide-react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { fehlertext, jobStarten, put } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { useStammdaten } from "@/lib/stammdaten"
import { cn } from "@/lib/utils"
import { FotoFeld, MotivationFormular, StammdatenFormular } from "../einrichten-formulare"
import { DatenInterview } from "./interview"
import { StationKarte } from "./station"
import { zeitraum, type Gruppe, type Station, type StationObj } from "./typen"

/** Formulare für Kopf, Foto und Motivation. Kenntnisse und Sonderfälle stehen darunter in der Rohdatei. */
export function Ueberdich() {
  const { daten: person } = useStammdaten()
  const [foto, setFoto] = useState<boolean | null>(null)
  useEffect(() => {
    fetch("/api/einrichtung/foto").then((r) => setFoto(r.ok)).catch(() => setFoto(false))
  }, [])
  if (!person || foto === null) return null
  return (
    <div className="mb-10 space-y-10">
      <StammdatenFormular start={person} />
      <section><h3 className="mb-3 font-semibold">Bewerbungsfoto</h3><FotoFeld vorhanden={foto} /></section>
      <section><h3 className="mb-3 font-semibold">Motivation</h3><MotivationFormular start={person.motivation} /></section>
      <h3 className="font-semibold">Kenntnisse und Rohdatei</h3>
    </div>
  )
}

export function Person({ text, neu }: { text: string; neu: () => void }) {
  const [t, setT] = useState(text)
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">Nur Kenntnisse aus dieser Liste dürfen in den Lebenslauf.</p>
      <Textarea className="min-h-[34rem] font-mono text-[13px]" value={t} onChange={(e) => setT(e.target.value)} />
      <Button
        onClick={() =>
          put("/api/daten/person", { text: t })
            .then(() => {
              toast.success("Gespeichert")
              neu()
            })
            .catch((e) => toast.error(fehlertext(e)))
        }
      >
        Speichern
      </Button>
    </div>
  )
}

/** Freitext erzählen, Claude macht daraus eine Station mit Fakten. */
export function Freitext({ station, neu }: { station: Station | null; neu: (id?: string) => void }) {
  const [text, setText] = useState("")
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const [r, setR] = useState<{ station: StationObj; vorher: StationObj | null; zusammenfassung: string; rueckfragen?: string[] } | null>(null)
  const los = async () => {
    await diktatBeenden()
    if (!text.trim()) return
    setSchritte([])
    try {
      setR(await jobStarten("/api/daten/ergaenzen", { text, station_id: station?.id ?? null }, setSchritte))
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
  }
  return (
    <div className="space-y-3">
      <DiktatFeld rows={5} wert={text} setWert={setText} placeholder="Erzähl, was du dort gemacht hast. Claude macht Fakten daraus." />
      {schritte ? <JobZeilen schritte={schritte} /> : <Button onClick={los}>Strukturieren</Button>}
      {!!r?.rueckfragen?.length && <p className="text-sm text-muted-foreground">Noch offen: {r.rueckfragen.join(" ")}</p>}
      {r && (
        <StationKarte
          key={r.zusammenfassung}
          obj={r.station}
          vorher={r.vorher}
          altId={r.vorher?.id ?? null}
          kopf={<p className="mb-3 text-sm text-muted-foreground">{r.zusammenfassung}</p>}
          gespeichert={(id) => neu(station ? undefined : id)}
        />
      )}
    </div>
  )
}

export function NeueStation({ neu }: { neu: (id?: string) => void }) {
  const [modus, setModus] = useState<"interview" | "freitext" | "formular">("interview")
  const leer: StationObj = { id: "", aktiv: true, kategorie: "arbeit", titel: { de: "", en: "" }, untertitel: { de: "", en: "" }, start: "", ende: "", fakten: [] }
  return (
    <div className="space-y-4">
      <div className="flex w-fit rounded-lg bg-muted p-1 text-sm font-medium">
        {(
          [
            ["interview", "Befragung"],
            ["freitext", "Freitext"],
            ["formular", "Formular"],
          ] as const
        ).map(([k, t]) => (
          <button key={k} onClick={() => setModus(k)} className={cn("rounded-md px-3 py-1", modus === k ? "bg-card shadow-sm" : "text-muted-foreground")}>
            {t}
          </button>
        ))}
      </div>
      {modus === "interview" && <DatenInterview stationKey="__neu" geaendert={() => neu()} />}
      {modus === "freitext" && <Freitext station={null} neu={neu} />}
      {modus === "formular" && <StationKarte obj={leer} formular gespeichert={(id) => neu(id)} />}
    </div>
  )
}

/** Ähnliche Stationen, die im Lebenslauf ein Eintrag werden dürfen. */
export function Gruppen({ gruppen, stationen, neu }: { gruppen: Record<string, Gruppe>; stationen: Station[]; neu: () => void }) {
  const [liste, setListe] = useState<Gruppe[]>(() => Object.values(gruppen).map((g) => ({ ...g, titel: { ...g.titel }, stationen: [...g.stationen] })))
  const aendern = (i: number, g: Partial<Gruppe>) => setListe((l) => l.map((x, j) => (j === i ? { ...x, ...g } : x)))
  const speichern = async () => {
    const mitId = liste.map((g) => ({
      ...g,
      id:
        g.id ||
        (g.titel.de || g.titel.en || "gruppe")
          .toLowerCase()
          .normalize("NFD")
          .replace(/[̀-ͯ]/g, "")
          .replace(/ß/g, "ss")
          .replace(/[^a-z0-9]+/g, "-")
          .replace(/^-|-$/g, "")
          .slice(0, 40) ||
        "gruppe",
    }))
    try {
      await put("/api/gruppen", { gruppen: mitId })
      toast.success("Gespeichert")
      neu()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <div className="space-y-3">
      <p className="text-sm text-muted-foreground">Zum Beispiel zwei Kellnerjobs als ein Eintrag. Claude entscheidet je Stelle, was besser passt.</p>
      {liste.map((g, i) => (
        <div key={i} className="space-y-3 rounded-xl bg-card p-4 shadow-[0_0_0_1px_var(--border)]">
          <div className="grid grid-cols-2 gap-2">
            <Input placeholder="Titel" value={g.titel.de} onChange={(e) => aendern(i, { titel: { ...g.titel, de: e.target.value } })} />
            <Input placeholder="Titel Englisch" value={g.titel.en} onChange={(e) => aendern(i, { titel: { ...g.titel, en: e.target.value } })} />
          </div>
          <div className="max-h-48 overflow-y-auto rounded-lg bg-muted p-2">
            {stationen.map((x) => (
              <label key={x.id} className="flex items-center gap-2 px-1 py-1 text-sm">
                <Checkbox
                  checked={g.stationen.includes(x.id)}
                  onCheckedChange={(c) => aendern(i, { stationen: c ? [...g.stationen, x.id] : g.stationen.filter((y) => y !== x.id) })}
                />
                {x.titel}
                <span className="text-muted-foreground">{zeitraum(x.obj)}</span>
              </label>
            ))}
          </div>
          <Button size="sm" variant="ghost" className="text-destructive" onClick={() => setListe((l) => l.filter((_, j) => j !== i))}>
            Entfernen
          </Button>
        </div>
      ))}
      <div className="flex gap-2">
        <Button variant="secondary" onClick={() => setListe((l) => [...l, { id: "", titel: { de: "", en: "" }, stationen: [] }])}>
          <Plus /> Zusammenfassung
        </Button>
        <Button onClick={speichern}>Speichern</Button>
      </div>
    </div>
  )
}
