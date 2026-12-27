import { useState } from "react"
import { Plus, X } from "lucide-react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { ApiFehler, fehlertext, jobStarten, put } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { cn } from "@/lib/utils"
import { KATEGORIEN, KAT_TEXT, gleich, zeitraum, type Fakt, type StationObj } from "./typen"

/** Lesbare Ansicht einer Station; mit vorher werden neue und geänderte Teile markiert. */
export function StationAnsicht({ o, vorher }: { o: StationObj; vorher?: StationObj | null }) {
  const alt = Object.fromEntries((vorher?.fakten ?? []).map((f) => [f.id, f]))
  const marke = (...k: (keyof StationObj)[]) => (vorher && k.some((x) => !gleich(vorher[x], o[x])) ? <Marke ton="mittel">geändert</Marke> : null)
  const entfernt = vorher ? vorher.fakten.filter((f) => !o.fakten.some((x) => x.id === f.id)) : []
  return (
    <div className="space-y-3">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-lg font-semibold">{o.titel?.de || "(ohne Titel)"}</span>
          {o.aktiv === false && <Marke ton="schlecht">inaktiv</Marke>}
          {marke("titel")}
        </div>
        {o.titel?.en && <p className="text-sm text-muted-foreground">EN: {o.titel.en}</p>}
        <p className="text-sm text-muted-foreground">
          {[KAT_TEXT[o.kategorie] ?? o.kategorie, o.untertitel?.de || o.organisation, zeitraum(o), o.ort].filter(Boolean).join(" · ")} {marke("untertitel", "start", "ende")}
        </p>
      </div>
      {o.rahmen && (
        <p className="text-sm">
          <span className="font-medium">Rahmen:</span> {o.rahmen} {marke("rahmen")}
        </p>
      )}
      {o.beschreibung && (
        <p className="text-sm whitespace-pre-wrap">
          <span className="font-medium">Beschreibung:</span> {o.beschreibung.trim()} {marke("beschreibung")}
        </p>
      )}
      <ul className="space-y-2">
        {o.fakten.map((f) => (
          <li key={f.id} className="rounded-lg bg-muted px-3 py-2 text-sm">
            {vorher && !alt[f.id] && <Marke ton="gut">neu</Marke>}
            {vorher && alt[f.id] && !gleich(alt[f.id], f) && <Marke ton="mittel">geändert</Marke>} {f.text}
            {f.ergebnis && <div className="mt-1 text-muted-foreground">Ergebnis: {f.ergebnis}</div>}
            {!!(f.werkzeuge?.length || f.kompetenzen?.length) && (
              <div className="mt-1.5 flex flex-wrap gap-1">
                {f.werkzeuge?.map((t) => (
                  <span key={t} className="rounded bg-card px-1.5 text-xs font-medium">
                    {t}
                  </span>
                ))}
                {f.kompetenzen?.map((t) => (
                  <span key={t} className="rounded bg-card px-1.5 text-xs text-muted-foreground">
                    {t}
                  </span>
                ))}
              </div>
            )}
            {f.hinweis && <div className="mt-1 text-warn">{f.hinweis}</div>}
          </li>
        ))}
        {!o.fakten.length && <li className="text-sm text-muted-foreground">Noch keine Fakten.</li>}
      </ul>
      {!!entfernt.length && <p className="text-sm text-destructive">Entfernt: {entfernt.map((f) => f.text.slice(0, 70)).join(" · ")}</p>}
    </div>
  )
}

export function Marke({ ton, children }: { ton: "gut" | "mittel" | "schlecht"; children: React.ReactNode }) {
  const t = { gut: "bg-brand-soft text-brand-ink", mittel: "bg-warn-soft text-warn", schlecht: "bg-destructive/10 text-destructive" }[ton]
  return <span className={cn("mr-1 rounded px-1.5 py-0.5 text-xs font-medium", t)}>{children}</span>
}

