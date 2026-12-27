import { useEffect, useRef, useState } from "react"
import { Camera, Plus, X } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { fehlertext, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { useStammdaten, type Sprache, type StammdatenStand } from "@/lib/stammdaten"
import type { Einrichtung } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { Zeitachse } from "./zeitachse"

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

/** Profil: Foto, Name und Kontakt auf einer Seite, darunter die drei Interviews auf der Zeitachse. */
export function Ich() {
  const { daten: person } = useStammdaten()
  const stand = useDaten<Einrichtung>("/api/einrichtung")
  useBeiAenderung(stand.neu)
  if (!person || !stand.daten) return null
  return (
    <div className="space-y-10">
      <ProfilKarte start={person} foto={stand.daten.foto} />
      <Zeitachse stand={stand.daten} gross />
    </div>
  )
}

const LEER: Sprache = { de: "Deutsch", en: "German", niveau_de: "Muttersprache", niveau_en: "native" }

function ProfilKarte({ start, foto }: { start: StammdatenStand; foto: boolean }) {
  const [f, setF] = useState(() => ({ ...start, sprachen: start.sprachen.length ? start.sprachen : [LEER] }))
  const [gespeichert, setGespeichert] = useState(() => (start.name ? JSON.stringify(f) : ""))
  const [laedt, setLaedt] = useState(false)
  const offen = JSON.stringify(f) !== gespeichert
  const setze = (x: Partial<StammdatenStand>) => setF((a) => ({ ...a, ...x }))
  const sprache = (i: number, x: Partial<Sprache>) => setze({ sprachen: f.sprachen.map((s, j) => (j === i ? { ...s, ...x } : s)) })
  // Ungespeichertes nicht still verlieren, wenn der Tab geschlossen wird
  useEffect(() => {
    if (!offen || !gespeichert) return
    const warnen = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener("beforeunload", warnen)
    return () => window.removeEventListener("beforeunload", warnen)
  }, [offen, gespeichert])
  const speichern = async (e: React.FormEvent) => {
    e.preventDefault()
    setLaedt(true)
    try {
      const { motivation: _, ...person } = f
      await put("/api/einrichtung/person", person)
      setGespeichert(JSON.stringify(f))
      toast.success("Profil gespeichert")
      geaendert()
    } catch (err) {
      toast.error(fehlertext(err))
    }
    setLaedt(false)
  }
  const frei = SPRACHEN.find(([d]) => !f.sprachen.some((s) => s.de === d))
  return (
    <form onSubmit={speichern} className="rounded-2xl bg-card shadow-[0_0_0_1px_var(--border)]">
      <header className="flex flex-wrap items-center gap-6 border-b p-6">
        <Foto vorhanden={foto} />
        <div className="min-w-0 flex-1 basis-52">
          <h2 className={cn("truncate text-3xl font-semibold", !f.name && "text-muted-foreground/60")}>{f.name || "Dein Name"}</h2>
          <p className="mt-1.5 truncate text-muted-foreground">{[f.beruf_de.split(",")[0], f.ort_de].filter(Boolean).join(" · ") || "Beruf und Ort"}</p>
        </div>
        <Button disabled={laedt || !offen}>{offen ? "Speichern" : "Gespeichert"}</Button>
      </header>
      <div className="space-y-6 p-6">
        <div className="grid gap-4 sm:grid-cols-2">
          <Feld name="Vor- und Nachname" wert={f.name} setze={(name) => setze({ name })} platz="Mia Beispiel" autoComplete="name" required />
          <Feld name="E-Mail" wert={f.email} setze={(email) => setze({ email })} platz="mia@example.org" type="email" autoComplete="email" required={!start.name || !!start.email} />
          <Feld name="Telefon" wert={f.telefon} setze={(telefon) => setze({ telefon })} platz="+49 170 1234567" type="tel" autoComplete="tel" />
          <Feld name="LinkedIn" wert={f.linkedin} setze={(linkedin) => setze({ linkedin })} platz="linkedin.com/in/…" />
          <Feld name="Ort" wert={f.ort_de} setze={(ort_de) => setze({ ort_de })} platz="Köln, Deutschland" />
          <Feld name="Ort auf Englisch" wert={f.ort_en} setze={(ort_en) => setze({ ort_en })} platz="Cologne, Germany" />
          <Feld name="Berufsbezeichnung" wert={f.beruf_de} setze={(beruf_de) => setze({ beruf_de })} platz="Wirtschaftsingenieurin" hinweis="Mehrere mit Komma trennen" />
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
      </div>
    </form>
  )
}

function Foto({ vorhanden }: { vorhanden: boolean }) {
  const wahl = useRef<HTMLInputElement>(null)
  const [stand, setStand] = useState(0)
  const [ueber, setUeber] = useState(false)
  const da = vorhanden || !!stand
  const hochladen = async (datei?: File) => {
    if (!datei) return
    try {
      const daten = new FormData()
      daten.append("datei", datei)
      const r = await fetch("/api/einrichtung/foto", { method: "POST", body: daten })
      if (!r.ok) throw new Error(((await r.json().catch(() => ({}))) as { detail?: string }).detail || r.statusText)
      setStand(Date.now())
      toast.success("Foto gespeichert")
      geaendert()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <>
      <button
        type="button"
        aria-label={da ? "Foto ändern" : "Foto hochladen"}
        title="JPG oder PNG im Hochformat. Erscheint nur in deutschen Bewerbungen."
        onClick={() => wahl.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setUeber(true) }}
        onDragLeave={() => setUeber(false)}
        onDrop={(e) => { e.preventDefault(); setUeber(false); void hochladen(e.dataTransfer.files[0]) }}
        className={cn("group relative h-32 w-24 shrink-0 overflow-hidden rounded-xl bg-muted text-muted-foreground outline-none focus-visible:ring-3 focus-visible:ring-ring/30", ueber && "ring-3 ring-brand")}
      >
        {da && <img src={`/api/einrichtung/foto?v=${stand}`} alt="Dein Bewerbungsfoto" className="size-full object-cover" />}
        <span className={cn("absolute inset-0 flex flex-col items-center justify-center gap-1.5 text-xs font-medium transition-opacity", da && "bg-black/50 text-white opacity-0 group-hover:opacity-100 group-focus-visible:opacity-100")}>
          <Camera className="size-5" /> {da ? "Ändern" : "Foto"}
        </span>
      </button>
      <input ref={wahl} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={(e) => { void hochladen(e.target.files?.[0]); e.target.value = "" }} />
    </>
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
