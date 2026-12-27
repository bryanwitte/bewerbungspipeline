// Antwort von GET /api/bewerbungen/{id}, soweit die Detailansicht sie braucht.

export type Dok = "cv" | "anschreiben" | "email"
export const DOKS: [Dok, string][] = [
  ["cv", "Lebenslauf"],
  ["anschreiben", "Anschreiben"],
  ["email", "E-Mail"],
]

export type Anmerkung = { id: string; dok: Dok; seite: number; x: number; y: number; bezug: string; ziel: string; text: string; version?: number; erledigt?: boolean }
export type Passung = {
  score: number
  fazit: string
  empfehlung: string
  staerken?: string[]
  luecken?: { gewicht: string; was: string; wie_schliessen: string }[]
  richtungen?: string[]
}
export type Feedback = { id: string; dokument?: string; version: number; aenderungen: string; hinweise?: string[]; gemerkt?: string[]; kommentare?: { text: string }[] }
export type Dokument = { id: string; titel: string; art: string; datum?: string; sprachteile?: { sprache: string; von: number; bis: number }[] | null }
export type Meta = {
  id: string
  firma: string
  rolle: string
  sprache: string
  quelle?: string
  erstellt: string
  version: number
  warnungen?: string[]
  begruendung?: string
  abdeckung?: { anforderung: string; status: string; beleg: string }[]
  lead?: { art: string; details: string }
  hinweise?: string
  verfuegbarkeit?: string
  stil?: { typ?: string; anrede?: string }
  status: string
  status_verlauf?: { status: string; zeit: string; notiz?: string; quelle?: string }[]
  passung?: Passung
  gestrichen?: { titel: string; text: string; prio: number; grund: string }[]
  basis?: Record<string, number>
  anschreiben_version?: number
  foto?: boolean | null
  formular?: string
  mail?: { datei?: string; erstellt?: string; an?: { name?: string; email?: string; quelle?: string } }
}
export type Anschreiben = {
  betreff: string
  anrede: string
  absaetze: { text: string }[]
  email?: { an?: string; betreff?: string; text?: string }
  anlagenzeile?: boolean
}
export type Detail = {
  meta: Meta
  version: number
  versionen: number[]
  anschreiben: Anschreiben | null
  anschreiben_versionen?: number[]
  anschreiben_pdf?: boolean
  pdf?: boolean
  dokumente: Dokument[]
  stelle: { zusammenfassung?: string; keywords?: string[]; unternehmenstyp?: string; anrede_form?: string }
  weggelassen?: string[]
  feedback: Feedback[]
  anmerkungen: Anmerkung[]
  status_liste: Record<string, string>
  foto_standard?: boolean
  anlagenzeile_standard?: boolean
  mappe_vorschlag?: string[]
  mappe_sprachen?: Record<string, string>
  cv?: { headline?: string }
  anzeige?: { ueberschrift: string; typ: string; kenntnisse?: { label: string; wert: string }[]; eintraege: { station: string; titel: string; untertitel?: string; datum: string; punkte: { text: string }[] }[] }[]
}
export type Zeile = { text: string; x0: number; y0: number; x1: number; y1: number }
export type Vorschau = { seiten?: { bild: string; breite: number; hoehe: number; zeilen: Zeile[] }[]; pdf?: string; fehler?: string; motor?: string }

export const LEADS: Record<string, string> = {
  portal: "Stellenanzeige",
  initiativ: "Initiativbewerbung",
  empfehlung: "Kontakt oder Empfehlung",
  kontakt_portal: "Kontakt plus Portal",
  recruiter: "Recruiter hat angesprochen",
  event: "Messe oder Event",
  andere: "Andere",
}
export const TYPEN: Record<string, string> = {
  startup: "Startup",
  scaleup: "Scale-up",
  mittelstand: "Mittelstand",
  konzern: "Konzern",
  big_tech: "US Big Tech",
  forschung: "Forschung",
  beratung: "Beratung",
  andere: "Allgemein",
}
export const EMPFEHLUNG: Record<string, string> = { bewerben: "Bewerben", bewerben_mit_luecken: "Mit Lücken", eher_nicht: "Eher nicht" }
export const DOKART: Record<string, string> = {
  arbeitszeugnis: "Arbeitszeugnis",
  praktikumszeugnis: "Praktikumszeugnis",
  zwischenzeugnis: "Zwischenzeugnis",
  notenspiegel: "Notenspiegel",
  hochschulzeugnis: "Hochschulzeugnis",
  schulzeugnis: "Schulzeugnis",
  zertifikat: "Zertifikat",
  sprachzertifikat: "Sprachzertifikat",
  empfehlungsschreiben: "Empfehlungsschreiben",
  teilnahmebestaetigung: "Teilnahmebestätigung",
  lebenslauf: "Lebenslauf",
  sonstiges: "Sonstiges",
}
export const offene = (d: Detail, dok?: Dok) => (d.anmerkungen || []).filter((a) => !a.erledigt && (!dok || a.dok === dok))
