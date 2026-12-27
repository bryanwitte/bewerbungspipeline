// Antworten des Servers, so weit die neue Oberfläche sie nutzt.

export type BewStatus = "entwurf" | "abgeschickt" | "rueckmeldung" | "gespraech" | "angebot" | "abgelehnt" | "zurueckgezogen"

export const STATUS_TEXT: Record<BewStatus, string> = {
  entwurf: "Entwurf",
  abgeschickt: "Abgeschickt",
  rueckmeldung: "In Prüfung",
  gespraech: "Gespräch",
  angebot: "Angebot",
  abgelehnt: "Abgelehnt",
  zurueckgezogen: "Zurückgezogen",
}

export type Bewerbung = {
  id: string
  firma: string
  rolle: string
  sprache: string
  erstellt: string
  version: number
  seiten?: number
  status: BewStatus
  status_seit?: string
  passung?: number | null
  empfehlung?: "bewerben" | "bewerben_mit_luecken" | "eher_nicht" | ""
}

export type WsEintrag = {
  id: string
  url: string
  notiz?: string
  text?: string
  lead?: { art: string; details: string } | null
  art?: "stelle" | "initiativ"
  firma?: string
  rolle?: string
  quelle?: string
  hinzugefuegt: string
  status: "wartet" | "laeuft" | "fertig" | "fehler"
  bewerbung?: string | null
  cv_von?: string | null
  fehler?: string
  hinweis?: string
}
export type Warteschlange = { eintraege: WsEintrag[]; laeuft: boolean }

export type KiStatus = {
  anbieter: string
  id: string
  meldung: string
  modelle: string[]
  stand: string
  jobs: { id: string; art: string; text: string }[]
  firmen: { id: string; name: string; text: string }[]
}

export type AblaufSchritt = {
  art: string
  text: string
  auto: boolean
  kontakt?: string
  bewerbung?: string
  formular?: string
  quelle?: string
  mail?: boolean
  formular_fertig?: boolean
}
export type AblaufFirma = {
  id: string
  name: string
  weg: "parallel" | "kontakt_zuerst" | "initiativ"
  weg_grund?: string
  top?: boolean
  treffer_id?: string
  bewerbung_id?: string
  beendet?: string
  fehler?: string
  zustand: "aktiv" | "pausiert" | "fertig" | "gesperrt"
  schritte: AblaufSchritt[]
  hinweis?: string
  frist?: string | null
}
export type Ablauf = {
  firmen: AblaufFirma[]
  wege: Record<string, string>
  gesperrt: { name: string; grund: string }[]
  heute: number
  vorbereitbar: number
  fristen: { kontakt_zuerst_tage: number; initiativ_tage: number; max_kontakte: number }
  linkedin?: LinkedInLimit
  vorbereitung?: Vorbereitung
}

export type Vorbereitung = { laeuft: boolean; ki_pause: string; ki_bis: string | null; pausiert?: boolean; pausiert_seit?: string | null }

export type LinkedInLimit = { pause: boolean; frei_ab: string | null }

export type Kaltmail = { betreff: string; text: string; woerter?: number; nachfassen?: { betreff: string; text: string; woerter?: number } }
export type Kontakt = { id: string; name: string; rolle?: string; status: string; email?: string; kaltmail?: Kaltmail; linkedin_url?: string; linkedin_suche?: string; nachrichten?: { notiz: string; nachfassen?: string; nachricht?: string; sprache: string } }
export type KontakteFirma = { id: string; name: string; kontakte: Kontakt[] }

export type Status = { claude: { ok: boolean; info: string }; pdf: string; modelle: Record<string, string> }

export type Einstellung = { pfad: string; art: "bool" | (string | number)[]; titel: string; wert: unknown; standard: unknown; texte?: Record<string, string> }

// ------------------------------------------------------------------ Stellensuche

export type Bewertung = { passung: number; begruendung?: string; bereich?: string; firmentyp?: string; zeitraum?: string }
export type Treffer = {
  id: string
  typ?: "firma" | "stelle"
  quelle: string
  titel: string
  firma: string
  ort: string
  remote?: boolean | null
  art?: string
  veroeffentlicht?: string
  url: string
  kurztext?: string
  quellen: { quelle: string; url: string }[]
  kategorien: string[]
  status: "neu" | "gemerkt" | "ausgeblendet" | string
  bewertung?: Bewertung | null
  urteil?: "like" | "top" | "dislike" | null
  bewerbung?: string
}
export type Firmenprofil = { name: string; kurz?: string; ort?: string; phase?: string; mitarbeiter?: string; website?: string; themen?: string[] }

export const ART_TEXT: Record<string, string> = {
  praktikum: "Praktikum",
  werkstudent: "Werkstudent",
  festanstellung: "Festanstellung",
  abschlussarbeit: "Abschlussarbeit",
  trainee: "Trainee",
  freelance: "Freelance",
}
export const TYP_TEXT: Record<string, string> = {
  startup: "Startup",
  scaleup: "Scale-up",
  mittelstand: "Mittelstand",
  konzern: "Konzern",
  big_tech: "Big Tech",
  forschung: "Forschung",
  beratung: "Beratung",
  vc: "VC",
}
export const QUELLE_TEXT: Record<string, string> = {
  arbeitsagentur: "Arbeitsagentur",
  arbeitnow: "Arbeitnow",
  linkedin: "LinkedIn",
  greenhouse: "Greenhouse",
  lever: "Lever",
  ashby: "Ashby",
  personio: "Personio",
  getro: "VC-Jobboard",
  firmen: "Karriereseite",
}

/** Wie suchprofil._slug im Server, damit Firmen aus Treffern und Kontakten zusammenpassen. */
export function slug(text: string): string {
  return (
    (text || "")
      .toLowerCase()
      .replace(/ä/g, "ae")
      .replace(/ö/g, "oe")
      .replace(/ü/g, "ue")
      .replace(/ß/g, "ss")
      .normalize("NFKD")
      .replace(/[̀-ͯ]/g, "")
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-+|-+$/g, "") || "kategorie"
  )
}

/** Erste Schritte (/api/einrichtung). bereit: Bewerbungen sind möglich, fertig: nichts mehr offen. pdf nur, wenn Word fehlt. */
export type Einrichtung = {
  punkte: { id: "ki" | "pdf" | "person" | "stationen" | "motivation" | "suchprofil" | "rundgang"; erledigt: boolean }[]
  bereit: boolean
  fertig: boolean
  fortschritt: Record<"stationen" | "motivation" | "suchprofil", number>
  ohne_zeitraum: number
  stationen: number
  stationen_gut: number
  motive: number
  foto: boolean
}
