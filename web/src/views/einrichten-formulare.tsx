import { useRef, useState } from "react"
import { ImagePlus, Plus, X } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { fehlertext, put } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import type { Motiv, Sprache, StammdatenStand } from "@/lib/stammdaten"

const SPRACHEN: [string, string][] = [
  ["Deutsch", "German"], ["Englisch", "English"], ["Französisch", "French"], ["Spanisch", "Spanish"], ["Italienisch", "Italian"],
  ["Portugiesisch", "Portuguese"], ["Niederländisch", "Dutch"], ["Polnisch", "Polish"], ["Türkisch", "Turkish"], ["Russisch", "Russian"],
  ["Ukrainisch", "Ukrainian"], ["Arabisch", "Arabic"], ["Persisch", "Persian"], ["Vietnamesisch", "Vietnamese"], ["Chinesisch", "Chinese"],
  ["Japanisch", "Japanese"], ["Koreanisch", "Korean"], ["Hindi", "Hindi"], ["Kroatisch", "Croatian"], ["Serbisch", "Serbian"],
  ["Griechisch", "Greek"], ["Rumänisch", "Romanian"], ["Schwedisch", "Swedish"], ["Latein", "Latin"],
]
const NIVEAUS: [string, string][] = [
  ["Muttersprache", "native"], ["verhandlungssicher", "fluent"], ["fortgeschritten", "advanced"], ["Konversation", "conversational"], ["Grundkenntnisse", "basic"],
]
// Eigene Werte aus person.yaml, die nicht in der Liste stehen, bleiben wählbar
const mitEigenem = (liste: [string, string][], de: string, en: string): [string, string][] => (!de || liste.some(([d]) => d === de) ? liste : [[de, en], ...liste])

export function StammdatenFormular({ start, fertig }: { start: StammdatenStand; fertig?: () => void }) {
  const [f, setF] = useState(() => ({ ...start, sprachen: start.sprachen.length ? start.sprachen : [{ de: "Deutsch", en: "German", niveau_de: "Muttersprache", niveau_en: "native" }] }))
  const [laedt, setLaedt] = useState(false)
  const setze = (x: Partial<StammdatenStand>) => setF((a) => ({ ...a, ...x }))
  const sprache = (i: number, x: Partial<Sprache>) => setze({ sprachen: f.sprachen.map((s, j) => (j === i ? { ...s, ...x } : s)) })
  const speichern = async (e: React.FormEvent) => {
    e.preventDefault()
    setLaedt(true)
    try {
      const { motivation: _, ...person } = f
      await put("/api/einrichtung/person", { ...person, sprachen: f.sprachen.filter((s) => s.de) })
      toast.success("Stammdaten gespeichert")
      geaendert()
      fertig?.()
    } catch (err) {
      toast.error(fehlertext(err))
    }
    setLaedt(false)
  }
  const frei = SPRACHEN.find(([d]) => !f.sprachen.some((s) => s.de === d))
  return (
    <form onSubmit={speichern} className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <Feld name="Vor- und Nachname" wert={f.name} setze={(name) => setze({ name })} platz="Mia Beispiel" autoComplete="name" required />
        <Feld name="E-Mail" wert={f.email} setze={(email) => setze({ email })} platz="mia@example.org" type="email" autoComplete="email" required={!start.name || !!start.email} />
        <Feld name="Telefon" wert={f.telefon} setze={(telefon) => setze({ telefon })} platz="+49 170 1234567" type="tel" autoComplete="tel" />
        <Feld name="LinkedIn" wert={f.linkedin} setze={(linkedin) => setze({ linkedin })} platz="linkedin.com/in/…" />
        <Feld name="Ort" wert={f.ort_de} setze={(ort_de) => setze({ ort_de })} platz="Köln, Deutschland" />
        <Feld name="Ort auf Englisch" wert={f.ort_en} setze={(ort_en) => setze({ ort_en })} platz="Cologne, Germany" />
        <Feld name="Berufsbezeichnung" wert={f.beruf_de} setze={(beruf_de) => setze({ beruf_de })} platz="Wirtschaftsingenieurin" hinweis="Steht unter deinem Namen. Mehrere mit Komma trennen." />
        <Feld name="Berufsbezeichnung auf Englisch" wert={f.beruf_en} setze={(beruf_en) => setze({ beruf_en })} platz="Industrial Engineer" />
      </div>
      <fieldset>
        <legend className="mb-2 text-xs font-semibold tracking-wide">Sprachen</legend>
        <div className="space-y-2">
          {f.sprachen.map((s, i) => (
            <div key={i} className="flex items-center gap-2">
              <Wahl name="Sprache" wert={s.de} liste={mitEigenem(SPRACHEN, s.de, s.en)} setze={(de, en) => sprache(i, { de, en })} />
              <Wahl name="Niveau" wert={s.niveau_de} liste={mitEigenem(NIVEAUS, s.niveau_de, s.niveau_en)} setze={(niveau_de, niveau_en) => sprache(i, { niveau_de, niveau_en })} />
              <Button type="button" variant="ghost" size="icon" aria-label={`${s.de} entfernen`} onClick={() => setze({ sprachen: f.sprachen.filter((_, j) => j !== i) })}>
                <X />
              </Button>
            </div>
          ))}
        </div>
        {frei && (
          <Button type="button" size="sm" variant="ghost" className="mt-2 -ml-2" onClick={() => setze({ sprachen: [...f.sprachen, { de: frei[0], en: frei[1], niveau_de: "verhandlungssicher", niveau_en: "fluent" }] })}>
            <Plus /> Sprache
          </Button>
        )}
      </fieldset>
      <Button disabled={laedt}>Speichern</Button>
    </form>
  )
}

