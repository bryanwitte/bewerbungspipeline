import { useId, useState } from "react"
import { CalendarOff } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { fehlertext, put } from "@/lib/api"
import { cn } from "@/lib/utils"
import { KATEGORIEN, type Eckdaten, type Station, type StationObj } from "./typen"

type Texte = { titel: string; platz: string; platzEn: string; organisation?: string; platzOrg?: string }
const TEXTE: Record<string, Texte> = {
  arbeit: { titel: "Position", platz: "Werkstudentin Marketing", platzEn: "Working Student Marketing", organisation: "Firma", platzOrg: "Genauer Name, z. B. Muster GmbH" },
  ausbildung: { titel: "Abschluss", platz: "B.Sc. Maschinenbau", platzEn: "B.Sc. Mechanical Engineering", organisation: "Hochschule oder Schule", platzOrg: "Genauer Name" },
  projekt: { titel: "Projekt", platz: "Schachroboter", platzEn: "Chess Robot" },
  engagement: { titel: "Rolle", platz: "Vorstand Finanzen", platzEn: "Head of Finance", organisation: "Organisation", platzOrg: "Genauer Name" },
  auszeichnung: { titel: "Auszeichnung", platz: "Deutschlandstipendium", platzEn: "Germany Scholarship", organisation: "Verliehen von", platzOrg: "Genauer Name" },
}
/** Feste Felder einer Station. Welche es gibt, hängt nur von der Art ab. */
export function EckdatenFelder({ e, setE }: { e: Eckdaten; setE: (e: Eckdaten) => void }) {
  const t = TEXTE[e.kategorie] ?? TEXTE.arbeit
  const setze = (x: Partial<Eckdaten>) => setE({ ...e, ...x })
  // Mit einem Beginn darf die Station in den Lebenslauf, ohne ihn nie
  const beginn = (start: string) => setze({ start, aktiv: start ? e.aktiv || !e.start : false })
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      <Feld name={t.titel} wert={e.titel_de} setze={(titel_de) => setze({ titel_de })} platz={t.platz} />
      <Feld name={`${t.titel} auf Englisch`} wert={e.titel_en} setze={(titel_en) => setze({ titel_en })} platz={t.platzEn} />
      {t.organisation && (
        <>
          <Feld name={t.organisation} wert={e.organisation} setze={(organisation) => setze({ organisation })} platz={t.platzOrg ?? ""} />
          <Feld name="Ort" wert={e.ort} setze={(ort) => setze({ ort })} platz="Köln" />
        </>
      )}
      <Zeitpunkt name="Beginn" wert={e.start} setze={beginn} fehlt={!e.start} />
      <Zeitpunkt name="Ende" wert={e.ende} setze={(ende) => setze({ ende })} heute fehlt={!!e.start && !e.ende && (e.kategorie === "arbeit" || e.kategorie === "ausbildung")} />
      {e.kategorie === "ausbildung" && <Feld name="Note" wert={e.note} setze={(note) => setze({ note })} platz="1,7" />}
    </div>
  )
}

function Feld({ name, wert, setze, platz }: { name: string; wert: string; setze: (v: string) => void; platz: string }) {
  const id = useId()
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{name}</Label>
      <Input id={id} value={wert} placeholder={platz} onChange={(e) => setze(e.target.value)} />
    </div>
  )
}

