import { useState } from "react"
import { ArrowUpRight, Copy } from "lucide-react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { fehlertext, post, put } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import { datum } from "@/lib/format"
import { imHintergrund } from "@/lib/hintergrund"
import { gehe } from "@/lib/router"
import { cn } from "@/lib/utils"
import { MailEntwurf } from "./heute-mail"
import { EBENE, EMAIL_QUELLE, STATUS, type FirmaVoll, type KontaktVoll, type KontakteDaten } from "./kontakte-typen"

const kopieren = async (t: string) => {
  try {
    await navigator.clipboard.writeText(t)
    toast.success("Kopiert")
    return true
  } catch {
    toast.error("Zwischenablage nicht erreichbar")
    return false
  }
}

export function KontaktKarte({ f, k, d }: { f: FirmaVoll; k: KontaktVoll; d: KontakteDaten }) {
  const [mail, setMail] = useState(false)
  const body = { firma: f.id, kontakt: k.id }
  const tun = (fn: () => Promise<unknown>, ok?: string) => async () => {
    try {
      await fn()
      if (ok) toast.success(ok)
    } catch (e) {
      toast.error(fehlertext(e))
    }
    geaendert()
  }
  const status = (s: string) => tun(() => put("/api/suche/kontakte/status", { ...body, status: s }), `${k.name}: ${STATUS[s]}`)
  const job = (titel: string, pfad: string, extra = {}) => () => imHintergrund(titel, pfad, { ...body, ...extra }, () => `${titel}: fertig`)
  const linkedin = (text?: string) => async () => {
    if (text && !await kopieren(text)) return
    location.assign(k.linkedin_url || k.linkedin_suche)
  }
  const n = k.nachrichten
  const schritt = naechster(f, k, { status, job, linkedin })

  return (
    <article className={cn("rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]", k.status === "abgelegt" && "opacity-50")}>
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className="text-[17px] font-semibold">{k.name}</span>
            {k.prioritaet === 1 && <span className="rounded bg-brand-soft px-1.5 py-0.5 text-xs font-medium text-brand-ink">zuerst</span>}
            {k.ebene && <span className="rounded bg-muted px-1.5 py-0.5 text-xs">{EBENE[k.ebene] ?? k.ebene}</span>}
            {k.nachfassen && <span className="rounded bg-warn-soft px-1.5 py-0.5 text-xs text-warn">nachfassen</span>}
          </div>
          <p className="text-sm text-muted-foreground">{k.rolle}</p>
        </div>
        <Select value={k.status} onValueChange={(s) => void status(s)()}>
          <SelectTrigger size="sm" className="w-auto border-0 bg-muted shadow-none">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {Object.entries(STATUS).map(([s, t]) => (
              <SelectItem key={s} value={s}>
                {t}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </div>
      <p className="mt-3 text-[15px]">{k.warum}</p>
      {k.aufhaenger && <p className="mt-1 text-sm text-muted-foreground">Aufhänger: {k.aufhaenger}</p>}

      {schritt && (
        <div className="mt-4 flex flex-wrap items-center gap-2 rounded-lg bg-muted px-3 py-2.5">
          <span className="mr-auto text-sm font-medium">{schritt.was}</span>
          {schritt.knoepfe}
        </div>
      )}

      {n?.notiz && (
        <div className="mt-4 text-sm">
          <Entwurf titel={`Vernetzungsnotiz · ${n.notiz.length}/300`} text={n.notiz} />
        </div>
      )}

      <details className="mt-4 text-sm">
        <summary className="cursor-pointer font-medium text-muted-foreground">Recherche und weitere Optionen</summary>
        <div className="mt-3 space-y-3">
          {k.status !== "abgelegt" && <Kaltmail f={f} k={k} d={d} job={job} oeffnen={() => setMail(true)} />}
          <div className="flex flex-wrap gap-3">
            {k.linkedin_url && <Link href={k.linkedin_url}>LinkedIn</Link>}
            <Link href={k.linkedin_suche}>LinkedIn-Suche</Link>
            {k.quelle_url && <Link href={k.quelle_url}>Quelle</Link>}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {k.email ? (
              <>
                <span>{k.email}</span>
                <span className="text-muted-foreground">{EMAIL_QUELLE[k.email_quelle] ?? k.email_quelle}</span>
                {k.email_status && k.email_status !== "valid" && <span className="text-destructive">{k.email_status}</span>}
                <Button size="icon-xs" variant="ghost" aria-label="Kopieren" onClick={() => kopieren(k.email)}>
                  <Copy />
                </Button>
              </>
            ) : (
              <span className="text-muted-foreground">keine Adresse</span>
            )}
          </div>
          <Textarea
            rows={2}
            defaultValue={k.notiz ?? ""}
            placeholder="Eigene Notiz"
            onBlur={(e) => e.target.value !== (k.notiz ?? "") && void tun(() => put("/api/suche/kontakte/notiz", { ...body, notiz: e.target.value }))()}
          />
          {n && (
            <div className="space-y-3">
              {(n.nachfassen || n.nachricht) && <Entwurf titel="Nachfassen" text={(n.nachfassen || n.nachricht)!} />}
              {n.email_text && <Entwurf titel="E-Mail" text={`${n.email_betreff}\n\n${n.email_text}`} />}
            </div>
          )}
          <Button size="xs" variant="ghost" onClick={job("LinkedIn-Entwürfe", "/api/suche/kontakte/nachrichten", { anders: !!n })}>
            {n ? "LinkedIn-Entwürfe neu schreiben" : "LinkedIn-Entwürfe schreiben"}
          </Button>
        </div>
      </details>

      {mail && k.kaltmail && (
        <MailEntwurf
          offen
          zu={() => setMail(false)}
          an={{ id: k.id, name: k.name, rolle: k.rolle, status: k.status, email: k.email }}
          entwurf={k.kaltmail}
          oeffnen={() => post("/api/suche/kontakte/kaltmail/oeffnen", body)}
          erledigt={async () => {
            await status("gemailt")()
          }}
        />
      )}
    </article>
  )
}

type Werkzeug = {
  status: (s: string) => () => Promise<void>
  job: (t: string, p: string, extra?: object) => () => Promise<unknown>
  linkedin: (text?: string) => () => Promise<void>
}

/** Genau ein nächster Schritt je Kontakt, mit den passenden Knöpfen. */
function naechster(f: FirmaVoll, k: KontaktVoll, w: Werkzeug): { was: string; knoepfe: React.ReactNode } | null {
  const n = k.nachrichten
  const s = k.status
  const knopf = (text: string, fn: () => void, haupt = false) => (
    <Button size="sm" variant={haupt ? "default" : "secondary"} onClick={fn}>
      {text}
    </Button>
  )
  const bewerben =
    f.treffer_ids?.length &&
    knopf("Bewerbung mit Kontakt", async () => {
      const bid = await imHintergrund<string>("Bewerbung wird erstellt", "/api/suche/treffer/bewerbung", { id: f.treffer_ids![0], firma: f.id, kontakt: k.id }, () => "Bewerbung fertig")
      if (bid) gehe(`b/${encodeURIComponent(bid)}`)
    })
  if (s === "abgelegt") return null
  if ((!n?.notiz?.trim() || n.notiz.length > 300) && s === "vorgeschlagen") {
    if (!k.person) return { was: "Persönlichen Aufhänger finden", knoepfe: knopf("Recherchieren", w.job(`${k.name} recherchieren`, "/api/suche/kontakte/person"), true) }
    if (!k.person.tragfaehig) return { was: "Kein belegter Aufhänger", knoepfe: knopf("Neu recherchieren", w.job(`${k.name} recherchieren`, "/api/suche/kontakte/person")) }
    return { was: "Auf LinkedIn vernetzen", knoepfe: knopf("Notiz schreiben", w.job("LinkedIn-Notiz", "/api/suche/kontakte/nachrichten"), true) }
  }
  if (s === "vorgeschlagen" && n)
    return { was: "Vernetzen mit Notiz", knoepfe: <>{knopf("Notiz kopieren, LinkedIn öffnen", w.linkedin(n.notiz), true)}{knopf("Anfrage gesendet", w.status("angefragt"))}</> }
  if (s === "angefragt") return { was: k.nachfassen ? "Seit einer Woche keine Reaktion" : "Wartet auf Annahme", knoepfe: <>{knopf("Vernetzt", w.status("vernetzt"))}{knopf("Hat geantwortet", w.status("geantwortet"))}</> }
  if (s === "vernetzt" || s === "geschrieben")
    return {
      was: k.nachfassen ? "Kurz nachfassen" : "Wartet auf Antwort",
      knoepfe: (
        <>
          {k.nachfassen && (n?.nachfassen || n?.nachricht
            ? knopf("Nachfassen kopieren", w.linkedin(n.nachfassen || n.nachricht), true)
            : knopf("Nachricht entwerfen", w.job("LinkedIn-Nachricht", "/api/suche/kontakte/nachrichten"), true))}
          {k.nachfassen && knopf("Nachgefasst", w.status("geschrieben"))}
          {knopf("Hat geantwortet", w.status("geantwortet"))}
        </>
      ),
    }
  if (s === "gemailt") return { was: k.nachfassen ? "Kurz nachfassen" : "Wartet auf Antwort", knoepfe: <>{k.nachfassen && knopf("Nachgefasst", w.status("geschrieben"))}{knopf("Hat geantwortet", w.status("geantwortet"), true)}</> }
  if (s === "geantwortet") return { was: "Gespräch vereinbaren oder bewerben", knoepfe: <>{knopf("Gespräch", w.status("gespraech"), true)}{bewerben}</> }
  if (s === "gespraech") return { was: "Bewerben mit Empfehlung", knoepfe: bewerben || null }
  return null
}

function Kaltmail({ f, k, d, job, oeffnen }: { f: FirmaVoll; k: KontaktVoll; d: KontakteDaten; job: Werkzeug["job"]; oeffnen: () => void }) {
  const p = k.person
  const m = k.kaltmail
  if (!p) return null
  const max = m?.max_woerter || d.kaltmail_max || 90
  const schreiben = (art: string) => job("Kaltmail", "/api/suche/kontakte/kaltmail", { art, erzwingen: !p.tragfaehig })
  return (
    <div className="mt-4 border-t pt-4 text-sm">
      <div className="flex items-center gap-2">
        <span className={cn("size-1.5 rounded-full", p.tragfaehig ? "bg-brand" : "bg-warn")} />
        <span className="font-medium">{p.tragfaehig ? "Aufhänger gefunden" : "Kein tragfähiger Aufhänger"}</span>
        <span className="text-muted-foreground">{datum(p.zeit)}</span>
      </div>
      {p.aufhaenger && <p className="mt-1 text-brand-ink">{p.aufhaenger}</p>}
      {!p.tragfaehig && p.grund && <p className="mt-1 text-muted-foreground">{p.grund}</p>}
      {!!p.fakten?.length && (
        <ul className="mt-2 space-y-0.5 text-muted-foreground">
          {p.fakten.map((x) => (
            <li key={x.fakt}>
              {x.fakt}{" "}
              <a href={x.url} rel="noreferrer">
                Quelle
              </a>
            </li>
          ))}
        </ul>
      )}
      {m && (
        <button onClick={oeffnen} className="mt-3 block w-full rounded-lg bg-muted p-3 text-left hover:bg-accent">
          <div className="flex justify-between gap-2">
            <span className="font-semibold">{m.betreff}</span>
            <span className={m.woerter > max ? "text-destructive" : "text-muted-foreground"}>
              {m.woerter}/{max}
            </span>
          </div>
          <p className="mt-1 line-clamp-2 text-muted-foreground">{m.text}</p>
        </button>
      )}
      <div className="mt-3 flex flex-wrap gap-2">
        {!!f.treffer_ids?.length && (
          <Button size="xs" variant={m ? "ghost" : "default"} onClick={schreiben("stelle")}>
            {p.tragfaehig ? "Kaltmail zur Stelle" : "Trotzdem zur Stelle"}
          </Button>
        )}
        <Button size="xs" variant={m || f.treffer_ids?.length ? "ghost" : "default"} onClick={schreiben("coffee")}>
          {p.tragfaehig ? "Coffee-Chat-Mail" : "Trotzdem Coffee Chat"}
        </Button>
        <Button size="xs" variant="ghost" className="text-muted-foreground" onClick={job(`${k.name} recherchieren`, "/api/suche/kontakte/person")}>
          Neu recherchieren
        </Button>
      </div>
    </div>
  )
}

const Link = ({ href, children }: { href: string; children: React.ReactNode }) => (
  <a href={href} rel="noreferrer" className="inline-flex items-center gap-0.5">
    {children} <ArrowUpRight className="size-3" />
  </a>
)

function Entwurf({ titel, text, warnung }: { titel: string; text: string; warnung?: string }) {
  return (
    <div>
      <div className="mb-1 flex items-center gap-2">
        <span className="font-medium">{titel}</span>
        {warnung && <span className="text-destructive">{warnung}</span>}
        <Button size="icon-xs" variant="ghost" className="ml-auto" aria-label="Kopieren" onClick={() => kopieren(text)}>
          <Copy />
        </Button>
      </div>
      <p className="rounded-lg bg-muted p-3 whitespace-pre-wrap">{text}</p>
    </div>
  )
}
