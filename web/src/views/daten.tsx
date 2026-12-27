import { useCallback, useEffect, useState } from "react"
import { Plus, Sparkles, X } from "lucide-react"
import { toast } from "sonner"
import { Fehler, Leer } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { api, entfernen, fehlertext, put } from "@/lib/api"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import type { Einrichtung } from "@/lib/typen"
import { gehe } from "@/lib/router"
import { cn } from "@/lib/utils"
import { Dokumente } from "./daten/dokumente"
import { EckdatenKarte } from "./daten/eckdaten"
import { DatenInterview } from "./daten/interview"
import { Ich } from "./daten/ich"
import { Motivation } from "./daten/motivation"
import { Freitext, Gruppen, NeueStation, Person } from "./daten/sonst"
import { StationKarte } from "./daten/station"
import { Zeitachse, type Abschnitt } from "./daten/zeitachse"
import { SuchprofilSeite } from "./profil"
import { KATEGORIEN, KAT_TEXT, zeitraum, type DatenAntwort, type DokMeta, type Gruppe, type IvKurz, type Sitzung, type Station } from "./daten/typen"

type Alles = { daten: DatenAntwort; ivs: IvKurz[]; entw: Record<string, string>; doks: DokMeta[]; gruppen: Record<string, Gruppe> }

