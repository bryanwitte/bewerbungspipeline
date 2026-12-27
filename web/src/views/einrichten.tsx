import { useState } from "react"
import { ArrowRight, Check, ChevronDown } from "lucide-react"
import { toast } from "sonner"
import { Fehler, Seite } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { fehlertext, put } from "@/lib/api"
import { geaendert, useBeiAenderung, useDaten } from "@/lib/daten"
import { gehe } from "@/lib/router"
import { useStammdaten } from "@/lib/stammdaten"
import type { Einrichtung } from "@/lib/typen"
import { cn } from "@/lib/utils"
import { FotoFeld, MotivationFormular, StammdatenFormular } from "./einrichten-formulare"

type Id = Einrichtung["punkte"][number]["id"]
const TEXT: Record<Id, { titel: string; unter: string; da: string }> = {
  ki: { titel: "KI verbinden", unter: "Die App arbeitet über dein Claude- oder ChatGPT-Abo.", da: "Claude oder Codex ist verbunden" },
  pdf: { titel: "PDF erzeugen", unter: "Dafür braucht es Microsoft Word oder LibreOffice.", da: "" },
  person: { titel: "Über dich", unter: "Name, Kontakt und Sprachen für den Kopf deiner Unterlagen", da: "Name, Kontakt und Sprachen sind da" },
  foto: { titel: "Bewerbungsfoto", unter: "Ohne Foto bleibt im deutschen Lebenslauf ein grauer Platzhalter", da: "Foto ist da" },
  stationen: { titel: "Deine Stationen", unter: "Jobs, Studium, Projekte. Claude fragt dich dazu aus, eine reicht für den Anfang.", da: "" },
  motivation: { titel: "Deine Motivation", unter: "Ein paar Sätze in deinen Worten, sie machen das Anschreiben persönlich", da: "Fließt in deine Anschreiben ein" },
  suchprofil: { titel: "Was du suchst", unter: "Zeitraum, Bereiche und Orte, in einem kurzen Gespräch mit Claude", da: "Suchprofil ist da" },
}

