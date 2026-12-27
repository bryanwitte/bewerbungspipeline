import { useEffect, useRef, useState } from "react"
import { Upload } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { api, entfernen, fehlertext, post, put } from "@/lib/api"
import { cn } from "@/lib/utils"
import { DOKART } from "../bewerbung-typen"
import { Marke } from "./station"
import { zeitraum, type DokMeta, type Station } from "./typen"

/** Dokumente hochladen (auch per Ziehen) und lesen lassen. Claude schlägt Station, Tags und fehlende Fakten vor. */
export function Dokumente({ liste, stationen, nur, neu }: { liste: DokMeta[]; stationen: Station[]; nur?: string; neu: () => void }) {
  const datei = useRef<HTMLInputElement>(null)
  const [ueber, setUeber] = useState(false)
  const laeuft = liste.some((d) => d.status === "wartet" || d.status === "laeuft")
  useEffect(() => {
    if (!laeuft) return
    const t = window.setInterval(neu, 2500)
    return () => window.clearInterval(t)
  }, [laeuft, neu])

  const hochladen = async (dateien: FileList | null) => {
    if (!dateien?.length) return
    const fd = new FormData()
    Array.from(dateien).forEach((d) => fd.append("dateien", d))
    const id = toast.loading(`${dateien.length} Dateien werden hochgeladen`)
    try {
      const r = await fetch("/api/dokumente", { method: "POST", body: fd })
      const d = (await r.json()) as { dateiname: string; fehler?: string }[] | { detail?: string }
      if (!r.ok || !Array.isArray(d)) throw new Error((d as { detail?: string }).detail || r.statusText)
      const fehler = d.filter((x) => x.fehler)
      if (fehler.length) toast.error(fehler.map((x) => `${x.dateiname}: ${x.fehler}`).join("\n"), { id })
      else toast.success("Hochgeladen, Claude liest mit", { id })
    } catch (e) {
      toast.error(fehlertext(e), { id })
    }
    if (datei.current) datei.current.value = ""
    neu()
  }
  const zeigen = nur ? liste.filter((d) => d.id === nur) : liste

  return (
    <div className="space-y-3">
      {!nur && (
        <button
          onClick={() => datei.current?.click()}
          onDragOver={(e) => {
            e.preventDefault()
            setUeber(true)
          }}
          onDragLeave={() => setUeber(false)}
          onDrop={(e) => {
            e.preventDefault()
            setUeber(false)
            void hochladen(e.dataTransfer.files)
          }}
          className={cn("flex w-full flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-muted-foreground transition-colors", ueber ? "border-brand bg-brand-soft" : "hover:bg-muted")}
        >
          <Upload className="size-5" />
          <span className="font-medium">Zeugnisse, Zertifikate, Notenspiegel hierher ziehen</span>
          <span className="text-sm">PDF, Word, Bilder, Text</span>
        </button>
      )}
      <input ref={datei} type="file" multiple accept=".pdf,.docx,.png,.jpg,.jpeg,.webp,.txt,.md" className="hidden" onChange={(e) => hochladen(e.target.files)} />
      {zeigen.map((d) => (
        <Karte key={d.id} d={d} stationen={stationen} offen={!!nur} neu={neu} />
      ))}
    </div>
  )
}

