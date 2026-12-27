import { useState } from "react"
import { toast } from "sonner"
import { DiktatFeld } from "@/components/diktat-feld"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { fehlertext, jobStarten, put } from "@/lib/api"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { datum } from "@/lib/format"
import { slug, type KontakteFirma, type Treffer } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { EMPFEHLUNG, LEADS, TYPEN, type Detail } from "./bewerbung-typen"
import { Passung as PassZahl } from "@/components/passung"

export function PassungReiter({ d }: { d: Detail }) {
  const m = d.meta
  const p = m.passung
  const ton: Record<string, string> = { erfuellt: "text-brand-ink", teilweise: "text-warn", fehlt: "text-destructive" }
  return (
    <div className="space-y-5 text-sm">
      {p ? (
        <div className="flex gap-4">
          <PassZahl wert={p.score} />
          <div>
            <div className="font-semibold">{EMPFEHLUNG[p.empfehlung] ?? p.empfehlung}</div>
            <p className="mt-1 text-muted-foreground">{p.fazit}</p>
          </div>
        </div>
      ) : (
        <p className="text-muted-foreground">Noch keine Einschätzung. Sie entsteht beim nächsten Umsetzen.</p>
      )}
      {!!m.warnungen?.length && <p className="rounded-lg bg-destructive/8 p-3 text-destructive">{m.warnungen.join(" ")}</p>}
      {!!p?.staerken?.length && <Liste titel="Passt" punkte={p.staerken} />}
      {!!p?.luecken?.length && (
        <div>
          <h3 className="mb-1 font-semibold">Fehlt</h3>
          <ul className="space-y-2">
            {p.luecken.map((l) => (
              <li key={l.was}>
                <span className={cn("mr-2 text-xs font-semibold uppercase", l.gewicht === "hoch" ? "text-destructive" : l.gewicht === "mittel" ? "text-warn" : "text-muted-foreground")}>{l.gewicht}</span>
                {l.was}
                <div className="text-muted-foreground">→ {l.wie_schliessen}</div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!p?.richtungen?.length && <Liste titel="Für solche Stellen" punkte={p.richtungen} />}
      {d.stelle.zusammenfassung && <Absatz titel="Die Stelle">{d.stelle.zusammenfassung}</Absatz>}
      {m.begruendung && <Absatz titel="Schwerpunkte im Lebenslauf">{m.begruendung}</Absatz>}
      {!!d.weggelassen?.length && <Absatz titel="Weggelassen">{d.weggelassen.join(" · ")}</Absatz>}
      {!!m.abdeckung?.length && (
        <div>
          <h3 className="mb-1 font-semibold">Anforderungen</h3>
          <ul className="space-y-2">
            {m.abdeckung.map((a) => (
              <li key={a.anforderung}>
                <span className={cn("mr-2 text-xs font-semibold", ton[a.status])}>{a.status}</span>
                {a.anforderung}
                <div className="text-muted-foreground">{a.beleg}</div>
              </li>
            ))}
          </ul>
        </div>
      )}
      {!!d.stelle.keywords?.length && (
        <div className="flex flex-wrap gap-1">
          {d.stelle.keywords.map((k) => (
            <span key={k} className="rounded bg-muted px-1.5 py-0.5 text-xs">
              {k}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

const Liste = ({ titel, punkte }: { titel: string; punkte: string[] }) => (
  <div>
    <h3 className="mb-1 font-semibold">{titel}</h3>
    <ul className="list-disc space-y-1 pl-4">
      {punkte.map((s) => (
        <li key={s}>{s}</li>
      ))}
    </ul>
  </div>
)
const Absatz = ({ titel, children }: { titel: string; children: React.ReactNode }) => (
  <div>
    <h3 className="mb-1 font-semibold">{titel}</h3>
    <p className="text-muted-foreground">{children}</p>
  </div>
)

/** Kontakt und Hinweise: was Claude fürs Anschreiben wissen soll. Auch der Ort, um ein Anschreiben zu erstellen. */
export function KontaktReiter({ d, neuLaden }: { d: Detail; neuLaden: () => void }) {
  const m = d.meta
  const [f, setF] = useState({
    art: m.lead?.art || "portal",
    details: m.lead?.details ?? "",
    hinweise: m.hinweise ?? "",
    typ: m.stil?.typ || "auto",
    anrede: m.stil?.anrede || "auto",
    verfuegbarkeit: m.verfuegbarkeit ?? "",
  })
  const [schreibart, setSchreibart] = useState("auto")
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const enc = encodeURIComponent(m.id)
  const setzen = (k: keyof typeof f) => (v: string) => setF((x) => ({ ...x, [k]: v }))
  const speichern = () => put(`/api/bewerbungen/${enc}/lead`, f)
  const schreiben = async () => {
    setSchritte([])
    try {
      await speichern()
      await jobStarten(`/api/bewerbungen/${enc}/anschreiben`, { art: schreibart }, setSchritte)
      toast.success("Anschreiben fertig")
      neuLaden()
    } catch (e) {
      toast.error(fehlertext(e))
    }
    setSchritte(null)
  }
  const auswahl = (k: "art" | "typ" | "anrede", werte: Record<string, string>, titel: string) => (
    <div className="grid gap-1">
      <Label className="text-xs text-muted-foreground">{titel}</Label>
      <Select value={f[k]} onValueChange={setzen(k)}>
        <SelectTrigger size="sm" className="w-full">
          <SelectValue />
        </SelectTrigger>
        <SelectContent>
          {Object.entries(werte).map(([w, t]) => (
            <SelectItem key={w} value={w}>
              {t}
            </SelectItem>
          ))}
        </SelectContent>
      </Select>
    </div>
  )
  return (
    <div className="space-y-3">
      {auswahl("art", LEADS, "Wie kommt die Bewerbung zustande")}
      <div className="grid grid-cols-2 gap-2">
        {auswahl("typ", { auto: `Auto${d.stelle.unternehmenstyp ? ` (${TYPEN[d.stelle.unternehmenstyp] ?? d.stelle.unternehmenstyp})` : ""}`, ...TYPEN }, "Firmentyp")}
        {auswahl("anrede", { auto: `Auto${d.stelle.anrede_form && d.stelle.anrede_form !== "unklar" ? ` (${d.stelle.anrede_form})` : ""}`, sie: "Sie", du: "Du" }, "Anrede")}
      </div>
      <DiktatFeld rows={3} wert={f.details} setWert={setzen("details")} placeholder="Kontakt oder Hintergrund" />
      <DiktatFeld rows={3} wert={f.hinweise} setWert={setzen("hinweise")} placeholder="Hinweise fürs Anschreiben" />
      <Input value={f.verfuegbarkeit} onChange={(e) => setzen("verfuegbarkeit")(e.target.value)} placeholder="Verfügbarkeit (leer: aus dem Profil)" />
      {schritte ? (
        <JobZeilen schritte={schritte} />
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="secondary"
            onClick={() =>
              speichern()
                .then(() => toast.success("Gespeichert"))
                .catch((e) => toast.error(fehlertext(e)))
            }
          >
            Speichern
          </Button>
          <Select value={schreibart} onValueChange={setSchreibart}>
            <SelectTrigger className="min-w-0 flex-1">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="auto">Art automatisch</SelectItem>
              <SelectItem value="anschreiben">Anschreiben</SelectItem>
              <SelectItem value="motivationsschreiben">Motivationsschreiben</SelectItem>
            </SelectContent>
          </Select>
          <Button className="w-full" onClick={schreiben}>
            {d.anschreiben ? "Neu schreiben" : "Anschreiben schreiben"}
          </Button>
        </div>
      )}
    </div>
  )
}

export function VerlaufReiter({ d }: { d: Detail }) {
  const sv = [...(d.meta.status_verlauf ?? [])].reverse()
  return (
    <div className="space-y-6 text-sm">
      <ol className="space-y-1.5">
        {sv.map((s, i) => (
          <li key={i} className="flex gap-3">
            <span className="w-20 shrink-0 text-muted-foreground tabular-nums">{datum(s.zeit)}</span>
            <span className="font-medium">{s.quelle === "kontakt" ? "Kontakt" : d.status_liste[s.status] ?? s.status}</span>
            {s.notiz && <span className="text-muted-foreground">{s.notiz}</span>}
          </li>
        ))}
      </ol>
      {[...d.feedback].reverse().map((f) => (
        <div key={f.id}>
          <div className="font-semibold">
            {f.dokument === "anschreiben" ? "Anschreiben" : "Lebenslauf"} → v{f.version}
          </div>
          <p className="text-muted-foreground">{f.aenderungen}</p>
          {f.kommentare?.map((k) => <p key={k.text}>„{k.text}“</p>)}
        </div>
      ))}
    </div>
  )
}

type SucheInfo = { firma: string; firmenprofil?: { kurz?: string } | null; stellen: Treffer[]; kontakte: KontakteFirma | null; status_text?: Record<string, string> }

export function FirmaReiter({ bid }: { bid: string }) {
  const r = useDaten<SucheInfo>(`/api/suche/bewerbung/${encodeURIComponent(bid)}`)
  useBeiAenderung(r.neu)
  if (r.fehler) return <p className="text-sm text-destructive">{r.fehler}</p>
  if (!r.daten) return null
  const x = r.daten
  return (
    <div className="space-y-5 text-sm">
      {x.firmenprofil?.kurz && <p>{x.firmenprofil.kurz}</p>}
      {x.stellen.map((t) => (
        <a key={t.id} href={t.url} target="_blank" rel="noopener" className="flex gap-2 text-foreground">
          <PassZahl wert={t.bewertung?.passung} klein />
          <span>{t.typ === "firma" ? "Initiativ" : t.titel}</span>
        </a>
      ))}
      <div>
        <h3 className="mb-1 font-semibold">Kontakte</h3>
        {x.kontakte?.kontakte.length ? (
          <ul className="space-y-1">
            {x.kontakte.kontakte.map((k) => (
              <li key={k.id} className="flex justify-between gap-2">
                <span>
                  {k.name} <span className="text-muted-foreground">{k.rolle}</span>
                </span>
                <span className="text-muted-foreground">{x.status_text?.[k.status] ?? k.status}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-muted-foreground">Noch keine.</p>
        )}
      </div>
      <Button variant="secondary" asChild>
        <a href={`#kontakte/${x.kontakte?.id ?? slug(x.firma)}`}>{x.kontakte ? "Kontakte öffnen" : "Kontakte finden"}</a>
      </Button>
    </div>
  )
}
