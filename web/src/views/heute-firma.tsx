import { useEffect, useState } from "react"
import { ArrowUpRight, Check, Copy, MoreHorizontal, RefreshCw } from "lucide-react"
import { toast } from "sonner"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { Textarea } from "@/components/ui/textarea"
import { Firmenlogo } from "@/components/firmenlogo"
import { Fehler } from "@/components/seite"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuRadioGroup,
  DropdownMenuRadioItem,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { fehlertext, post, put } from "@/lib/api"
import { imHintergrund } from "@/lib/hintergrund"
import { gehe } from "@/lib/router"
import { cn } from "@/lib/utils"
import type { AblaufFirma, AblaufSchritt, Kontakt, KontakteFirma } from "@/lib/typen"
import { FormularKnopf } from "./formular-knopf"
import { PdfVorschau } from "./pdf-vorschau"
import { BeendenDialog } from "./heute-beenden"
import { MailEntwurf } from "./heute-mail"

export const WEG_KURZ: Record<string, string> = { parallel: "Parallel", kontakt_zuerst: "Kontakt zuerst", initiativ: "Initiativ" }
/** Führt fn aus, meldet das Ergebnis und lädt neu. true, wenn es geklappt hat. */
export type Aktion = (text: string, fn: () => Promise<unknown>) => Promise<boolean>

/** Ein Schritt, den du selbst machen musst: eine Karte, ein Hauptknopf. */
export function Aufgabe({ f, s, wege, kontakte, aktion }: { f: AblaufFirma; s: AblaufSchritt; wege: Record<string, string>; kontakte?: KontakteFirma; aktion: Aktion }) {
  const k = kontakte?.kontakte.find((x) => x.id === s.kontakt)
  return (
    <article className="group grid grid-cols-[1fr_auto] items-center gap-x-3 gap-y-3 rounded-xl sm:grid-cols-[minmax(0,1fr)_12rem_auto] bg-card px-5 py-4 shadow-[0_0_0_1px_var(--border)] transition-shadow hover:shadow-[0_0_0_1px_var(--border),0_8px_24px_-14px_rgb(0_0_0/0.2)]">
      <div className="flex min-w-0 items-center gap-4">
        <Firmenlogo bid={s.bewerbung || f.bewerbung_id} firma={f.name} groesse="lg" />
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <span className="font-semibold text-foreground">{f.name}</span>
            <span>·</span>
            <span>{WEG_KURZ[f.weg]}</span>
            {f.top && <><span>·</span><span>Topfirma</span></>}
            {s.formular_fertig && <><span>·</span><span className="text-brand-ink">Formular ausgefüllt</span></>}
          </div>
          <p className="mt-0.5 text-[17px] font-medium">{s.art === "bewerbung_abschicken" && f.weg === "parallel" ? "Jetzt bewerben, ohne auf eine Antwort zu warten" : s.text}</p>
          {f.fehler && <Fehler>Beim letzten Vorbereiten: {f.fehler}</Fehler>}
        </div>
      </div>
      <Knoepfe f={f} s={s} k={k} aktion={aktion} />
      <Menue f={f} wege={wege} aktion={aktion} />
    </article>
  )
}

/** Kompakte Zeile für Firmen, bei denen gerade niemand von Hand gebraucht wird. */
export function FirmaZeile({ f, wege, aktion, rechts }: { f: AblaufFirma; wege: Record<string, string>; aktion: Aktion; rechts?: string }) {
  return (
    <div className="group flex items-center gap-3 border-b py-1.5 last:border-b-0">
      <span className="min-w-0 flex-1 truncate font-medium">
        {f.name}
      </span>
      <span className="max-w-[55%] shrink-0 truncate text-right text-sm text-muted-foreground">
        {rechts}
      </span>
      <Menue f={f} wege={wege} aktion={aktion} />
    </div>
  )
}

