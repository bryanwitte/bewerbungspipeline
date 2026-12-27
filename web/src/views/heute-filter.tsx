import { useState } from "react"
import type { AblaufFirma, AblaufSchritt } from "@/lib/typen"
import { cn } from "@/lib/utils"

export type OffeneAufgabe = { f: AblaufFirma; s: AblaufSchritt; key: string }
type Art = "alle" | "bewerbungen" | "notizen" | "mails" | "nachfassen"
type Formular = "formular" | "hand" | "beide"
export type Auswahl = { art: Art; formular: Formular }

const ART: Record<string, Art> = {
  bewerbung_abschicken: "bewerbungen",
  linkedin_vernetzen: "notizen",
  kaltmail_schicken: "mails",
  nachfassen_schicken: "nachfassen",
  linkedin_nachfassen: "nachfassen",
}
const ARTEN: [Art, string][] = [["alle", "Alle"], ["bewerbungen", "Bewerbungen"], ["notizen", "Notizen"], ["mails", "Kaltmails"], ["nachfassen", "Nachfassen"]]
const FORMULARE: [Formular, string][] = [["formular", "Formular ausgefüllt"], ["hand", "Von Hand"], ["beide", "Beide"]]
const START: Auswahl = { art: "alle", formular: "formular" }
const SPEICHER = "heuteFilter"

const istArt = (a: OffeneAufgabe, art: Art) => art === "alle" || ART[a.s.art] === art
const istFormular = (a: OffeneAufgabe, formular: Formular) => formular === "beide" || !!a.s.formular_fertig === (formular === "formular")
const passt = (a: OffeneAufgabe, w: Auswahl) => istArt(a, w.art) && (w.art !== "bewerbungen" || istFormular(a, w.formular))

/** Bewerbungen mit ausgefülltem Formular zuerst, die von Hand zuletzt, alles andere dazwischen. */
const rang = ({ s }: OffeneAufgabe) => (s.art !== "bewerbung_abschicken" ? 1 : s.formular_fertig ? 0 : 2)

export const auswaehlen = (aufgaben: OffeneAufgabe[], w: Auswahl) =>
  aufgaben.filter((a) => passt(a, w)).sort((a, b) => rang(a) - rang(b))

function laden(): Auswahl {
  try {
    const w = JSON.parse(localStorage.getItem(SPEICHER) || "{}")
    return {
      art: ARTEN.some(([a]) => a === w.art) ? w.art : START.art,
      formular: FORMULARE.some(([a]) => a === w.formular) ? w.formular : START.formular,
    }
  } catch {
    return START // Speicher gesperrt oder unlesbar: mit allem anfangen
  }
}

/** Auswahl der Aufgabenart, im Browser gemerkt. */
export function useAuswahl() {
  const [wahl, setWahl] = useState(laden)
  const waehlen = (neu: Partial<Auswahl>) => {
    const w = { ...wahl, ...neu }
    setWahl(w)
    try {
      localStorage.setItem(SPEICHER, JSON.stringify(w))
    } catch {
      // ohne Speicher gilt die Auswahl nur bis zum Neuladen
    }
  }
  return [wahl, waehlen] as const
}

export function AufgabenFilter({ aufgaben, wahl, waehlen }: { aufgaben: OffeneAufgabe[]; wahl: Auswahl; waehlen: (neu: Partial<Auswahl>) => void }) {
  const zahl = (w: Auswahl) => aufgaben.filter((a) => passt(a, w)).length
  const arten = ARTEN.map(([wert, text]) => ({ wert, text, zahl: zahl({ art: wert, formular: "beide" }) }))
    .filter((a) => a.wert !== "nachfassen" || a.zahl || wahl.art === "nachfassen")
  return (
    <div className="mb-3 flex flex-wrap gap-2">
      <Reihe name="Aufgaben zeigen" optionen={arten} wert={wahl.art} waehlen={(art) => waehlen({ art })} />
      {wahl.art === "bewerbungen" && (
        <Reihe name="Bewerbungen zeigen" wert={wahl.formular} waehlen={(formular) => waehlen({ formular })}
          optionen={FORMULARE.map(([wert, text]) => ({ wert, text, zahl: zahl({ art: "bewerbungen", formular: wert }) }))} />
      )}
    </div>
  )
}

function Reihe<T extends string>({ name, optionen, wert, waehlen }: {
  name: string; optionen: { wert: T; text: string; zahl: number }[]; wert: T; waehlen: (wert: T) => void
}) {
  return (
    <div role="group" aria-label={name} className="flex w-fit max-w-full flex-wrap gap-1 rounded-lg bg-muted p-1 text-sm font-medium">
      {optionen.map((o) => (
        <button key={o.wert} type="button" aria-pressed={o.wert === wert} onClick={() => waehlen(o.wert)}
          className={cn("rounded-md px-3 py-1 whitespace-nowrap transition-colors", o.wert === wert ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground")}>
          {o.text}
          <span className="ml-1.5 font-normal tabular-nums opacity-60">{o.zahl}</span>
        </button>
      ))}
    </div>
  )
}