function Feld({ name, wert, setze, platz, hinweis, ...rest }: { name: string; wert: string; setze: (v: string) => void; platz: string; hinweis?: string } & Pick<React.ComponentProps<"input">, "type" | "required" | "autoComplete">) {
  const id = "feld-" + name.toLowerCase().replace(/[^a-z]+/g, "-")
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{name}</Label>
      <Input id={id} value={wert} placeholder={platz} onChange={(e) => setze(e.target.value)} aria-describedby={hinweis && id + "-hinweis"} {...rest} />
      {hinweis && <p id={id + "-hinweis"} className="text-sm text-muted-foreground">{hinweis}</p>}
    </div>
  )
}

function Wahl({ name, wert, liste, setze }: { name: string; wert: string; liste: [string, string][]; setze: (de: string, en: string) => void }) {
  return (
    <Select value={wert} onValueChange={(v) => setze(v, liste.find(([d]) => d === v)?.[1] ?? v)}>
      <SelectTrigger className="flex-1" aria-label={name}><SelectValue /></SelectTrigger>
      <SelectContent>{liste.map(([d]) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
    </Select>
  )
}

export function FotoFeld({ vorhanden, fertig }: { vorhanden: boolean; fertig?: () => void }) {
  const wahl = useRef<HTMLInputElement>(null)
  const [stand, setStand] = useState(0)
  const [ueber, setUeber] = useState(false)
  const [laedt, setLaedt] = useState(false)
  const hochladen = async (datei?: File) => {
    if (!datei) return
    setLaedt(true)
    try {
      const daten = new FormData()
      daten.append("datei", datei)
      const r = await fetch("/api/einrichtung/foto", { method: "POST", body: daten })
      if (!r.ok) throw new Error(((await r.json().catch(() => ({}))) as { detail?: string }).detail || r.statusText)
      setStand(Date.now())
      toast.success("Foto gespeichert")
      geaendert()
      fertig?.()
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setLaedt(false)
  }
  return (
    <div
      className={`flex items-center gap-5 rounded-xl border border-dashed p-4 transition-colors ${ueber ? "border-brand bg-brand-soft" : "border-input"}`}
      onDragOver={(e) => { e.preventDefault(); setUeber(true) }}
      onDragLeave={() => setUeber(false)}
      onDrop={(e) => { e.preventDefault(); setUeber(false); void hochladen(e.dataTransfer.files[0]) }}
    >
      <div className="flex h-32 w-24 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-muted text-muted-foreground">
        {vorhanden || stand ? <img src={`/api/einrichtung/foto?v=${stand}`} alt="Dein Bewerbungsfoto" className="size-full object-cover" /> : <ImagePlus className="size-6" />}
      </div>
      <div>
        <Button type="button" variant="secondary" disabled={laedt} onClick={() => wahl.current?.click()}>{vorhanden || stand ? "Anderes Foto" : "Foto wählen"}</Button>
        <p className="mt-2 text-sm text-muted-foreground">JPG oder PNG im Hochformat, auch per Ziehen. Erscheint nur in deutschen Bewerbungen.</p>
        <input ref={wahl} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => { void hochladen(e.target.files?.[0]); e.target.value = "" }} />
      </div>
    </div>
  )
}

const FRAGEN = ["Was willst du beruflich erreichen?", "Bei welcher Arbeit vergisst du die Zeit?", "Welches Thema lässt dich nicht los, und warum?"]

export function MotivationFormular({ start, fertig }: { start: Motiv[]; fertig?: () => void }) {
  const [liste, setListe] = useState<Motiv[]>(() => (start.length ? start : FRAGEN.map(() => ({ id: "", text: "" }))))
  const speichern = async () => {
    try {
      await put("/api/einrichtung/motivation", { motivation: liste.filter((m) => m.text.trim()) })
      toast.success("Motivation gespeichert")
      geaendert()
      fertig?.()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <div className="space-y-3">
      {liste.map((m, i) => (
        <Textarea key={i} rows={2} maxLength={600} aria-label={FRAGEN[i] ?? "Weiterer Punkt"} placeholder={FRAGEN[i] ?? "Weiterer Punkt"} value={m.text}
          onChange={(e) => setListe((l) => l.map((x, j) => (j === i ? { ...x, text: e.target.value } : x)))} />
      ))}
      <div className="flex gap-2">
        <Button disabled={!liste.some((m) => m.text.trim()) && !start.length} onClick={speichern}>Speichern</Button>
        {liste.length < 8 && <Button variant="ghost" onClick={() => setListe((l) => [...l, { id: "", text: "" }])}><Plus /> Punkt</Button>}
      </div>
    </div>
  )
}