const MONATE = ["Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
const OHNE = "ohne"

/** Monat und Jahr. Der Monat darf offen bleiben, dann steht nur das Jahr im Lebenslauf. */
function Zeitpunkt({ name, wert, setze, fehlt, heute = false }: { name: string; wert: string; setze: (v: string) => void; fehlt: boolean; heute?: boolean }) {
  const laufend = wert === "heute"
  const [jahr = "", m = ""] = laufend ? [] : wert.split("-")
  const [gemerkt, setGemerkt] = useState("") // Monat vor dem Jahr gewählt
  const monat = m || gemerkt
  const bauen = (j: string, mo: string) => {
    setGemerkt(j ? "" : mo)
    setze(j ? (mo ? `${j}-${mo}` : j) : "")
  }
  const bis = new Date().getFullYear() + 6
  const jahre = Array.from({ length: bis - 1959 }, (_, i) => String(bis - i))
  const id = useId()
  return (
    <fieldset className="min-w-0 space-y-1.5">
      <legend className="flex w-full items-center justify-between text-xs font-semibold tracking-wide">
        <span className={cn(fehlt && "text-warn")}>{name}{fehlt && " fehlt"}</span>
        {heute && (
          <label htmlFor={id} className="flex items-center gap-1.5 font-normal tracking-normal text-muted-foreground">
            <Checkbox id={id} checked={laufend} onCheckedChange={(c) => setze(c ? "heute" : "")} /> bis heute
          </label>
        )}
      </legend>
      <div className="flex gap-2">
        <Select disabled={laufend} value={laufend ? "" : monat || (jahr ? OHNE : "")} onValueChange={(v) => bauen(jahr, v === OHNE ? "" : v)}>
          <SelectTrigger aria-label={`${name}: Monat`} className={cn("min-w-0 flex-1", fehlt && "border-warn")}><SelectValue placeholder="Monat" /></SelectTrigger>
          <SelectContent>
            <SelectItem value={OHNE}>Monat offen</SelectItem>
            {MONATE.map((x, i) => <SelectItem key={x} value={String(i + 1).padStart(2, "0")}>{x}</SelectItem>)}
          </SelectContent>
        </Select>
        <Select disabled={laufend} value={jahr} onValueChange={(j) => bauen(j, monat)}>
          <SelectTrigger aria-label={`${name}: Jahr`} className={cn("w-28", fehlt && "border-warn")}><SelectValue placeholder="Jahr" /></SelectTrigger>
          <SelectContent>{jahre.map((j) => <SelectItem key={j} value={j}>{j}</SelectItem>)}</SelectContent>
        </Select>
      </div>
    </fieldset>
  )
}

/** Eckdaten einer gespeicherten Station, immer oben auf ihrer Seite. */
export function EckdatenKarte({ x, neu }: { x: Station; neu: () => void }) {
  const [e, setE] = useState(x.eckdaten)
  const offen = JSON.stringify(e) !== JSON.stringify(x.eckdaten)
  const [laedt, setLaedt] = useState(false)
  const speichern = async (ev: React.FormEvent) => {
    ev.preventDefault()
    setLaedt(true)
    try {
      await put(`/api/daten/stationen/${encodeURIComponent(x.id)}/eckdaten`, e)
      toast.success("Eckdaten gespeichert")
      neu()
    } catch (err) {
      toast.error(fehlertext(err))
    }
    setLaedt(false)
  }
  return (
    <form onSubmit={speichern} className="rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
      {!e.start && <ZeitraumFehlt />}
      <EckdatenFelder e={e} setE={setE} />
      <div className="mt-5 flex flex-wrap items-center gap-x-6 gap-y-3">
        <label className={cn("flex items-center gap-2 text-sm", !e.start && "text-muted-foreground")}>
          <Switch checked={e.aktiv && !!e.start} disabled={!e.start} onCheckedChange={(aktiv) => setE({ ...e, aktiv })} />
          Im Lebenslauf verwenden
        </label>
        <Select value={e.kategorie} onValueChange={(kategorie) => setE({ ...e, kategorie })}>
          <SelectTrigger aria-label="Art" className="w-40"><SelectValue /></SelectTrigger>
          <SelectContent>{KATEGORIEN.map(([k, t]) => <SelectItem key={k} value={k}>{t}</SelectItem>)}</SelectContent>
        </Select>
        <Button className="ml-auto" disabled={!offen || laedt}>{offen ? "Speichern" : "Gespeichert"}</Button>
      </div>
      {!offen && x.lebenslauf && <p className="mt-4 border-t pt-3 text-sm text-muted-foreground">Im Lebenslauf: {x.lebenslauf}</p>}
    </form>
  )
}

export const ZeitraumFehlt = () => (
  <p className="mb-4 flex items-center gap-2 rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">
    <CalendarOff className="size-4 shrink-0" /> Zeitraum fehlt. Ohne Beginn kommt die Station in keinen Lebenslauf, das Jahr genügt.
  </p>
)

const text = (v: unknown) => (typeof v === "string" ? v : typeof v === "object" && v ? ((v as { de?: string }).de ?? "") : "")
/** Eckdaten aus einem noch nicht gespeicherten Vorschlag lesen und wieder hineinschreiben. */
export const ausObj = (o: StationObj): Eckdaten => ({
  kategorie: o.kategorie, titel_de: o.titel?.de ?? "", titel_en: o.titel?.en ?? "", organisation: o.organisation ?? "", ort: text(o.ort),
  note: o.note ?? "", start: o.start ?? "", ende: o.ende ?? "", aktiv: o.aktiv !== false,
})
export const inObj = (o: StationObj, e: Eckdaten): StationObj => {
  // Die Zeile unter dem Titel zieht mit. Nennt sie die alte Firma nicht, bleibt sie, leer steht dort die Firma selbst.
  const zieht = (z?: string) => (z && o.organisation ? z.replace(o.organisation, e.organisation) : z)
  const untertitel = e.organisation !== (o.organisation ?? "") ? { de: zieht(o.untertitel?.de), en: zieht(o.untertitel?.en) } : o.untertitel
  return {
    ...o, untertitel, kategorie: e.kategorie, titel: { de: e.titel_de, en: e.titel_en }, organisation: e.organisation, note: e.note, start: e.start, ende: e.ende, aktiv: e.aktiv && !!e.start,
    ...(e.ort !== text(o.ort) ? { ort: e.ort } : {}),
  }
}