/** Daten: Stationen, Befragungen, Dokumente. Links die Liste, rechts das Gewählte. */
export function Daten({ auswahl }: { auswahl: string }) {
  const [a, setA] = useState<Alles | null>(null)
  const [fehler, setFehler] = useState("")
  const [nurLuecken, setNurLuecken] = useState(() => localStorage.getItem("nurLuecken") === "1")

  const laden = useCallback(async () => {
    try {
      const [daten, ivs, entw, doks, gruppen] = await Promise.all([
        api<DatenAntwort>("/api/daten"),
        api<IvKurz[]>("/api/interviews"),
        api<Record<string, string>>("/api/interviews/entwuerfe"),
        api<DokMeta[]>("/api/dokumente"),
        api<Record<string, Gruppe>>("/api/gruppen"),
      ])
      setFehler("")
      setA({ daten, ivs, entw, doks, gruppen })
    } catch (e) {
      setFehler(fehlertext(e))
    }
  }, [])
  useEffect(() => {
    void laden()
  }, [laden])

  useBeiAenderung(laden)
  const sel = auswahl
  const neu = (id?: string) => {
    void laden()
    if (id) gehe(`daten/${encodeURIComponent(id)}`)
  }
  if (fehler) return <div className="mx-auto max-w-4xl px-8 pt-28"><Fehler>{fehler}</Fehler></div>
  if (!a) return null
  const st = a.daten.stationen
  const zaehl = (s: string) => st.filter((x) => x.vollstaendigkeit?.stufe === s).length

  return (
    <div className="mx-auto grid w-full max-w-7xl gap-10 px-4 sm:px-8 lg:grid-cols-[20rem_minmax(0,1fr)] pt-28 pb-24">
      <aside className="max-lg:order-2 lg:sticky lg:top-24 lg:-mr-4 lg:max-h-[calc(100vh-7rem)] lg:overflow-y-auto lg:pr-4 lg:[scrollbar-gutter:stable]">
        <h1 className="mb-5 text-[2.4rem] leading-none font-semibold">Profil</h1>
        <div className="mb-4">
          <Eintrag an={!sel || sel === "motivation" || sel === "suche"} ziel="">Über dich</Eintrag>
        </div>
        <div className="mb-1 px-2 text-xs font-semibold text-muted-foreground uppercase">Stationen</div>
        <div className="mb-3 flex gap-1.5">
          <Button size="sm" className="flex-1" onClick={() => gehe("daten/fehlt")}>
            <Sparkles /> Was fehlt?
          </Button>
          <Button size="sm" variant="secondary" onClick={() => gehe("daten/neu")} aria-label="Neue Station">
            <Plus /> Station
          </Button>
        </div>
        <div className="mb-4 flex items-center gap-3 text-xs text-muted-foreground">
          <span className="flex items-center gap-1"><Ring stufe="gut" /> {zaehl("gut")}</span>
          <span className="flex items-center gap-1"><Ring stufe="mittel" /> {zaehl("mittel")}</span>
          <span className="flex items-center gap-1"><Ring stufe="luecken" /> {zaehl("luecken")}</span>
          <label className="ml-auto flex items-center gap-1.5">
            <Switch
              checked={nurLuecken}
              onCheckedChange={(c) => {
                setNurLuecken(c)
                localStorage.setItem("nurLuecken", c ? "1" : "0")
              }}
            />
            Lücken
          </label>
        </div>
        {[...KATEGORIEN, ["sonst", "Sonstige"] as [string, string]].map(([kat, name]) => {
          const items = st.filter((x) => (kat === "sonst" ? !KAT_TEXT[x.kategorie] : x.kategorie === kat)).filter((x) => !nurLuecken || x.vollstaendigkeit?.stufe !== "gut" || x.id === sel)
          if (!items.length) return null
          return (
            <Gruppe key={kat} titel={name}>
              {items.map((x) => (
                <Eintrag key={x.id} an={sel === x.id} ziel={x.id} aus={!x.aktiv && x.fehlt !== "Zeitraum"}>
                  <Ring stufe={x.vollstaendigkeit?.stufe} oben />
                  <span className="flex-1 leading-snug" title={x.titel}>
                    <span className="line-clamp-2">{x.titel}</span>
                    {x.fehlt ? <span className={cn("text-xs font-medium", sel === x.id ? "opacity-80" : "text-warn")}>{x.fehlt} fehlt</span> : !x.aktiv && <span className="text-xs">ausgeblendet</span>}
                  </span>
                  {a.entw["neu:" + x.id] && <span className="size-1.5 rounded-full bg-warn" title="Entwurf" />}
                  <span className="text-xs opacity-50">{x.fakten}</span>
                </Eintrag>
              ))}
            </Gruppe>
          )
        })}
        <Gruppe titel="Dokumente">
          <Eintrag an={sel === "dokumente"} ziel="dokumente">
            <span className="flex-1">Alle Dokumente</span>
            <span className="text-xs opacity-50">{a.doks.length}</span>
          </Eintrag>
          {a.doks.map((d) => (
            <Eintrag key={d.id} an={sel === `dok:${d.id}`} ziel={`dok:${d.id}`}>
              <span className="line-clamp-2 flex-1 leading-snug" title={d.titel || d.dateiname}>{d.titel || d.dateiname}</span>
              {d.status === "analysiert" && d.stationen?.length && !d.zuordnung_bestaetigt ? <span className="size-1.5 rounded-full bg-warn" title="Zuordnung bestätigen" /> : null}
              {d.status !== "analysiert" && <span className="text-xs">{d.status === "fehler" ? "Fehler" : "liest"}</span>}
            </Eintrag>
          ))}
        </Gruppe>
        <Gruppe titel="Mehr">
          <Eintrag an={sel === "person"} ziel="person">Kenntnisse und Rohdatei</Eintrag>
          <Eintrag an={sel === "gruppen"} ziel="gruppen">
            <span className="flex-1">Zusammenfassungen</span>
            <span className="text-xs opacity-50">{Object.keys(a.gruppen).length}</span>
          </Eintrag>
        </Gruppe>
        {!!a.ivs.length && (
          <Gruppe titel="Befragungen">
            {a.ivs.map((i) => (
              <Eintrag key={i.id} an={sel === `iv:${i.id}`} ziel={`iv:${i.id}`}>
                <span className="line-clamp-2 flex-1 leading-snug" title={i.titel}>{i.titel}</span>
                <span className={cn("text-xs", i.vorschlag ? "text-brand-ink" : "opacity-50")}>{i.laeuft ? "läuft" : i.vorschlag ? "Vorschlag" : i.uebernommen ? "✓" : `${i.fragen}`}</span>
                <button
                  className="hidden text-muted-foreground group-hover:block hover:text-destructive"
                  aria-label="Befragung löschen"
                  onClick={(e) => {
                    e.preventDefault()
                    entfernen(`/api/interviews/${i.id}`)
                      .then(() => {
                        toast.success("Befragung im Papierkorb")
                        neu()
                      })
                      .catch((err) => toast.error(fehlertext(err)))
                  }}
                >
                  <X className="size-3.5" />
                </button>
              </Eintrag>
            ))}
          </Gruppe>
        )}
      </aside>

      <section className="min-w-0 pt-1">
        <Inhalt sel={sel} a={a} neu={neu} />
      </section>
    </div>
  )
}

