import { useEffect, useState } from "react"
import { toast } from "sonner"
import { Abschnitt, EinstellungsReiter, Fehler, Leer, Seite } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Switch } from "@/components/ui/switch"
import { Textarea } from "@/components/ui/textarea"
import { api, fehlertext, put } from "@/lib/api"
import { useBeiAenderung, useDaten } from "@/lib/daten"
import type { Einstellung } from "@/lib/typen"
import { cn } from "@/lib/utils"

export function Einstellungen() {
  const liste = useDaten<Einstellung[]>("/api/einstellungen")
  useBeiAenderung(liste.neu)

  const setzen = async (e: Einstellung, wert: unknown) => {
    try {
      await put("/api/einstellungen", { werte: { [e.pfad]: wert } })
      toast.success("Gespeichert", { description: e.titel })
      void liste.neu()
    } catch (err) {
      toast.error(fehlertext(err))
    }
  }

  return (
    <Seite titel="Einstellungen">
      <EinstellungsReiter aktiv="einstellungen" />
      <Abschnitt titel="Bewerbungen">
        {liste.fehler && <Fehler>{liste.fehler}</Fehler>}
        {!liste.daten && !liste.fehler && <Leer>lädt …</Leer>}
        <ul className="divide-y">
          {liste.daten?.map((e) => (
            <li key={e.pfad} className="flex items-center justify-between gap-6 py-3 text-[15px]">
              <span>{e.titel}</span>
              {e.art === "bool" ? (
                <Switch checked={!!e.wert} onCheckedChange={(c) => setzen(e, c)} />
              ) : (
                <Select value={String(e.wert)} onValueChange={(v) => setzen(e, typeof e.art[0] === "number" ? Number(v) : v)}>
                  <SelectTrigger size="sm" className="w-44">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {(e.art as (string | number)[]).map((v) => (
                      <SelectItem key={String(v)} value={String(v)}>
                        {e.texte?.[String(v)] ?? String(v)}
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              )}
            </li>
          ))}
        </ul>
      </Abschnitt>
      <Hunter />
      <Regeln />
    </Seite>
  )
}

/** Regeln für jede Bewerbung (daten/regeln*.md). Gelernte Regeln landen hier automatisch. */
function Regeln() {
  const [art, setArt] = useState<"cv" | "anschreiben">("cv")
  const [text, setText] = useState<string | null>(null)
  const [fehler, setFehler] = useState("")
  useEffect(() => {
    setText(null)
    api<{ text: string }>(`/api/regeln?art=${art}`).then(
      (r) => setText(r.text),
      (e) => setFehler(fehlertext(e)),
    )
  }, [art])
  const speichern = async () => {
    try {
      await put(`/api/regeln?art=${art}`, { text })
      toast.success("Regeln gespeichert")
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <Abschnitt
      titel="Regeln"
      aktionen={
        <div className="flex gap-3 text-sm">
          {(
            [
              ["cv", "Lebenslauf"],
              ["anschreiben", "Anschreiben und E-Mail"],
            ] as const
          ).map(([k, l]) => (
            <button key={k} onClick={() => setArt(k)} className={cn(art === k ? "text-foreground underline underline-offset-4" : "text-muted-foreground hover:text-foreground")}>
              {l}
            </button>
          ))}
        </div>
      }
    >
      <p className="mt-3 mb-3 text-sm text-muted-foreground">
        Gelten für jede Bewerbung. Wünsche in einer einzelnen Bewerbung gelten nur dort; was immer gelten soll, steht hier.
      </p>
      {fehler && <Fehler>{fehler}</Fehler>}
      <Textarea className="min-h-[28rem] bg-card font-mono text-[13px] leading-relaxed" value={text ?? ""} disabled={text === null} onChange={(e) => setText(e.target.value)} />
      <Button className="mt-3" onClick={speichern} disabled={text === null}>
        Speichern
      </Button>
    </Abschnitt>
  )
}


type HunterKonto = { schluessel: boolean; plan?: string; verbraucht?: number | null; verfuegbar?: number | null; fehler?: string }

/** Hunter.io für Kaltmail-Adressen: Schlüssel eintragen (bleibt lokal in suche/schluessel.yaml) und Guthaben sehen. */
function Hunter() {
  const konto = useDaten<HunterKonto>("/api/suche/hunter")
  const [wert, setWert] = useState("")
  const speichern = async (schluessel: string) => {
    try {
      await put("/api/suche/hunter", { schluessel })
      toast.success(schluessel ? "Hunter-Schlüssel gespeichert" : "Hunter-Schlüssel entfernt")
      setWert("")
      void konto.neu()
    } catch (err) {
      toast.error(fehlertext(err))
    }
  }
  const k = konto.daten
  const rest = k?.verfuegbar != null && k?.verbraucht != null ? k.verfuegbar - k.verbraucht : null
  return (
    <Abschnitt titel="Hunter.io (E-Mail-Adressen)">
      {k?.schluessel ? (
        <div className="flex items-center justify-between gap-6 py-3 text-[15px]">
          <span>
            {k.fehler ? <span className="text-destructive">{k.fehler}</span>
              : `Verbunden${k.plan ? `, Plan ${k.plan}` : ""}${rest != null ? `: ${rest} von ${k.verfuegbar} Credits übrig diesen Monat` : ""}`}
          </span>
          <Button variant="ghost" size="sm" onClick={() => speichern("")}>Entfernen</Button>
        </div>
      ) : (
        <form className="flex items-center gap-2 py-3" onSubmit={(e) => { e.preventDefault(); if (wert.trim()) void speichern(wert.trim()) }}>
          <Input type="password" autoComplete="off" placeholder="API-Schlüssel von hunter.io/api-keys" value={wert} onChange={(e) => setWert(e.target.value)} />
          <Button type="submit" disabled={!wert.trim()}>Speichern</Button>
        </form>
      )}
    </Abschnitt>
  )
}
