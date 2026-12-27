import { useMemo, useState } from "react"
import NumberFlow from "@number-flow/react"
import { ArrowUpRight, LoaderCircle } from "lucide-react"
import { toast } from "sonner"
import { Firmenlogo } from "@/components/firmenlogo"
import { Rundgang } from "@/components/hilfe"
import { Abschnitt, Fehler, Seite } from "@/components/seite"
import { fehlertext, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { relativ } from "@/lib/format"
import { STATUS_TEXT, type Ablauf, type AblaufFirma, type LinkedInLimit, type Vorbereitung, type Bewerbung, type KontakteFirma, type KiStatus, type Warteschlange } from "@/lib/typen"
import { Switch } from "@/components/ui/switch"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"
import { Aufgabe, FirmaZeile, type Aktion } from "./heute-firma"
import { AufgabenFilter, auswaehlen, useAuswahl } from "./heute-filter"
import { Links } from "./warteschlange"

type Anfragen = { linkedin: number; linkedin_woche: number; mail: number; mail_woche: number }
type Kennzahlen = {
  kennzahlen: { abgeschickt: number; antwortquote: number; gespraeche: number; antworten: number; offen: number }
  tage: { abgeschickt: number }[]
  anfragen?: Partial<Anfragen>
}

/** Startseite: alles, was heute von Hand zu tun ist, dazu die wichtigsten Zahlen und was gerade läuft. */
export function Heute({ ki, rundgang = false }: { ki: KiStatus | null; rundgang?: boolean }) {
  const ablauf = useDaten<Ablauf>("/api/ablauf")
  const kontakte = useDaten<{ firmen: KontakteFirma[] }>("/api/suche/kontakte")
  const ws = useDaten<Warteschlange>("/api/warteschlange")
  const bew = useDaten<Bewerbung[]>("/api/bewerbungen")
  const stat = useDaten<Kennzahlen>("/api/statistik")
  const aktiv = !!ki?.jobs.length
  const [wahl, waehlen] = useAuswahl()
  useBeiAenderung(kontakte.neu)
  useBeiAenderung(ablauf.neu)
  useBeiAenderung(ws.neu)
  useBeiAenderung(bew.neu)
  useBeiAenderung(stat.neu)

  const g = useMemo(() => gruppieren(ablauf.daten?.firmen ?? []), [ablauf.daten])
  const kontaktMap = useMemo(() => Object.fromEntries((kontakte.daten?.firmen ?? []).map((f) => [f.id, f])), [kontakte.daten])

  if (ablauf.fehler) return <Seite titel="Heute"><Fehler>{ablauf.fehler}</Fehler></Seite>
  if (!ablauf.daten) return <Seite titel="Heute">{null}</Seite>
  const d = ablauf.daten

  const aktion: Aktion = async (text, fn) => {
    let ok = true
    try {
      await fn()
      toast.success(text)
    } catch (e) {
      ok = false
      toast.error(fehlertext(e))
    }
    geaendert()
    return ok
  }
  const aufgaben = g.hand.flatMap((f) => f.schritte.filter((s) => !s.auto).map((s, i) => ({ f, s, key: `${f.id}-${s.art}-${s.kontakt ?? i}` })))
  const gezeigt = auswaehlen(aufgaben, wahl)
  const schlange = (ws.daten?.eintraege ?? []).filter((e) => e.status === "wartet" || e.status === "laeuft")
  const k = stat.daten?.kennzahlen
  const bewWoche = (stat.daten?.tage ?? []).slice(-7).reduce((a, t) => a + t.abgeschickt, 0)
  const an = stat.daten?.anfragen ?? {}
  const woche = bewWoche + (an.linkedin_woche ?? 0) + (an.mail_woche ?? 0)
  const gesamt = (k?.abgeschickt ?? 0) + (an.linkedin ?? 0) + (an.mail ?? 0)
  const aufteilung = k
    ? `Letzte 7 Tage: ${bewWoche} Bewerbungen, ${an.linkedin_woche ?? 0} LinkedIn-Anfragen, ${an.mail_woche ?? 0} Kaltmails\n`
      + `Insgesamt: ${k.abgeschickt} Bewerbungen, ${an.linkedin ?? 0} LinkedIn-Anfragen, ${an.mail ?? 0} Kaltmails`
    : undefined

  return (
    <Seite
      breit
      titel="Heute"
      unter={new Date().toLocaleDateString("de-DE", { weekday: "long", day: "numeric", month: "long" })}
      aktionen={
        <div data-tour="start" className="flex items-center gap-2">
          <Rundgang fristen={d.fristen} sofort={rundgang} />
        </div>
      }
    >
      <div data-tour="zahlen" className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Zahl titel="Für dich zu tun" wert={aufgaben.length} gruen={!!aufgaben.length} />
        <Zahl titel="Warteschlange" wert={schlange.length} unter={ws.daten?.laeuft ? "läuft gerade" : undefined} ziel="#liste" />
        <Zahl titel="Gesendet, 7 Tage" wert={woche} unter={k ? `${gesamt} insgesamt` : undefined} hinweis={aufteilung} ziel="#statistik" />
        <Zahl titel="Antwortquote" wert={k?.antwortquote ?? 0} prozent unter={k ? `${k.gespraeche} Gespräche` : undefined} ziel="#statistik" />
      </div>

      {d.vorbereitung && <PauseLeiste v={d.vorbereitung} />}
      {d.linkedin && <LinkedInLeiste l={d.linkedin} />}

      <div data-tour="links" className="mt-6">
        <Links kompakt />
      </div>

      {aktiv && <Fortschritt ki={ki} />}
      <Abschnitt titel={<span data-tour="aufgaben">Zu tun</span>} zahl={aufgaben.length || undefined} className="mt-9">
        {!aufgaben.length && <p className="rounded-xl bg-muted px-4 py-3 text-muted-foreground">{nichtsZuTun(g.wartet[0]?.frist, schlange.length)}</p>}
        {!!aufgaben.length && <AufgabenFilter aufgaben={aufgaben} wahl={wahl} waehlen={waehlen} />}
        {!!aufgaben.length && !gezeigt.length && <p className="rounded-xl bg-muted px-4 py-3 text-muted-foreground">In dieser Auswahl ist nichts offen.</p>}
        <div className="space-y-2">
          {gezeigt.map(({ f, s, key }) => (
            <Aufgabe key={key} f={f} s={s} wege={d.wege} kontakte={kontaktMap[f.id]} aktion={aktion} />
          ))}
        </div>
      </Abschnitt>

      <div data-tour="listen" className="mt-12 grid gap-4 md:grid-cols-2 md:[&>*:last-child:nth-child(odd)]:col-span-2">
        {!!g.auto.length && (
          <Kasten titel="Vorbereitung offen" zahl={g.auto.length}>
            {(n) => [
              d.vorbereitung?.pausiert && (
                <p key="pause" className="px-1 pb-2 text-sm text-muted-foreground">Vorbereitung pausiert, hier startet nichts von selbst.</p>
              ),
              !d.vorbereitung?.pausiert && d.vorbereitung?.ki_pause && (
                <p key="ki-pause" className="px-1 pb-2 text-sm text-muted-foreground">
                  KI pausiert{d.vorbereitung.ki_bis ? ` bis ${tagUhr(d.vorbereitung.ki_bis)}` : ""} ({d.vorbereitung.ki_pause}). Hunter-Suchen laufen weiter.
                </p>
              ),
              ...g.auto.slice(0, n).map((f) => <FirmaZeile key={f.id} f={f} wege={d.wege} aktion={aktion} rechts={f.schritte[0]?.text} />),
            ]}
          </Kasten>
        )}
        {!!g.wartet.length && (
          <Kasten titel="Wartet auf Frist" zahl={g.wartet.length}>
            {(n) => g.wartet.slice(0, n).map((f) => <FirmaZeile key={f.id} f={f} wege={d.wege} aktion={aktion} rechts={f.frist ? relativ(f.frist) : f.hinweis} />)}
          </Kasten>
        )}
        {!!g.pausiert.length && (
          <Kasten titel="Antwort bekommen" zahl={g.pausiert.length}>
            {(n) => g.pausiert.slice(0, n).map((f) => <FirmaZeile key={f.id} f={f} wege={d.wege} aktion={aktion} rechts="pausiert" />)}
          </Kasten>
        )}
        <Kasten titel="Zuletzt erstellt" ziel="#liste" leer="Noch keine Bewerbungen.">
          {() =>
            (bew.daten ?? []).slice(0, 5).map((b) => (
              <a key={b.id} href={`#b/${encodeURIComponent(b.id)}`} className="flex items-center gap-3 border-b py-1.5 text-foreground no-underline last:border-b-0 hover:text-foreground/70">
                <Firmenlogo bid={b.id} firma={b.firma} groesse="sm" />
                <span className="min-w-0 flex-1 truncate font-medium">
                  {b.firma || "ohne Firma"}
                </span>
                <span className="shrink-0 text-sm text-muted-foreground">{STATUS_TEXT[b.status]}</span>
              </a>
            ))
          }
        </Kasten>
      </div>
    </Seite>
  )
}

const tagUhr = (iso: string) =>
  new Date(iso).toLocaleString("de-DE", { weekday: "short", day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit" })

/** Schalter „Vorbereitung pausieren“: nichts startet mehr von selbst (Nachholen, Formulare vorausfüllen), laufende
 *  Läufe halten nach dem aktuellen Schritt an. Was man danach per Knopf startet, läuft trotzdem. */
function PauseLeiste({ v }: { v: Vorbereitung }) {
  const pausiert = !!v.pausiert
  const schalten = async (an: boolean) => {
    try {
      await put("/api/ablauf/pause", { pause: an })
      toast.success(an ? "Vorbereitung pausiert, der laufende Schritt wird noch fertig" : "Vorbereitung läuft wieder")
    } catch (e) {
      toast.error(fehlertext(e))
    }
    geaendert()
  }
  const text = pausiert
    ? `Pausiert${v.pausiert_seit ? ` seit ${tagUhr(v.pausiert_seit)}` : ""}. Nichts startet von selbst, Knöpfe funktionieren weiter.`
    : v.laeuft
      ? "Läuft gerade im Hintergrund."
      : "Startet von selbst, sobald etwas vorzubereiten ist."
  return (
    <div className={cn("mt-3 flex items-center gap-3 rounded-xl px-4 py-2.5 text-[15px]", pausiert ? "bg-warn/10" : "bg-muted")}>
      <span className="font-semibold">Vorbereitung</span>
      <span className="min-w-0 flex-1 truncate text-muted-foreground" title={text}>{text}</span>
      <label className="flex shrink-0 items-center gap-2 text-sm">
        Pausieren
        <Switch checked={pausiert} onCheckedChange={schalten} />
      </label>
    </div>
  )
}

/** LinkedIn-Wochenlimit: Schalter „Limit erreicht“ (gezählt wird nicht, vernetzt wird auch außerhalb des Tools).
 *  An heißt: eine Woche keine neuen Einladungen, die Bewerbungen gehen ohne Warten raus. */
function LinkedInLeiste({ l }: { l: LinkedInLimit }) {
  const schalten = async (an: boolean) => {
    try {
      await put("/api/ablauf/linkedin", { pause: an })
      toast.success(an ? "LinkedIn pausiert, Bewerbungen laufen weiter" : "LinkedIn wieder frei")
    } catch (e) {
      toast.error(fehlertext(e))
    }
    geaendert()
  }
  const text = l.pause
    ? `Pausiert bis ${l.frei_ab ? tagUhr(l.frei_ab) : "auf Weiteres"}. Keine neuen Einladungen, Bewerbungen gehen ohne Warten raus.`
    : "Einladungen laufen normal. Schalter an, sobald LinkedIn das Wochenlimit meldet."
  return (
    <div className={cn("mt-3 flex items-center gap-3 rounded-xl px-4 py-2.5 text-[15px]", l.pause ? "bg-warn/10" : "bg-muted")}>
      <span className="font-semibold">LinkedIn</span>
      <span className="min-w-0 flex-1 truncate text-muted-foreground" title={text}>{text}</span>
      <label className="flex shrink-0 items-center gap-2 text-sm">
        Limit erreicht
        <Switch checked={l.pause} onCheckedChange={schalten} />
      </label>
    </div>
  )
}

function Zahl({ titel, wert, unter, hinweis, ziel, prozent = false, gruen = false }: { titel: string; wert: number; unter?: string; hinweis?: string; ziel?: string; prozent?: boolean; gruen?: boolean }) {
  const inhalt = (
    <>
      <div className="flex items-start justify-between gap-2 text-sm text-muted-foreground">
        <span className="sm:truncate">{titel}</span>
        {ziel && <ArrowUpRight className="size-4 shrink-0 opacity-0 transition-opacity group-hover:opacity-100" />}
      </div>
      <NumberFlow
        value={wert}
        format={prozent ? { style: "percent", maximumFractionDigits: 0 } : undefined}
        locales="de-DE"
        className={cn("mt-2 block text-[2rem] leading-none font-semibold tracking-tight tabular-nums", gruen && "text-brand-ink")}
      />
      <div className="mt-1.5 h-5 truncate text-sm text-muted-foreground">{unter}</div>
    </>
  )
  const klasse = "group block min-w-0 rounded-xl bg-muted p-4 text-foreground no-underline"
  const kachel = ziel ? (
    <a href={ziel} className={cn(klasse, "transition-colors hover:bg-accent")}>
      {inhalt}
    </a>
  ) : (
    <div className={klasse}>{inhalt}</div>
  )
  if (!hinweis) return kachel
  return (
    <Tooltip>
      <TooltipTrigger asChild>{kachel}</TooltipTrigger>
      <TooltipContent className="max-w-none whitespace-pre-line">{hinweis}</TooltipContent>
    </Tooltip>
  )
}

const KURZ = 5

/** Kasten fürs Dashboard: höchstens fünf Zeilen, der Rest auf Klick. */
function Kasten({ titel, zahl, ziel, leer, children }: { titel: string; zahl?: number; ziel?: string; leer?: string; children: (n: number) => React.ReactNode }) {
  const [alle, setAlle] = useState(false)
  const zeilen = children(alle ? Infinity : KURZ)
  const hatZeilen = Array.isArray(zeilen) ? zeilen.length > 0 : !!zeilen
  return (
    <section className="min-w-0 rounded-xl bg-card p-4 shadow-[0_0_0_1px_var(--border)]">
      <div className="mb-2 flex items-center justify-between gap-3">
        <h2 className="text-[15px] font-semibold">
          {titel}
          {!!zahl && <span className="ml-2 font-normal text-muted-foreground tabular-nums">{zahl}</span>}
        </h2>
        {ziel && (
          <a href={ziel} className="flex items-center gap-0.5 text-sm text-muted-foreground no-underline hover:text-foreground">
            Alle <ArrowUpRight className="size-3.5" />
          </a>
        )}
      </div>
      {hatZeilen ? zeilen : <p className="py-1.5 text-sm text-muted-foreground">{leer}</p>}
      {!!zahl && zahl > KURZ && (
        <button className="mt-2 text-sm text-muted-foreground hover:text-foreground" onClick={() => setAlle(!alle)}>
          {alle ? "Weniger" : `${zahl - KURZ} weitere`}
        </button>
      )}
    </section>
  )
}

function nichtsZuTun(frist: string | null | undefined, schlange: number) {
  if (frist) return `Nichts zu tun. Nächster Schritt ${relativ(frist)}.`
  if (schlange) return `Nichts zu tun. ${schlange} Links warten in der Warteschlange.`
  return "Nichts zu tun. Neue Links oben einfügen."
}

function gruppieren(f: AblaufFirma[]) {
  const aktiv = f.filter((x) => x.zustand === "aktiv")
  return {
    hand: aktiv.filter((x) => x.schritte.some((s) => !s.auto)),
    auto: aktiv.filter((x) => x.schritte.length && x.schritte.every((s) => s.auto)),
    wartet: aktiv.filter((x) => !x.schritte.length).sort((a, b) => (a.frist || "9").localeCompare(b.frist || "9")),
    pausiert: f.filter((x) => x.zustand === "pausiert"),
  }
}

function Fortschritt({ ki }: { ki: KiStatus | null }) {
  const zeilen = [
    ...(ki?.firmen ?? []),
    ...(ki?.jobs ?? []).filter((j) => j.art !== "vorbereiten" || !ki?.firmen.length).map((j) => ({
      ...j,
      name: j.art === "warteschlange" ? "Warteschlange" : j.art === "vorbereiten" ? "Vorbereitung" : "Auftrag",
    })),
  ]
  return (
    <section data-tour="aktiv" className="mt-4 rounded-xl bg-brand-soft px-4 py-3" aria-label="Laufende Arbeiten">
      <div className="flex items-center gap-2 text-sm font-semibold text-brand-ink">
        <LoaderCircle aria-hidden className="size-4 motion-safe:animate-spin" />
        {zeilen.length ? "Gerade in Arbeit" : "Vorbereitung startet …"}
      </div>
      <ul className="ml-6 space-y-1 text-sm" aria-live="polite">
        {zeilen.map((z) => (
          <li key={z.id} className="mt-1 grid gap-x-3 wrap-anywhere sm:grid-cols-[minmax(8rem,22%)_1fr]">
            <span className="font-medium">{z.name}</span>
            <span className="text-muted-foreground">{z.text}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