function Inhalt({ sel, a, neu }: { sel: string; a: Alles; neu: (id?: string) => void }) {
  const [sitzung, setSitzung] = useState<Sitzung | null>(null)
  const ivId = sel.startsWith("iv:") ? sel.slice(3) : ""
  useEffect(() => {
    setSitzung(null)
    if (ivId)
      api<Sitzung>(`/api/interviews/${ivId}`)
        .then(setSitzung)
        .catch((e) => toast.error(fehlertext(e)))
  }, [ivId])

  if (!sel) return <Ich />
  if (sel === "motivation") return <Erzaehlen t="Was treibt dich an?" aktiv="motivation"><Motivation /></Erzaehlen>
  if (sel === "suche") return <Erzaehlen t="Was suchst du?" aktiv="suchprofil"><SuchprofilSeite /></Erzaehlen>
  if (sel === "fehlt") return <Erzaehlen t={a.daten.stationen.length ? "Was fehlt noch?" : "Dein Weg bis heute"} aktiv="stationen"><DatenInterview stationKey="__entdecken" geaendert={() => neu()} /></Erzaehlen>
  if (sel === "neu") return <Titel t="Neue Station"><NeueStation neu={neu} /></Titel>
  if (sel === "person") return <Titel t="Kenntnisse und Rohdatei"><Person key={a.daten.person} text={a.daten.person} neu={() => neu()} /></Titel>
  if (sel === "gruppen") return <Titel t="Zusammenfassungen"><Gruppen gruppen={a.gruppen} stationen={a.daten.stationen} neu={() => neu()} /></Titel>
  if (sel === "dokumente") return <Titel t="Dokumente"><Dokumente liste={a.doks} stationen={a.daten.stationen} neu={() => neu()} /></Titel>
  if (sel.startsWith("dok:")) return <Dokumente liste={a.doks} stationen={a.daten.stationen} nur={sel.slice(4)} neu={() => neu()} />
  if (ivId) {
    if (!sitzung) return null
    if (sitzung.modus === "station" && a.daten.stationen.some((x) => x.id === sitzung.station)) {
      return <StationPanel key={sitzung.station} x={a.daten.stationen.find((x) => x.id === sitzung.station)!} a={a} neu={neu} start={sitzung} />
    }
    return <Titel t={sitzung.titel ?? "Befragung"}><DatenInterview stationKey={sitzung.modus === "entdecken" ? "__entdecken" : "__neu"} start={sitzung} geaendert={() => neu()} /></Titel>
  }
  const x = a.daten.stationen.find((s) => s.id === sel)
  if (!x) return <Leer>Nicht gefunden.</Leer>
  return <StationPanel key={x.id} x={x} a={a} neu={neu} />
}

