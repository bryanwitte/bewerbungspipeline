import { useEffect, useRef, useState } from "react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { Button } from "@/components/ui/button"
import { api, fehlertext, post, put } from "@/lib/api"
import { diktatBeenden } from "@/lib/diktat"
import { cn } from "@/lib/utils"
import { offene, type Anmerkung, type Detail, type Dok, type Vorschau as VorschauDaten, type Zeile } from "./bewerbung-typen"

type Neu = Omit<Anmerkung, "id"> & { id?: string }
type Props = { d: Detail; dok: Dok; nurLesen: boolean; setAnmerkungen: (a: Anmerkung[]) => void; neuLaden: () => void }

/** Dokument als Seitenbilder. Zeile unter der Maus wird hervorgehoben, ein Klick öffnet eine Anmerkung. */
export function Vorschau({ d, dok, nurLesen, setAnmerkungen, neuLaden }: Props) {
  const enc = encodeURIComponent(d.meta.id)
  const [v, setV] = useState<VorschauDaten | null>(null)
  const [pop, setPop] = useState<{ seite: number; a: Neu } | null>(null)
  const schluessel = `${dok}-${d.version}-${d.meta.anschreiben_version}-${d.meta.version}`

  useEffect(() => {
    if (dok === "email") return
    let weg = false
    setV(null)
    api<VorschauDaten>(`/api/bewerbungen/${enc}/vorschau?dok=${dok}${dok === "cv" ? `&version=${d.version}` : ""}`)
      .then((r) => !weg && setV(r))
      .catch((e) => !weg && setV({ fehler: fehlertext(e) }))
    return () => {
      weg = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [schluessel])

  const speichern = async (liste: Anmerkung[]) => {
    try {
      setAnmerkungen(await put<Anmerkung[]>(`/api/bewerbungen/${enc}/anmerkungen`, { anmerkungen: liste }))
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  const merken = async (a: Neu, text: string) => {
    await diktatBeenden()
    setPop(null)
    if (!text.trim()) return
    const eintrag: Anmerkung = { ...a, id: a.id || "a" + Date.now().toString(36), text: text.trim(), version: dok === "cv" ? d.meta.version : d.meta.anschreiben_version }
    const alt = d.anmerkungen || []
    const i = alt.findIndex((x) => x.id === a.id)
    await speichern(i >= 0 ? alt.map((x) => (x.id === a.id ? eintrag : x)) : [...alt, eintrag])
  }
  const loeschen = (a: Neu) => {
    setPop(null)
    void speichern((d.anmerkungen || []).filter((x) => x.id !== a.id))
  }
  const liste = offene(d, dok)
  const flaeche = (seite: number) => ({
    pins: liste.map((a, n) => ({ a, n })).filter(({ a }) => a.seite === seite),
    pop: pop?.seite === seite ? pop.a : null,
    oeffnen: (a: Neu) => !nurLesen && setPop({ seite, a }),
    merken,
    loeschen,
    zu: () => setPop(null),
  })

  if (dok === "email") return <EmailPapier d={d} f={flaeche(0)} />
  if (!v) return <div className="aspect-[1/1.414] animate-pulse rounded-lg bg-muted" />
  if (v.seiten?.length)
    return (
      <div className="space-y-4">
        {dok === "cv" && v.seiten.length > 1 && (
          <p className="rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">{v.seiten.length} Seiten. Allgemeine Änderung „auf eine Seite kürzen“ hilft.</p>
        )}
        {v.seiten.map((s, i) => (
          <Seite key={s.bild} bild={`/vorschau/${enc}/${encodeURIComponent(s.bild)}`} verhaeltnis={s.breite / s.hoehe} zeilen={s.zeilen} nurLesen={nurLesen} dok={dok} seite={i} f={flaeche(i)} />
        ))}
      </div>
    )
  return <OhneBild d={d} dok={dok} v={v} f={flaeche(0)} neuLaden={neuLaden} />
}

type Flaeche = {
  pins: { a: Anmerkung; n: number }[]
  pop: Neu | null
  oeffnen: (a: Neu) => void
  merken: (a: Neu, text: string) => Promise<void>
  loeschen: (a: Neu) => void
  zu: () => void
}

const AUFZ = /^[•●▪◦‣∙·–-]$/
function absatz(zeilen: Zeile[], idx: number) {
  const glyphY = zeilen.filter((z) => AUFZ.test(z.text)).map((z) => z.y0)
  const start = (z: Zeile) => /^[•●▪◦‣]/.test(z.text) || glyphY.some((y) => Math.abs(y - z.y0) < 0.004)
  const folgt = (a: Zeile, b: Zeile) => b.y0 > a.y0 + 0.002 && b.y0 - a.y1 < (a.y1 - a.y0) * 0.9
  let i = idx
  while (!start(zeilen[i]) && i > 0 && folgt(zeilen[i - 1], zeilen[i]) && zeilen[i].x0 >= zeilen[i - 1].x0 - 0.006) i--
  if (!start(zeilen[i])) return zeilen[idx].text
  const teile = [zeilen[i].text]
  for (let j = i + 1; j < zeilen.length && folgt(zeilen[j - 1], zeilen[j]) && !start(zeilen[j]) && zeilen[j].x0 >= zeilen[i].x0 - 0.006; j++) teile.push(zeilen[j].text)
  return teile.join(" ").replace(/^[•●▪◦‣]\s*/, "")
}

function Seite({ bild, verhaeltnis, zeilen, nurLesen, dok, seite, f }: { bild: string; verhaeltnis: number; zeilen: Zeile[]; nurLesen: boolean; dok: Dok; seite: number; f: Flaeche }) {
  const ref = useRef<HTMLDivElement>(null)
  const [hl, setHl] = useState<Zeile | null>(null)
  const finde = (x: number, y: number) => {
    let best = -1
    let abstand = 1
    zeilen.forEach((z, i) => {
      if (x < z.x0 - 0.03 || x > z.x1 + 0.03 || AUFZ.test(z.text)) return
      const dy = y < z.y0 ? z.y0 - y : y > z.y1 ? y - z.y1 : 0
      if (dy < abstand && dy < 0.006) {
        abstand = dy
        best = i
      }
    })
    return best
  }
  const pos = (e: React.MouseEvent) => {
    const r = ref.current!.getBoundingClientRect()
    return [(e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height] as const
  }
  const ausPop = (e: React.MouseEvent) => (e.target as HTMLElement).closest("[data-pop],[data-pin]")
  return (
    <div
      ref={ref}
      className={cn("relative overflow-visible rounded-lg bg-white shadow-[0_0_0_1px_var(--border),0_16px_40px_-24px_rgb(0_0_0/0.3)]", !nurLesen && "cursor-text")}
      style={{ aspectRatio: verhaeltnis }}
      onMouseMove={(e) => {
        if (nurLesen || ausPop(e)) return
        const [x, y] = pos(e)
        const i = finde(x, y)
        setHl(i < 0 ? null : zeilen[i])
      }}
      onMouseLeave={() => setHl(null)}
      onClick={(e) => {
        if (nurLesen || ausPop(e)) return
        const [x, y] = pos(e)
        const i = finde(x, y)
        f.oeffnen({ dok, seite, x, y, bezug: i >= 0 ? absatz(zeilen, i) : "", ziel: "", text: "" })
      }}
    >
      <img src={bild} alt={`Seite ${seite + 1}`} draggable={false} className="w-full rounded-lg select-none" />
      {hl && (
        <div
          className="pointer-events-none absolute rounded-sm bg-brand/15 ring-1 ring-brand/40"
          style={{ left: `${hl.x0 * 100 - 0.5}%`, top: `${hl.y0 * 100 - 0.2}%`, width: `${(hl.x1 - hl.x0) * 100 + 1}%`, height: `${(hl.y1 - hl.y0) * 100 + 0.4}%` }}
        />
      )}
      <Pins f={f} />
    </div>
  )
}

function Pins({ f }: { f: Flaeche }) {
  return (
    <>
      {f.pins.map(({ a, n }) => (
        <button
          key={a.id}
          data-pin
          title={a.text}
          onClick={() => f.oeffnen(a)}
          className="absolute z-10 grid size-6 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full bg-foreground text-xs font-semibold text-background shadow-md ring-2 ring-white transition-transform hover:scale-110"
          style={{ left: `${a.x * 100}%`, top: `${a.y * 100}%` }}
        >
          {n + 1}
        </button>
      ))}
      {f.pop && <Popover a={f.pop} f={f} />}
    </>
  )
}

function Popover({ a, f }: { a: Neu; f: Flaeche }) {
  const [text, setText] = useState(a.text)
  const links = Math.min(Math.max(a.x, 0.02), 0.98)
  return (
    <div
      data-pop
      onClick={(e) => e.stopPropagation()}
      className="absolute z-20 w-80 animate-in rounded-xl bg-popover p-3 shadow-[0_0_0_1px_var(--border),0_16px_40px_-12px_rgb(0_0_0/0.35)] fade-in zoom-in-95"
      style={{ left: `calc(${links * 100}% - ${links > 0.6 ? 300 : 20}px)`, top: `calc(${a.y * 100}% + 14px)` }}
    >
      <p className="mb-2 line-clamp-3 text-sm text-muted-foreground">{a.bezug ? `„${a.bezug}“` : "Allgemein zu dieser Stelle"}</p>
      <DiktatFeld
        autoFocus
        rows={3}
        wert={text}
        setWert={setText}
        placeholder="Was soll sich ändern?"
        onKeyDown={(e) => {
          if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) void f.merken(a, text)
          if (e.key === "Escape") f.zu()
        }}
      />
      <div className="mt-2 flex items-center gap-2">
        <Button size="sm" onClick={() => f.merken(a, text)}>
          Merken ⌘↵
        </Button>
        <Button size="sm" variant="ghost" onClick={f.zu}>
          Abbrechen
        </Button>
        {a.id && (
          <Button size="sm" variant="ghost" className="ml-auto text-destructive" onClick={() => f.loeschen(a)}>
            Löschen
          </Button>
        )}
      </div>
    </div>
  )
}

/** Vereinfachte Ansicht ohne Seitenbild: Blöcke statt Zeilen, Anmerkungen gehen trotzdem. */
function Papier({ bloecke, dok, f, children }: { bloecke: { ziel: string; bezug: string; inhalt: React.ReactNode; klasse?: string }[]; dok: Dok; f: Flaeche; children?: React.ReactNode }) {
  const ref = useRef<HTMLDivElement>(null)
  return (
    <div
      ref={ref}
      className="relative space-y-2 rounded-lg bg-white p-10 text-[14px] leading-relaxed shadow-[0_0_0_1px_var(--border)]"
      onClick={(e) => {
        const el = e.target as HTMLElement
        if (el.closest("[data-pop],[data-pin],button,a")) return
        const block = el.closest<HTMLElement>("[data-ziel]")
        const r = ref.current!.getBoundingClientRect()
        f.oeffnen({ dok, seite: 0, x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height, bezug: block?.dataset.bezug ?? "", ziel: block?.dataset.ziel ?? "", text: "" })
      }}
    >
      {children}
      {bloecke.map((b, i) => (
        <div key={i} data-ziel={b.ziel} data-bezug={b.bezug} className={cn("-mx-2 cursor-text rounded px-2 hover:bg-brand/10", b.klasse)}>
          {b.inhalt}
        </div>
      ))}
      <Pins f={f} />
    </div>
  )
}

function EmailPapier({ d, f }: { d: Detail; f: Flaeche }) {
  const e = d.anschreiben?.email ?? {}
  if (!d.anschreiben) return <p className="rounded-xl bg-muted p-8 text-center text-muted-foreground">Noch kein Anschreiben, also auch keine E-Mail.</p>
  const kopieren = (t?: string) => () => {
    void navigator.clipboard.writeText(t ?? "")
    toast.success("Kopiert")
  }
  return (
    <Papier
      dok="email"
      f={f}
      bloecke={[
        { ziel: "email", bezug: `Betreff: ${e.betreff ?? ""}`, inhalt: <b>{e.betreff}</b> },
        { ziel: "email", bezug: (e.text ?? "").slice(0, 300), inhalt: <div className="whitespace-pre-wrap">{e.text}</div> },
      ]}
    >
      <div className="mb-4 flex items-center gap-2 text-sm text-muted-foreground">
        an {e.an || "?"}
        <span className="ml-auto" />
        <Button size="xs" variant="secondary" onClick={kopieren(e.betreff)}>
          Betreff kopieren
        </Button>
        <Button size="xs" variant="secondary" onClick={kopieren(e.text)}>
          Text kopieren
        </Button>
      </div>
    </Papier>
  )
}

function OhneBild({ d, dok, v, f, neuLaden }: { d: Detail; dok: Dok; v: VorschauDaten; f: Flaeche; neuLaden: () => void }) {
  const [laeuft, setLaeuft] = useState(false)
  const nochmal = async () => {
    setLaeuft(true)
    try {
      const r = await post<{ ok: boolean; fehler: string }>(`/api/bewerbungen/${encodeURIComponent(d.meta.id)}/pdf`)
      if (r.ok) neuLaden()
      else toast.error(r.fehler || "PDF fehlgeschlagen")
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setLaeuft(false)
  }
  const a = d.anschreiben
  const bloecke =
    dok === "anschreiben" && a
      ? [
          { ziel: "betreff", bezug: a.betreff, inhalt: <b>{a.betreff}</b> },
          { ziel: "anrede", bezug: a.anrede, inhalt: a.anrede },
          ...a.absaetze.map((ab, i) => ({ ziel: `a:${i}`, bezug: ab.text, inhalt: ab.text })),
        ]
      : (d.anzeige ?? []).flatMap((s) => [
          { ziel: "", bezug: "", inhalt: <div className="mt-4 text-xs font-semibold tracking-wide text-muted-foreground uppercase">{s.ueberschrift}</div> },
          ...(s.typ === "kenntnisse"
            ? [{ ziel: "kenntnisse", bezug: "Kenntnisse", inhalt: (s.kenntnisse ?? []).map((k) => <div key={k.label}><b>{k.label}:</b> {k.wert}</div>) }]
            : s.eintraege.flatMap((e) => [
                { ziel: `e:${e.station}`, bezug: e.titel, inhalt: <div className="flex justify-between font-semibold"><span>{e.titel}</span><span className="font-normal text-muted-foreground">{e.datum}</span></div> },
                ...e.punkte.map((p, i) => ({ ziel: `p:${e.station}:${i}`, bezug: p.text, inhalt: <span>• {p.text}</span>, klasse: "pl-4" })),
              ])),
        ])
  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3 rounded-lg bg-warn-soft px-3 py-2 text-sm text-warn">
        <span className="flex-1">{v.fehler || "Kein PDF, vereinfachte Ansicht."}</span>
        {!v.pdf && (
          <Button size="xs" variant="outline" disabled={laeuft} onClick={nochmal}>
            {laeuft ? "Word arbeitet …" : "PDF erneut versuchen"}
          </Button>
        )}
      </div>
      <Papier dok={dok} f={f} bloecke={bloecke} />
    </div>
  )
}