function Karte({ d, stationen, offen, neu }: { d: DokMeta; stationen: Station[]; offen: boolean; neu: () => void }) {
  const [inhalt, setInhalt] = useState<string | null>(null)
  const [edit, setEdit] = useState(false)
  const titel = (sid: string) => stationen.find((x) => x.id === sid)?.titel ?? sid
  const tun = (fn: () => Promise<unknown>, ok?: string) => async () => {
    try {
      await fn()
      if (ok) toast.success(ok)
    } catch (e) {
      toast.error(fehlertext(e))
    }
    neu()
  }
  const zeigeInhalt = async () => {
    if (inhalt !== null) return setInhalt(null)
    try {
      setInhalt((await api<{ markdown: string }>(`/api/dokumente/${d.id}`)).markdown || "leer")
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  useEffect(() => {
    if (offen && d.status === "analysiert") void zeigeInhalt()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offen, d.id])

  if (d.status !== "analysiert")
    return (
      <div className="flex items-center gap-3 rounded-xl bg-card p-4 shadow-[0_0_0_1px_var(--border)]">
        <span className="flex-1 font-medium">{d.dateiname}</span>
        {d.status === "fehler" ? (
          <>
            <span className="text-sm text-destructive">{d.fehler}</span>
            <Button size="sm" variant="secondary" onClick={tun(() => post(`/api/dokumente/${d.id}/analysieren`))}>
              Nochmal
            </Button>
            <Button size="sm" variant="ghost" onClick={tun(() => entfernen(`/api/dokumente/${d.id}`))}>
              Löschen
            </Button>
          </>
        ) : (
          <span className="animate-pulse text-sm text-muted-foreground">Claude liest …</span>
        )}
      </div>
    )

  const vorschlag = !!d.stationen?.length && !d.zuordnung_bestaetigt
  const offeneFakten = (d.neue_fakten ?? []).map((f, i) => ({ ...f, i })).filter((f) => !f.uebernommen)
  return (
    <div className="rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
      <div className="flex items-start justify-between gap-4">
        <div>
          <div className="text-xs font-medium text-muted-foreground">{DOKART[d.art ?? ""] ?? d.art}</div>
          <div className="text-[17px] font-semibold">{d.titel}</div>
          <div className="text-sm text-muted-foreground">{[d.aussteller, d.datum, d.dateiname].filter(Boolean).join(" · ")}</div>
        </div>
        <label className="flex shrink-0 items-center gap-2 text-sm">
          <Checkbox checked={!!d.fuer_mappe} onCheckedChange={(c) => void tun(() => put(`/api/dokumente/${d.id}`, { fuer_mappe: c === true }))()} />
          Für die Mappe
        </label>
      </div>
      {vorschlag ? (
        <div className="mt-3 flex flex-wrap items-center gap-2 rounded-lg bg-warn-soft px-3 py-2 text-sm">
          <span>Gehört wohl zu</span>
          {d.stationen!.map((s) => (
            <span key={s} className="font-semibold">
              {titel(s)}
            </span>
          ))}
          <span className="flex-1" />
          <Button size="xs" onClick={tun(() => put(`/api/dokumente/${d.id}`, { zuordnung_bestaetigt: true }), "Zuordnung bestätigt")}>
            Stimmt
          </Button>
          <Button size="xs" variant="ghost" onClick={() => setEdit(true)}>
            Ändern
          </Button>
        </div>
      ) : (
        <div className="mt-3 flex flex-wrap gap-1.5 text-sm">
          {(d.stationen ?? []).map((s) => (
            <a key={s} href={`#daten/${encodeURIComponent(s)}`} className="rounded-md bg-brand-soft px-2 py-0.5 text-brand-ink no-underline">
              {titel(s)}
            </a>
          ))}
          {!d.stationen?.length && <span className="text-muted-foreground">Keiner Station zugeordnet.</span>}
        </div>
      )}
      {d.beschreibung && <p className="mt-3 text-[15px]">{d.beschreibung}</p>}
      {d.zeugnis_bewertung && <p className="mt-2 text-sm text-muted-foreground">Zeugnissprache: {d.zeugnis_bewertung}</p>}
      {!!d.tags?.length && (
        <div className="mt-2 flex flex-wrap gap-1">
          {d.tags.map((t) => (
            <span key={t} className="rounded bg-muted px-1.5 text-xs">
              {t}
            </span>
          ))}
        </div>
      )}
      {!!offeneFakten.length && (
        <div className="mt-3 space-y-1 rounded-lg bg-muted p-3 text-sm">
          <div className="font-medium">Steht im Dokument, fehlt in deinen Daten</div>
          {offeneFakten.map((f) => (
            <div key={f.i} className="flex items-start gap-2">
              <span className="flex-1">
                {f.text} <span className="text-muted-foreground">({titel(f.station)})</span>
              </span>
              <Button size="xs" variant="secondary" onClick={tun(() => post(`/api/dokumente/${d.id}/fakt`, { station: f.station, text: f.text, index: f.i }), "Übernommen")}>
                Übernehmen
              </Button>
            </div>
          ))}
        </div>
      )}
      {edit && <Bearbeiten d={d} stationen={stationen} fertig={() => { setEdit(false); neu() }} />}
      {inhalt !== null && <pre className="mt-3 max-h-96 overflow-auto rounded-lg bg-muted p-3 font-sans text-sm whitespace-pre-wrap">{inhalt}</pre>}
      <div className="mt-4 flex flex-wrap gap-1">
        <Button size="sm" variant="ghost" onClick={zeigeInhalt}>
          {inhalt === null ? "Inhalt" : "Inhalt zu"}
        </Button>
        <Button size="sm" variant="ghost" asChild>
          <a href={`/dokumente/${d.id}/original`} target="_blank" rel="noopener">
            Original
          </a>
        </Button>
        {!vorschlag && (
          <Button size="sm" variant="ghost" onClick={() => setEdit(!edit)}>
            Bearbeiten
          </Button>
        )}
        <span className="flex-1" />
        <Button size="sm" variant="ghost" onClick={tun(() => post(`/api/dokumente/${d.id}/analysieren`))}>
          Neu lesen
        </Button>
        <Button size="sm" variant="ghost" className="text-destructive" onClick={tun(() => entfernen(`/api/dokumente/${d.id}`), "Gelöscht")}>
          Löschen
        </Button>
      </div>
    </div>
  )
}

function Bearbeiten({ d, stationen, fertig }: { d: DokMeta; stationen: Station[]; fertig: () => void }) {
  const [w, setW] = useState({ titel: d.titel ?? "", titel_en: d.titel_en ?? "", art: d.art ?? "sonstiges", aussteller: d.aussteller ?? "", datum: d.datum ?? "", tags: (d.tags ?? []).join(", "), beschreibung: d.beschreibung ?? "" })
  const [st, setSt] = useState(() => new Set(d.stationen ?? []))
  const setzen = (k: keyof typeof w) => (e: { target: { value: string } }) => setW((x) => ({ ...x, [k]: e.target.value }))
  const speichern = async () => {
    try {
      await put(`/api/dokumente/${d.id}`, { ...w, tags: w.tags.split(",").map((x) => x.trim()).filter(Boolean), stationen: [...st], zuordnung_bestaetigt: true })
      toast.success("Gespeichert")
      fertig()
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <div className="mt-4 space-y-3 rounded-lg bg-muted p-4">
      <div className="grid grid-cols-2 gap-2">
        <Input className="bg-card" placeholder="Titel" value={w.titel} onChange={setzen("titel")} />
        <Input className="bg-card" placeholder="Englischer Titel (leer: automatisch)" value={w.titel_en} onChange={setzen("titel_en")} />
        <Select value={w.art} onValueChange={(v) => setW((x) => ({ ...x, art: v }))}>
          <SelectTrigger className="w-full bg-card">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {Object.entries(DOKART).map(([k, t]) => (
              <SelectItem key={k} value={k}>
                {t}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <Input className="bg-card" placeholder="Aussteller" value={w.aussteller} onChange={setzen("aussteller")} />
        <Input className="bg-card" placeholder="Datum" value={w.datum} onChange={setzen("datum")} />
        <Input className="bg-card" placeholder="Tags, mit Komma" value={w.tags} onChange={setzen("tags")} />
      </div>
      <Textarea className="bg-card" rows={2} placeholder="Beschreibung" value={w.beschreibung} onChange={setzen("beschreibung")} />
      <div className="max-h-48 overflow-y-auto rounded-lg bg-card p-2">
        {stationen.map((x) => (
          <label key={x.id} className="flex items-center gap-2 px-1 py-1 text-sm">
            <Checkbox checked={st.has(x.id)} onCheckedChange={(c) => setSt((s) => (c ? new Set([...s, x.id]) : new Set([...s].filter((y) => y !== x.id))))} />
            {x.titel}
            <span className="text-muted-foreground">{zeitraum(x.obj)}</span>
          </label>
        ))}
      </div>
      <Button size="sm" onClick={speichern}>
        Speichern
      </Button>
      {d.zuordnung_bestaetigt === false && <Marke ton="mittel">Vorschlag</Marke>}
    </div>
  )
}