function StationPanel({ x, a, neu, start }: { x: Station; a: Alles; neu: (id?: string) => void; start?: Sitzung }) {
  const [tab, setTab] = useState<"uebersicht" | "interview" | "freitext" | "yaml">(start ? "interview" : "uebersicht")
  const [yaml, setYaml] = useState(x.yaml)
  const v = x.vollstaendigkeit
  const iv = a.ivs.find((i) => i.modus === "station" && i.station === x.id)
  const doks = a.doks.filter((d) => d.stationen?.includes(x.id))
  return (
    <div>
      <div className="mb-1 text-sm text-muted-foreground">
        {KAT_TEXT[x.kategorie] ?? x.kategorie} · {zeitraum(x.obj)}
        {!x.aktiv && x.fehlt !== "Zeitraum" && " · ausgeblendet"}
      </div>
      <h2 className="mb-5 text-2xl font-semibold">{x.titel}</h2>
      <div className="mb-5 flex w-fit rounded-lg bg-muted p-1 text-sm font-medium">
        {(
          [
            ["uebersicht", "Übersicht"],
            ["interview", `Befragung${iv ? ` ${iv.fragen}` : ""}`],
            ["freitext", "Freitext"],
            ["yaml", "YAML"],
          ] as const
        ).map(([k, t]) => (
          <button key={k} onClick={() => setTab(k)} className={cn("rounded-md px-3 py-1", tab === k ? "bg-card shadow-sm" : "text-muted-foreground")}>
            {t}
          </button>
        ))}
      </div>
      {tab === "uebersicht" && (
        <div className="space-y-4">
          {v && v.stufe !== "gut" && (
            <div className="flex items-center gap-4 rounded-xl bg-warn-soft p-4">
              <span className="text-2xl font-semibold text-warn tabular-nums">{v.score}</span>
              <div className="flex-1 text-sm">
                <div className="font-medium">Fehlt noch: {v.fehlt.join(", ")}</div>
                {v.hinweis && <div className="text-muted-foreground">{v.hinweis}</div>}
              </div>
              <Button onClick={() => setTab("interview")}>Lücken füllen</Button>
            </div>
          )}
          {!!doks.length && (
            <div className="flex flex-wrap gap-1.5 text-sm">
              {doks.map((d) => (
                <a key={d.id} href={`#daten/dok:${d.id}`} className="rounded-md bg-muted px-2 py-1 text-foreground no-underline hover:bg-accent">
                  {d.titel || d.dateiname}
                </a>
              ))}
            </div>
          )}
          <EckdatenKarte key={JSON.stringify(x.eckdaten)} x={x} neu={() => neu()} />
          <StationKarte eckdaten={false} key={x.yaml} obj={x.obj} altId={x.id} gespeichert={(id) => neu(id !== x.id ? id : undefined)} />
        </div>
      )}
      {tab === "interview" && <DatenInterview stationKey={x.id} start={start} geaendert={() => neu()} />}
      {tab === "freitext" && <Freitext station={x} neu={() => neu()} />}
      {tab === "yaml" && (
        <div className="space-y-3">
          <Textarea className="min-h-[30rem] font-mono text-[13px]" value={yaml} onChange={(e) => setYaml(e.target.value)} />
          <Button
            onClick={() =>
              put<{ id: string }>("/api/daten/stationen", { yaml, alte_id: x.id })
                .then((r) => {
                  toast.success("Gespeichert")
                  neu(r.id !== x.id ? r.id : undefined)
                })
                .catch((e) => toast.error(fehlertext(e)))
            }
          >
            Speichern
          </Button>
        </div>
      )}
    </div>
  )
}

/** Eins der drei Interviews, darüber die Zeitachse, um zwischen ihnen zu wechseln. */
function Erzaehlen({ t, aktiv, children }: { t: string; aktiv: Abschnitt; children: React.ReactNode }) {
  const stand = useDaten<Einrichtung>("/api/einrichtung")
  useBeiAenderung(stand.neu)
  return (
    <div>
      <div className="mb-8 min-h-14">{stand.daten && <Zeitachse stand={stand.daten} aktiv={aktiv} />}</div>
      <Titel t={t}>{children}</Titel>
    </div>
  )
}

const Titel = ({ t, children }: { t: string; children: React.ReactNode }) => (
  <div>
    <h2 className="mb-5 text-2xl font-semibold">{t}</h2>
    {children}
  </div>
)

function Gruppe({ titel, children }: { titel: string; children: React.ReactNode }) {
  return (
    <div className="mb-4">
      <div className="mb-1 px-2 text-xs font-semibold text-muted-foreground uppercase">{titel}</div>
      <div className="space-y-px">{children}</div>
    </div>
  )
}

function Eintrag({ an, ziel, aus, children }: { an: boolean; ziel: string; aus?: boolean; children: React.ReactNode }) {
  return (
    <a
      href={ziel ? `#daten/${encodeURIComponent(ziel)}` : "#daten"}
      className={cn("group flex items-start gap-2 rounded-lg px-2 py-1.5 text-sm text-foreground no-underline", an ? "bg-primary text-primary-foreground" : "hover:bg-muted", aus && !an && "opacity-50")}
    >
      {children}
    </a>
  )
}

function Ring({ stufe, oben = false }: { stufe?: string; oben?: boolean }) {
  return <span className={cn("size-2 shrink-0 rounded-full", oben && "mt-1.5", stufe === "gut" ? "bg-brand" : stufe === "mittel" ? "bg-warn" : stufe === "luecken" ? "bg-destructive" : "bg-muted-foreground/30")} />
}
