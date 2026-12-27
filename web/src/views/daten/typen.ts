export type Fakt = { id: string; text: string; werkzeuge?: string[]; kompetenzen?: string[]; ergebnis?: string; hinweis?: string }
export type StationObj = {
  id: string
  aktiv?: boolean
  kategorie: string
  titel: { de?: string; en?: string }
  untertitel?: { de?: string; en?: string }
  organisation?: string
  ort?: string
  note?: string
  start?: string
  ende?: string
  rahmen?: string
  beschreibung?: string
  fakten: Fakt[]
}
export type Vollstaendigkeit = { score: number; stufe: "gut" | "mittel" | "luecken"; fehlt: string[]; hinweis?: string }
export type Eckdaten = { kategorie: string; titel_de: string; titel_en: string; organisation: string; ort: string; note: string; start: string; ende: string; aktiv: boolean }
/** fehlt: „Zeitraum“, „Ende“ oder leer. lebenslauf: die Zeile, wie sie im Lebenslauf steht. */
export type Station = { eckdaten: Eckdaten; fehlt: string; lebenslauf: string; id: string; kategorie: string; titel: string; aktiv: boolean; fakten: number; yaml: string; obj: StationObj; vollstaendigkeit?: Vollstaendigkeit }
export type DatenAntwort = { person: string; stationen: Station[] }
export type IvKurz = { id: string; titel: string; modus: string; station?: string; fragen: number; uebernommen: boolean; geaendert: string; fertig: boolean; fortschritt: number; laeuft: boolean; vorschlag: boolean }
export type Auswertung = {
  stationen: { station: StationObj; vorher: StationObj | null; neu: boolean; zusammenfassung: string }[]
  kenntnisse_neu: { name: string; niveau: string; kategorie: string; details?: string }[]
  rueckfragen: string[]
}
export type Sitzung = {
  id?: string
  titel?: string
  modus: string
  station?: string
  verlauf: { frage: string; art?: string; thema?: string; begruendung?: string; antwort?: string | null; uebersprungen?: boolean }[]
  fertig?: boolean
  fortschritt?: number
  laeuft?: boolean
  uebernommen?: boolean
  auswertung?: Auswertung
}
export type DokMeta = {
  id: string
  dateiname: string
  status: "wartet" | "laeuft" | "analysiert" | "fehler"
  fehler?: string
  titel?: string
  titel_en?: string
  art?: string
  datum?: string
  aussteller?: string
  beschreibung?: string
  tags?: string[]
  stationen?: string[]
  fuer_mappe?: boolean
  zeugnis_bewertung?: string
  neue_fakten?: { station: string; text: string; uebernommen?: boolean }[]
  zuordnung_bestaetigt?: boolean
}
export type Gruppe = { id: string; titel: { de: string; en: string }; stationen: string[] }

export const KATEGORIEN: [string, string][] = [
  ["arbeit", "Arbeit"],
  ["ausbildung", "Ausbildung"],
  ["projekt", "Projekte"],
  ["engagement", "Engagement"],
  ["auszeichnung", "Auszeichnungen"],
]
export const KAT_TEXT = Object.fromEntries(KATEGORIEN)

const monat = (d?: string) => (!d ? "" : d === "heute" ? "heute" : d.split("-").reverse().join("/"))
export function zeitraum(o: { start?: string; ende?: string }) {
  if (!o.start) return o.ende === "heute" ? "laufend" : "ohne Zeitraum"
  return o.ende && o.ende !== o.start ? `${monat(o.start)} – ${monat(o.ende)}` : monat(o.start)
}
export const gleich = (a: unknown, b: unknown) => JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
