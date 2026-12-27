export type Person = { taetigkeit?: string; fakten: { fakt: string; url: string }[]; aufhaenger?: string; eigene_worte?: string[]; tragfaehig: boolean; grund?: string; offen?: string; zeit: string }
export type Mail = { art: string; betreff: string; text: string; woerter: number; max_woerter?: number; ohne_aufhaenger?: boolean; sprache?: string; anrede?: string; zeit: string; nachfassen?: { betreff: string; text: string; woerter?: number } }
export type Nachrichten = { notiz: string; nachfassen?: string; nachricht?: string; email_betreff?: string; email_text?: string; sprache: string; anrede: string; zeit: string }
export type KontaktVoll = {
  id: string
  name: string
  rolle: string
  warum: string
  prioritaet: number
  ebene?: string
  antwortchance?: string
  kann_empfehlen?: string
  aufhaenger?: string
  linkedin_url?: string
  linkedin_suche: string
  quelle_url?: string
  email: string
  email_quelle: string
  email_status?: string
  status: string
  nachfassen: boolean
  notiz?: string
  nachrichten?: Nachrichten
  person?: Person
  kaltmail?: Mail
}
export type FirmaVoll = {
  id: string
  name: string
  domain?: string
  muster?: string
  hinweise?: string
  recherche: string
  treffer_ids?: string[]
  linkedin_suchen: { titel: string; url: string }[]
  kontakte: KontaktVoll[]
}
export type KontakteDaten = { firmen: FirmaVoll[]; status: Record<string, string>; hunter: boolean; notiz_max: number; kaltmail_max: number }

export const STATUS: Record<string, string> = {
  vorgeschlagen: "vorgeschlagen",
  angefragt: "Vernetzung angefragt",
  vernetzt: "vernetzt",
  gemailt: "Kaltmail geschickt",
  geschrieben: "nachgefasst",
  geantwortet: "hat geantwortet",
  gespraech: "Gespräch",
  abgelegt: "abgelegt",
}
export const EBENE: Record<string, string> = { fuehrung: "Führung", leitung: "Leitung", teamlead: "Teamlead", mitarbeiter: "im Team", werkstudent: "Werkstudent" }
export const EMAIL_QUELLE: Record<string, string> = { manuell: "selbst eingetragen", oeffentlich: "öffentlich", muster: "vermutet", dienst: "Hunter", dienst_geprueft: "Hunter geprüft" }