/** Einrichten: ersetzt beim ersten Start die leere Heute-Seite und bleibt unter #einrichten erreichbar. */
export function Einrichten({ umsehen }: { umsehen?: () => void }) {
  const e = useDaten<Einrichtung>("/api/einrichtung")
  const { daten: person, neu: personNeu } = useStammdaten()
  useBeiAenderung(e.neu)
  const [gewaehlt, setGewaehlt] = useState<Id | "" | null>(null)
  if (e.fehler) return <Seite titel="Einrichten"><Fehler>{e.fehler}</Fehler></Seite>
  if (!e.daten || !person) return null

  const { punkte, bereit, fertig, stationen, pdf } = e.daten
  const zu = (p: Einrichtung["punkte"][number]) => p.erledigt || p.uebersprungen
  const anzahl = punkte.filter(zu).length
  // Ohne eigene Wahl ist der nächste offene Schritt aufgeklappt
  const offen = gewaehlt ?? punkte.find((p) => !zu(p))?.id ?? ""
  const weiter = () => {
    void personNeu()
    setGewaehlt(null)
  }
  const ueberspringen = async (punkt: Id, an: boolean) => {
    try {
      await put("/api/einrichtung/ueberspringen", { punkt, an })
      setGewaehlt(an ? null : punkt)
      geaendert()
    } catch (err) {
      toast.error(fehlertext(err))
    }
  }
  const inhalt: Record<Id, React.ReactNode> = {
    ki: <Hinweis>Installiere Claude Code, starte im Terminal einmal <code>claude</code> und melde dich an. Danach hier neu laden.</Hinweis>,
    pdf: pdf
      ? <Hinweis>Beim ersten PDF fragt macOS, ob das Terminal Word steuern darf. Einmal erlauben genügt.</Hinweis>
      : <Hinweis>Installiere eins von beiden und lade die Seite neu. Bis dahin entstehen nur Word-Dateien.</Hinweis>,
    person: <StammdatenFormular start={person} fertig={weiter} />,
    foto: <FotoFeld vorhanden={!!punkte.find((p) => p.id === "foto")?.erledigt} fertig={weiter} />,
    stationen: (
      <div className="flex flex-wrap gap-2">
        <Button onClick={() => gehe("daten/neu")}>{stationen ? "Weitere Station" : "Erste Station anlegen"} <ArrowRight /></Button>
        <Button variant="secondary" onClick={() => gehe("daten/dokumente")}>Zeugnisse hochladen</Button>
        {stationen > 0 && <Button variant="secondary" onClick={() => gehe("daten/fehlt")}>Was fehlt noch?</Button>}
      </div>
    ),
    motivation: <MotivationFormular start={person.motivation} fertig={weiter} />,
    suchprofil: <Button onClick={() => gehe("profil")}>{punkte.find((p) => p.id === "suchprofil")?.erledigt ? "Suchprofil ansehen" : "Gespräch starten"} <ArrowRight /></Button>,
  }

  return (
    <Seite
      titel={fertig ? "Alles eingerichtet" : "Willkommen"}
      unter={fertig ? "Du kannst jederzeit hierher zurück und etwas ändern." : "Je mehr die App über dich weiß, desto besser werden deine Unterlagen."}
      aktionen={umsehen && !bereit && <Button variant="ghost" onClick={umsehen}>Erst umsehen</Button>}
    >
      <div className="mb-5 flex items-center gap-4">
        <div role="progressbar" aria-label="Einrichtung" aria-valuemin={0} aria-valuemax={punkte.length} aria-valuenow={anzahl} className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
          <div className="h-full rounded-full bg-brand transition-[width] duration-500" style={{ width: `${(anzahl / punkte.length) * 100}%` }} />
        </div>
        <span className="text-sm text-muted-foreground tabular-nums">{anzahl} von {punkte.length}</span>
      </div>

      <ol className="space-y-2">
        {punkte.map((p) => {
          const t = TEXT[p.id]
          const auf = offen === p.id
          const da = p.id === "stationen" ? `${stationen} ${stationen === 1 ? "Station" : "Stationen"}` : p.id === "pdf" ? (pdf === "word" ? "Über Microsoft Word" : "Über LibreOffice") : t.da
          return (
            <li key={p.id} className="rounded-xl bg-card shadow-[0_0_0_1px_var(--border)]">
              <button type="button" aria-expanded={auf} aria-controls={`schritt-${p.id}`} onClick={() => setGewaehlt(auf ? "" : p.id)}
                className="flex w-full items-center gap-4 rounded-xl p-4 text-left outline-none focus-visible:ring-3 focus-visible:ring-ring/30">
                <span className={cn("flex size-7 shrink-0 items-center justify-center rounded-full", p.erledigt ? "bg-brand text-white" : "shadow-[inset_0_0_0_2px_var(--input)]")}>
                  {p.erledigt && <Check className="size-4" strokeWidth={3} />}
                </span>
                <span className="min-w-0 flex-1">
                  <span className={cn("block font-semibold", p.uebersprungen && "text-muted-foreground")}>{t.titel}</span>
                  <span className="block text-sm text-muted-foreground">{p.erledigt ? da : p.uebersprungen ? "Übersprungen" : t.unter}</span>
                </span>
                {p.pflicht && !p.erledigt && <span className="shrink-0 rounded-full bg-warn-soft px-2.5 py-0.5 text-xs font-medium text-warn">nötig</span>}
                <ChevronDown className={cn("size-4 shrink-0 text-muted-foreground transition-transform", auf && "rotate-180")} />
              </button>
              {auf && (
                <div id={`schritt-${p.id}`} className="px-4 pb-5 sm:pl-15">
                  {inhalt[p.id]}
                  {!p.erledigt && !p.pflicht && p.id !== "ki" && (
                    <Button variant="ghost" size="sm" className="mt-3 -ml-3 text-muted-foreground" onClick={() => ueberspringen(p.id, !p.uebersprungen)}>
                      {p.uebersprungen ? "Doch einrichten" : "Überspringen"}
                    </Button>
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ol>

      {bereit && (
        <a href="#liste/neu" className="group mt-8 flex items-center justify-between rounded-xl bg-primary px-6 py-5 text-primary-foreground no-underline">
          <span className="text-lg font-semibold">Erste Bewerbung erstellen</span>
          <ArrowRight className="size-5 transition-transform group-hover:translate-x-1" />
        </a>
      )}
    </Seite>
  )
}

const Hinweis = ({ children }: { children: React.ReactNode }) => <p className="text-[15px] text-muted-foreground">{children}</p>
