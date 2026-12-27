// Stellensuche und Sichten sind vorerst aus (zu ungenau). Der Code bleibt für später, eingebunden ist er nicht.
import { useState } from "react"
import { Search } from "lucide-react"
import { Abschnitt, Seite, Weiter } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Textarea } from "@/components/ui/textarea"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import { datum } from "@/lib/format"
import { imHintergrund } from "@/lib/hintergrund"
import type { Treffer } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { Firmenliste } from "./finden-firmen"
import { Links } from "../warteschlange"

type Kategorie = { id: string; name: string; suchbegriffe: string[]; aktiv?: boolean }
type Lauf = { kategorie: string; zeit: string; roh: number; behalten: number; neu: number; quellen: Record<string, { roh: number; fehler?: string }> }
type Ergebnis = {
  lauf?: { neu: number }
  bewertung?: { bewertet: number; offen: number }
  bewertet?: number
  firmen?: { neu_firmen: number }
  firmen_fehler?: string
  bewertung_fehler?: string
}

/** Schritt 1: Stellen hereinholen, entweder per Suchlauf oder als Links. */
export function Finden() {
  const profil = useDaten<{ profil: { kategorien: Kategorie[] } | null }>("/api/suche/profil")
  const tr = useDaten<{ treffer: Treffer[]; laeufe: Lauf[] }>("/api/suche/treffer")
  useBeiAenderung(tr.neu)
  const kats = profil.daten?.profil?.kategorien ?? []
  const [wahl, setWahl] = useState<string | null>(null)
  const kat = kats.find((k) => k.id === wahl) ?? kats.find((k) => k.aktiv !== false) ?? kats[0]
  const treffer = tr.daten?.treffer ?? []
  const offen = treffer.filter((t) => t.status === "neu" && !t.urteil).length

  return (
    <Seite titel="Finden">
      <Links />

      <Abschnitt titel="Suchen" className="mt-14" aktionen={<a href="#daten/suche" className="text-sm text-muted-foreground">Suchprofil</a>}>
        {profil.daten && !kats.length && (
          <div className="rounded-xl bg-muted p-6">
            <p className="font-medium">Noch kein Suchprofil.</p>
            <Button className="mt-3" asChild>
              <a href="#daten/suche">Profil anlegen</a>
            </Button>
          </div>
        )}
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {kats.map((k) => {
            const n = treffer.filter((t) => t.kategorien.includes(k.id)).length
            const lauf = tr.daten?.laeufe.find((l) => l.kategorie === k.id)
            return (
              <button
                key={k.id}
                onClick={() => setWahl(k.id)}
                className={cn(
                  "rounded-xl p-4 text-left transition-colors",
                  kat?.id === k.id ? "bg-primary text-primary-foreground" : "bg-muted hover:bg-accent",
                  k.aktiv === false && kat?.id !== k.id && "opacity-60",
                )}
              >
                <div className="font-semibold">{k.name}</div>
                <div className={cn("mt-1 text-sm", kat?.id === k.id ? "text-primary-foreground/60" : "text-muted-foreground")}>
                  {n} Treffer{lauf ? ` · ${datum(lauf.zeit)}` : ""}
                </div>
              </button>
            )
          })}
        </div>
        {kat && <Suchlauf key={kat.id} kat={kat} ohne={treffer.filter((t) => !t.bewertung && t.status !== "ausgeblendet" && t.kategorien.includes(kat.id)).length} />}
      </Abschnitt>

      <Firmenliste />
      {!!offen && <Weiter ziel="sichten" text="Weiter zum Sichten" zahl={offen} />}
    </Seite>
  )
}

const SPEICHER = "su_anpassung"
function anpassung(kid: string): { orte: string; wunsch: string } {
  try {
    return JSON.parse(localStorage.getItem(SPEICHER) || "{}")[kid] || { orte: "", wunsch: "" }
  } catch {
    return { orte: "", wunsch: "" }
  }
}
function merken(kid: string, a: { orte: string; wunsch: string }) {
  try {
    localStorage.setItem(SPEICHER, JSON.stringify({ ...JSON.parse(localStorage.getItem(SPEICHER) || "{}"), [kid]: a }))
  } catch {
    /* ohne Speicher gilt die Eingabe trotzdem für diese Suche */
  }
}

function Suchlauf({ kat, ohne }: { kat: Kategorie; ohne: number }) {
  const [firmen, setFirmen] = useState(false)
  const [anp, setAnp] = useState(() => anpassung(kat.id))
  const [mehr, setMehr] = useState(Boolean(anp.orte || anp.wunsch))
  const [laeuft, setLaeuft] = useState(false)
  const orte = anp.orte.split(/[,;]/).map((s) => s.trim()).filter(Boolean)
  const aendern = (a: Partial<typeof anp>) => {
    const neu = { ...anp, ...a }
    setAnp(neu)
    merken(kat.id, neu)
  }

  const starten = async (pfad: string, body: object, titel: string) => {
    setLaeuft(true)
    await imHintergrund<Ergebnis>(titel, pfad, body, (r) => {
      const b = r.bewertung ?? (r.bewertet !== undefined ? { bewertet: r.bewertet, offen: 0 } : undefined)
      return (
        [r.lauf && `${r.lauf.neu} neue Stellen`, r.firmen && `${r.firmen.neu_firmen} neue Firmen`, b && `${b.bewertet} bewertet`, r.firmen_fehler && "Firmensuche fehlgeschlagen", r.bewertung_fehler && "Bewerten fehlgeschlagen"]
          .filter(Boolean)
          .join(", ") || "Fertig"
      )
    })
    setLaeuft(false)
  }

  return (
    <div className="mt-3 rounded-xl bg-card p-5 shadow-[0_0_0_1px_var(--border)]">
      <p className="text-sm text-muted-foreground">{kat.suchbegriffe.join(", ") || "keine Suchbegriffe"}</p>
      <div className="mt-4 flex flex-wrap items-center gap-x-6 gap-y-3">
        <label className="flex items-center gap-2 text-sm">
          <Checkbox checked={firmen} onCheckedChange={(c) => setFirmen(c === true)} />
          Auch Firmen für Initiativbewerbungen
        </label>
        <button className="text-sm text-muted-foreground hover:text-foreground" onClick={() => setMehr(!mehr)}>
          {orte.length || anp.wunsch ? "Anpassungen aktiv" : "Anpassen"}
        </button>
        <div className="ml-auto flex gap-2">
          {!!ohne && (
            <Button variant="secondary" disabled={laeuft} onClick={() => starten("/api/suche/bewerten", { kategorie: kat.id, wunsch: anp.wunsch.trim() }, "Claude bewertet")}>
              {ohne} bewerten
            </Button>
          )}
          <Button
            disabled={laeuft}
            onClick={() => starten("/api/suche/finden", { kategorie: kat.id, bewerten: true, firmen, orte, wunsch: anp.wunsch.trim() }, `Suche: ${kat.name}`)}
          >
            <Search />
            {laeuft ? "Sucht …" : "Suchen"}
          </Button>
        </div>
      </div>
      {mehr && (
        <div className="mt-4 grid gap-2 border-t pt-4">
          <Input placeholder="Nur diese Orte, z. B. Aachen, Köln" value={anp.orte} onChange={(e) => aendern({ orte: e.target.value })} />
          <Textarea rows={2} placeholder="Wunsch an Claude, z. B. nur Startups mit eigener Hardware" value={anp.wunsch} onChange={(e) => aendern({ wunsch: e.target.value })} />
        </div>
      )}
    </div>
  )
}