function Menue({ f, wege, aktion }: { f: AblaufFirma; wege: Record<string, string>; aktion: Aktion }) {
  const [beenden, setBeenden] = useState(false)
  const vorbereiten = () =>
    imHintergrund<{ erledigt: number }>(`${f.name} wird vorbereitet`, "/api/ablauf/vorbereiten", { firma: f.id }, (r) => `${f.name}: ${r.erledigt} erledigt`)
  return (
    <>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button variant="ghost" size="icon" className="text-muted-foreground opacity-40 group-hover:opacity-100" aria-label={`${f.name}: mehr`}>
            <MoreHorizontal />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64">
          <DropdownMenuLabel>Weg</DropdownMenuLabel>
          <DropdownMenuRadioGroup value={f.weg} onValueChange={(weg) => aktion(`${f.name}: ${WEG_KURZ[weg]}`, () => put("/api/ablauf/weg", { firma: f.id, weg }))}>
            {Object.keys(wege).map((w) => (
              <DropdownMenuRadioItem key={w} value={w}>
                {WEG_KURZ[w] ?? w}
              </DropdownMenuRadioItem>
            ))}
          </DropdownMenuRadioGroup>
          <DropdownMenuSeparator />
          <DropdownMenuCheckboxItem
            checked={!!f.top}
            onCheckedChange={(top) => aktion(top ? `${f.name}: mehr Personen anschreiben` : `${f.name}: normal viele Personen`, () => put("/api/ablauf/top", { name: f.name, top }))}
          >
            Topfirma, mehr Personen
          </DropdownMenuCheckboxItem>
          <DropdownMenuSeparator />
          {f.schritte.some((s) => s.auto) && <DropdownMenuItem onSelect={vorbereiten}>Nur diese vorbereiten</DropdownMenuItem>}
          {f.bewerbung_id && <DropdownMenuItem onSelect={() => gehe(`b/${encodeURIComponent(f.bewerbung_id ?? "")}`)}>Bewerbung öffnen</DropdownMenuItem>}
          <DropdownMenuItem onSelect={() => gehe(`kontakte/${f.id}`)}>Kontakte</DropdownMenuItem>
          <DropdownMenuSeparator />
          {f.beendet ? (
            <DropdownMenuItem onSelect={() => aktion(`${f.name} läuft weiter`, () => post("/api/ablauf/fortsetzen", { firma: f.id }))}>Fortsetzen</DropdownMenuItem>
          ) : (
            <DropdownMenuItem variant="destructive" onSelect={() => setBeenden(true)}>
              Beenden …
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
      <BeendenDialog
        offen={beenden}
        setOffen={setBeenden}
        name={f.name}
        beenden={(grund) => aktion(`${f.name} beendet`, () => post("/api/ablauf/beenden", { firma: f.id, grund }))}
      />
    </>
  )
}

function Knoepfe({ f, s, k, aktion }: { f: AblaufFirma; s: AblaufSchritt; k?: Kontakt; aktion: Aktion }) {
  const [mail, setMail] = useState(false)
  const status = (neu: string, text: string) => () => aktion(text, () => put("/api/suche/kontakte/status", { firma: f.id, kontakt: s.kontakt, status: neu }))
  const bew = encodeURIComponent(s.bewerbung ?? f.bewerbung_id ?? "")
  // Im Verlauf des aktuellen Tabs merken, damit „Zurück“ von LinkedIn dieselbe Aufgabe öffnet.
  const aufgabe = JSON.stringify([f.id, s.art, s.kontakt, bew])
  const [offen, setOffen] = useState(() => history.state?.aufgabe === aufgabe)
  const zeigen = (an: boolean) => {
    history.replaceState({ ...history.state, aufgabe: an ? aufgabe : null }, "")
    setOffen(an)
  }
  const ersteMail = s.art === "kaltmail_schicken"
  const entwurf = ersteMail ? k?.kaltmail : k?.kaltmail?.nachfassen
  const link = [s.formular, s.quelle].find((url) => url && /^https?:\/\//i.test(url))
  const bewerben = s.art === "bewerbung_abschicken"
  const bid = s.bewerbung ?? f.bewerbung_id ?? ""
  const formularMoeglich = bewerben && !s.mail && !!bid && !!link && !/linkedin\.com/i.test(link)
  const einladen = s.art === "linkedin_vernetzen"
  const istMail = s.art === "nachfassen_schicken" || ersteMail
  const titel = bewerben ? "Bewerbung einreichen" : einladen ? "Auf LinkedIn vernetzen" : "Auf LinkedIn nachfassen"

  return (
    <div className="col-span-2 row-start-2 sm:col-span-1 sm:col-start-2 sm:row-start-1">
      {istMail ? (
        <Button className="w-full" disabled={!entwurf} onClick={() => setMail(true)}>
          {ersteMail ? "Kaltmail prüfen" : "Nachfass-Mail prüfen"}
        </Button>
      ) : (
        <Button className="w-full" data-aufgabe={aufgabe} data-art={s.art} disabled={!bewerben && !k} onClick={() => zeigen(true)}>{bewerben ? "Bewerbung prüfen" : einladen ? "Notiz prüfen" : "Nachfassen"}</Button>
      )}
      <Sheet open={offen} onOpenChange={zeigen}>
        <SheetContent onOpenAutoFocus={(event) => {
          event.preventDefault()
          if (event.currentTarget instanceof HTMLElement) event.currentTarget.focus()
        }} className={cn("gap-0 overflow-auto data-[side=right]:w-full", bewerben ? "data-[side=right]:sm:max-w-2xl" : "data-[side=right]:sm:max-w-md")}>
          <SheetHeader className="border-b p-6">
            <SheetDescription>{f.name} · {WEG_KURZ[f.weg]}</SheetDescription>
            <SheetTitle className="text-xl">{titel}</SheetTitle>
          </SheetHeader>
          {bewerben ? (
            <>
              <ol className="list-decimal space-y-6 p-6 pl-10 text-[15px] marker:text-muted-foreground">
                <li className="pl-1">
                  <div className="flex items-baseline justify-between gap-3">
                    <span>Prüfe Lebenslauf und Anschreiben.</span>
                    <a href={`#b/${bew}`} className="shrink-0 text-sm text-muted-foreground hover:text-foreground">Bearbeiten <ArrowUpRight className="inline size-3.5" /></a>
                  </div>
                  {bid && <PdfVorschau bid={bid} />}
                </li>
                <li className="pl-1">
                  {s.mail ? "Prüfe Empfänger und Anhänge und sende die Bewerbung selbst ab."
                    : formularMoeglich ? "Lass Claude das Formular im Hintergrund ausfüllen, prüfe die gelb markierten Felder und schicke selbst ab."
                    : "Reiche die Unterlagen über den in der Ausschreibung genannten Weg ein."}
                  {formularMoeglich && <FormularKnopf bid={bid} />}
                  {link && <Button asChild variant="outline" className="mt-3 flex w-fit">
                    <a href={link} target="_blank" rel="noopener noreferrer">{s.formular === link ? "Formular öffnen" : "Stellenanzeige öffnen"} <ArrowUpRight /></a>
                  </Button>}
                  {s.mail && <Button variant="outline" className="mt-3 flex" onClick={() => post(`/api/bewerbungen/${bew}/mail/oeffnen`).catch((e) => toast.error(fehlertext(e)))}>In Apple Mail öffnen</Button>}
                </li>
                <li className="pl-1">Bestätige hier den Versand. Der Status wird nur in der App geändert.</li>
              </ol>
              <SheetFooter className="border-t p-6">
                <Button onClick={() => aktion("Bewerbung als abgeschickt markiert", () => put(`/api/bewerbungen/${bew}/status`, { status: "abgeschickt", notiz: "über Heute" }))}>Als abgeschickt markieren</Button>
              </SheetFooter>
            </>
          ) : (
            k && <Vernetzung key={k.nachrichten?.notiz} fid={f.id} kontakt={k} einladen={einladen} firma={f.name} aufgabe={aufgabe} schliessen={() => zeigen(false)}
              erledigt={status(einladen ? "angefragt" : "geschrieben", einladen ? "Anfrage als gesendet markiert" : "Nachgefasst")} />
          )}
        </SheetContent>
      </Sheet>
      {mail && entwurf && k && (
        <MailEntwurf
          offen
          zu={() => setMail(false)}
          an={k}
          entwurf={entwurf}
          oeffnen={() => post("/api/suche/kontakte/kaltmail/oeffnen", { firma: f.id, kontakt: k.id, welche: ersteMail ? "erst" : "nachfassen" })}
          erledigt={ersteMail ? status("gemailt", "Kaltmail geschickt") : status("geschrieben", "Nachfass-Mail geschickt")}
        />
      )}
    </div>
  )
}

/** Abgehakt, aber noch in der Liste, weil im Hintergrund gespeichert und neu geladen wird. */
const abgehakt = new Set<string>()

/** Öffnet die nächste Einladung, die schon auf der Seite steht. false, wenn dort keine andere mehr ist. */
function naechsteSofort(aufgabe: string, art: string): boolean {
  const knoepfe = [...document.querySelectorAll<HTMLButtonElement>(`button[data-art="${art}"]`)]
  const sichtbar = new Set(knoepfe.map((b) => b.dataset.aufgabe))
  for (const alt of abgehakt) if (!sichtbar.has(alt)) abgehakt.delete(alt)
  abgehakt.add(aufgabe)
  const naechster = knoepfe.find((b) => !b.disabled && !abgehakt.has(b.dataset.aufgabe ?? ""))
  naechster?.click()
  return !!naechster
}

/** Steht keine andere Einladung bereit, bringt vielleicht das Neuladen eine: darauf warten und sie öffnen. */
async function naechsteOeffnen(aufgabe: string, art: string) {
  for (let i = 0; i < 40; i++) {
    await new Promise((r) => setTimeout(r, 150))
    const knoepfe = [...document.querySelectorAll<HTMLButtonElement>(`button[data-art="${art}"]`)]
    if (knoepfe.some((b) => b.dataset.aufgabe === aufgabe)) continue // Liste noch nicht neu geladen
    const naechster = knoepfe.find((b) => !b.disabled)
    if (naechster) naechster.click()
    else toast.success("Alle Einladungen für heute erledigt")
    return
  }
}

function Vernetzung({ fid, kontakt, einladen, firma, aufgabe, erledigt, schliessen }: {
  fid: string; kontakt: Kontakt; einladen: boolean; firma: string; aufgabe: string; erledigt: () => Promise<boolean>; schliessen: () => void
}) {
  const [schreibt, setSchreibt] = useState(false)
  const neuSchreiben = async () => {
    setSchreibt(true)
    await imHintergrund("Neue Notiz", "/api/suche/kontakte/nachrichten", { firma: fid, kontakt: kontakt.id, anders: true }, () => "Neue Notiz ist da")
    setSchreibt(false)
  }
  const n = kontakt.nachrichten
  const vorlage = (einladen ? n?.notiz : n?.nachfassen || n?.nachricht) || ""
  const [text, setText] = useState<string>(() => history.state?.notiz?.aufgabe && history.state.notiz.aufgabe === history.state.aufgabe && history.state.notiz.vorlage === vorlage
    ? history.state.notiz.text : vorlage)
  const [kopiert, setKopiert] = useState(false)
  const profil = kontakt.linkedin_url
  const ziel = profil || kontakt.linkedin_suche || `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(kontakt.name + " " + firma)}`
  const [zurueck, setZurueck] = useState(false)
  const [unterwegs, setUnterwegs] = useState(false)
  const kopieren = async () => {
    try {
      await navigator.clipboard.writeText(text)
      setKopiert(true)
    } catch {
      toast.error("Bitte die Notiz im Textfeld auswählen und selbst kopieren.")
    }
  }
  // Wer von LinkedIn zurückkommt, wird gefragt, ob die Einladung raus ist. Enter hakt ab und öffnet die nächste.
  useEffect(() => {
    if (!unterwegs) return
    const da = () => {
      if (document.visibilityState === "visible") setZurueck(true)
    }
    document.addEventListener("visibilitychange", da)
    window.addEventListener("focus", da)
    return () => {
      document.removeEventListener("visibilitychange", da)
      window.removeEventListener("focus", da)
    }
  }, [unterwegs])
  const fertigUndWeiter = async () => {
    const art = einladen ? "linkedin_vernetzen" : "linkedin_nachfassen"
    setZurueck(false)
    schliessen()
    const offen = naechsteSofort(aufgabe, art)
    const gespeichert = await erledigt()
    if (!gespeichert) abgehakt.delete(aufgabe) // bleibt in der Liste und kommt wieder dran
    else if (!offen) void naechsteOeffnen(aufgabe, art)
  }
  const ungueltig = !text.trim() || text.length > 300

  return (
    <>
      <div className="space-y-4 p-6">
        <div>
          <p className="text-lg font-semibold">{kontakt.name}</p>
          <p className="text-sm text-muted-foreground">{kontakt.rolle}</p>
        </div>
        <div>
          <Textarea rows={7} maxLength={300} aria-label="LinkedIn-Notiz" className="min-h-44 p-3 text-base leading-relaxed"
            value={text} onChange={(e) => {
              setText(e.target.value)
              setKopiert(false)
              history.replaceState({ ...history.state, notiz: { aufgabe: history.state.aufgabe, vorlage, text: e.target.value } }, "")
            }} />
          <div className="mt-1 flex justify-between text-xs text-muted-foreground">
            <span>{n?.sprache?.toUpperCase()}</span>
            <span className="tabular-nums">{text.length}/300 Zeichen</span>
          </div>
        </div>
        {einladen && !zurueck && (
          <Button variant="outline" className="w-full" disabled={schreibt} onClick={neuSchreiben}>
            <RefreshCw className={cn(schreibt && "animate-spin")} /> {schreibt ? "Neue Notiz wird geschrieben …" : "Anderer Aufhänger"}
          </Button>
        )}
        {zurueck ? (
          <div className="space-y-3 rounded-xl bg-muted p-4">
            <p className="font-medium">{einladen ? "Einladung abgeschickt?" : "Nachricht abgeschickt?"}</p>
            <div className="flex gap-2">
              <Button autoFocus className="flex-1" onClick={fertigUndWeiter}>
                <Check /> Ja, nächste Person <kbd className="ml-1 rounded bg-white/20 px-1.5 text-xs">↵</kbd>
              </Button>
              <Button variant="ghost" onClick={() => setZurueck(false)}>Noch nicht</Button>
            </div>
          </div>
        ) : (
          <Button asChild className={cn("w-full", ungueltig && "pointer-events-none opacity-50")}>
            <a href={ziel} target="_blank" rel="noopener noreferrer" aria-disabled={ungueltig} onClick={() => {
              void kopieren()
              setUnterwegs(true)
            }}>
              {kopiert ? <Check /> : <Copy />} Kopieren und {profil ? "Profil öffnen" : "auf LinkedIn suchen"} <ArrowUpRight />
            </a>
          </Button>
        )}
        <p className="text-sm leading-relaxed text-muted-foreground">
          {einladen ? "Auf LinkedIn: Vernetzen, Notiz hinzufügen, Cmd+V, Senden, Tab mit Cmd+W schließen." : "Auf LinkedIn: Nachricht öffnen, Cmd+V, Senden, Tab mit Cmd+W schließen."}
          {" "}Zurück hier bestätigst du mit Enter und die nächste Person geht auf.
        </p>
        {!zurueck && kopiert && (
          <button className="text-sm text-muted-foreground underline-offset-2 hover:underline" onClick={kopieren}>Nur nochmal kopieren</button>
        )}
      </div>
      <SheetFooter className="border-t p-6">
        <Button variant="secondary" onClick={erledigt}>{einladen ? "Anfrage als gesendet markieren" : "Als nachgefasst markieren"}</Button>
      </SheetFooter>
    </>
  )
}