function StationFormular({ o, setO }: { o: StationObj; setO: (o: StationObj) => void }) {
  const feld = (pfad: string, titel: string, lang = false) => {
    const [a, b] = pfad.split(".") as [keyof StationObj, string?]
    const wert = b ? ((o[a] as Record<string, string> | undefined)?.[b] ?? "") : ((o[a] as string | undefined) ?? "")
    const setzen = (v: string) => setO(b ? { ...o, [a]: { ...((o[a] as object) ?? {}), [b]: v } } : { ...o, [a]: v })
    return (
      <label className={cn("grid gap-1 text-xs text-muted-foreground", lang && "col-span-2")}>
        {titel}
        {lang ? <Textarea rows={3} value={wert} onChange={(e) => setzen(e.target.value)} /> : <Input value={wert} onChange={(e) => setzen(e.target.value)} />}
      </label>
    )
  }
  const fakt = (i: number, f: Partial<Fakt>) => setO({ ...o, fakten: o.fakten.map((x, j) => (j === i ? { ...x, ...f } : x)) })
  const liste = (s: string) => s.split(",").map((x) => x.trim()).filter(Boolean)
  return (
    <div className="space-y-4">
      <div className="grid grid-cols-2 gap-3">
        {feld("titel.de", "Titel")}
        {feld("titel.en", "Titel Englisch")}
        {feld("untertitel.de", "Zeile darunter")}
        {feld("untertitel.en", "Zeile darunter Englisch")}
        {feld("organisation", "Organisation")}
        {feld("ort", "Ort")}
        {feld("start", "Start (JJJJ-MM)")}
        {feld("ende", "Ende (JJJJ-MM oder heute)")}
        {feld("id", "Kurz-ID")}
        <div className="grid grid-cols-2 gap-2">
          <label className="grid gap-1 text-xs text-muted-foreground">
            Kategorie
            <Select value={o.kategorie} onValueChange={(v) => setO({ ...o, kategorie: v })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {KATEGORIEN.map(([k, t]) => (
                  <SelectItem key={k} value={k}>
                    {t}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </label>
          <label className="grid gap-1 text-xs text-muted-foreground">
            Im Lebenslauf
            <Select value={String(o.aktiv !== false)} onValueChange={(v) => setO({ ...o, aktiv: v === "true" })}>
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="true">ja</SelectItem>
                <SelectItem value="false">nein</SelectItem>
              </SelectContent>
            </Select>
          </label>
        </div>
        {feld("rahmen", "Rahmen (Vertragsart, Umfang, Team)", true)}
        {feld("beschreibung", "Beschreibung", true)}
      </div>
      <div className="space-y-2">
        {o.fakten.map((f, i) => (
          <div key={f.id || i} className="relative space-y-2 rounded-lg bg-muted p-3">
            <button className="absolute top-2 right-2 text-muted-foreground hover:text-destructive" aria-label="Fakt löschen" onClick={() => setO({ ...o, fakten: o.fakten.filter((_, j) => j !== i) })}>
              <X className="size-4" />
            </button>
            <Textarea rows={2} className="bg-card" placeholder="Was genau, wie, wofür?" value={f.text} onChange={(e) => fakt(i, { text: e.target.value })} />
            <div className="grid grid-cols-2 gap-2">
              <Input className="bg-card" placeholder="Werkzeuge, mit Komma" value={(f.werkzeuge ?? []).join(", ")} onChange={(e) => fakt(i, { werkzeuge: liste(e.target.value) })} />
              <Input className="bg-card" placeholder="Kompetenzen, mit Komma" value={(f.kompetenzen ?? []).join(", ")} onChange={(e) => fakt(i, { kompetenzen: liste(e.target.value) })} />
              <Input className="bg-card" placeholder="Ergebnis" value={f.ergebnis ?? ""} onChange={(e) => fakt(i, { ergebnis: e.target.value })} />
              <Input className="bg-card" placeholder="Hinweis, z. B. vertraulich" value={f.hinweis ?? ""} onChange={(e) => fakt(i, { hinweis: e.target.value })} />
            </div>
          </div>
        ))}
        <Button size="sm" variant="ghost" onClick={() => setO({ ...o, fakten: [...o.fakten, { id: "", text: "" }] })}>
          <Plus /> Fakt
        </Button>
      </div>
    </div>
  )
}

export type KarteSteuerung = { speichern: () => Promise<boolean> }

/** Station ansehen, bearbeiten, von Claude ändern lassen und speichern. */
export function StationKarte({
  obj,
  vorher = null,
  kopf,
  altId = null,
  formular = false,
  basis = null,
  gespeichert: onGespeichert,
  steuerung,
}: {
  obj: StationObj
  vorher?: StationObj | null
  kopf?: React.ReactNode
  altId?: string | null
  formular?: boolean
  basis?: StationObj | null
  gespeichert?: (id: string) => void
  steuerung?: (s: KarteSteuerung) => void
}) {
  const [o, setO] = useState(obj)
  const [form, setForm] = useState(formular)
  const [chat, setChat] = useState(false)
  const [anweisung, setAnweisung] = useState("")
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const [fertig, setFertig] = useState(false)
  const [id, setId] = useState(altId)

  const speichern = async (erzwingen = false): Promise<boolean> => {
    if (fertig) return true
    const sauber = { ...o, fakten: o.fakten.filter((f) => f.text.trim()) }
    try {
      const r = await put<{ id: string }>("/api/daten/stationen/obj", { obj: sauber, alte_id: id, basis: erzwingen ? undefined : basis })
      setFertig(true)
      setId(r.id)
      toast.success("Gespeichert")
      onGespeichert?.(r.id)
      return true
    } catch (e) {
      if (e instanceof ApiFehler && e.status === 409 && !erzwingen) {
        toast.warning(e.message, { action: { label: "Trotzdem speichern", onClick: () => void speichern(true) }, duration: 15000 })
        return false
      }
      toast.error(fehlertext(e))
      return false
    }
  }
  steuerung?.({ speichern: () => speichern() })

  const aendern = async () => {
    await diktatBeenden()
    if (!anweisung.trim()) return
    setSchritte([])
    try {
      const r = await jobStarten<{ station: StationObj; zusammenfassung: string }>("/api/daten/stationen/aendern", { station: o, anweisung }, setSchritte)
      setO(r.station)
      setForm(false)
      setAnweisung("")
      setFertig(false)
      toast.success(r.zusammenfassung)
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
  }

  return (
    <div className="rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
      {kopf}
      {form ? (
        <StationFormular
          o={o}
          setO={(x) => {
            setO(x)
            setFertig(false)
          }}
        />
      ) : (
        <StationAnsicht o={o} vorher={vorher} />
      )}
      {chat && (
        <div className="mt-4 space-y-2 rounded-lg bg-muted p-3">
          <DiktatFeld rows={2} className="bg-card" wert={anweisung} setWert={setAnweisung} placeholder="z. B. beim Tool ergänzen: spart pro Planung 30 Minuten" />
          {schritte ? <JobZeilen schritte={schritte} /> : <Button size="sm" onClick={aendern}>Ändern lassen</Button>}
        </div>
      )}
      <div className="mt-4 flex items-center gap-2">
        <Button size="sm" variant="ghost" onClick={() => setForm(!form)}>
          {form ? "Fertig" : "Bearbeiten"}
        </Button>
        <Button size="sm" variant="ghost" onClick={() => setChat(!chat)}>
          Mit Claude ändern
        </Button>
        <span className="flex-1" />
        <Button size="sm" disabled={fertig} onClick={() => speichern()}>
          {fertig ? "Gespeichert" : "Speichern"}
        </Button>
      </div>
    </div>
  )
}
