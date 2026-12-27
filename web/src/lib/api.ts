// Zugriff auf den Python-Server (cvpipe). Fehler kommen als ApiFehler mit der Meldung des Servers (detail).

export class ApiFehler extends Error {
  status: number
  constructor(nachricht: string, status: number) {
    super(nachricht)
    this.status = status
  }
}

type Optionen = { method?: string; body?: unknown }

export async function api<T = unknown>(pfad: string, opt: Optionen = {}): Promise<T> {
  const r = await fetch(pfad, {
    method: opt.method ?? "GET",
    headers: { "Content-Type": "application/json" },
    body: opt.body === undefined ? undefined : JSON.stringify(opt.body),
  })
  const daten = await r.json().catch(() => ({}))
  if (!r.ok) throw new ApiFehler((daten as { detail?: string }).detail || r.statusText, r.status)
  return daten as T
}

export const post = <T = unknown>(pfad: string, body?: unknown) => api<T>(pfad, { method: "POST", body: body ?? {} })
export const put = <T = unknown>(pfad: string, body?: unknown) => api<T>(pfad, { method: "PUT", body })
export const entfernen = <T = unknown>(pfad: string) => api<T>(pfad, { method: "DELETE" })

export const fehlertext = (e: unknown) => (e instanceof Error ? e.message : String(e))

// ------------------------------------------------------------------ Jobs (lange Claude-Aufrufe)

export type Job = { status: "laeuft" | "fertig" | "fehler"; schritte: string[]; ergebnis?: unknown; fehler?: string }

/** Fragt einen Job ab, bis er fertig ist. onSchritte bekommt die Fortschrittszeilen für die Anzeige. */
export async function warteAufJob<T = unknown>(id: string, onSchritte?: (s: string[]) => void): Promise<T> {
  for (;;) {
    const j = await api<Job>(`/api/jobs/${id}`)
    onSchritte?.(j.schritte)
    if (j.status === "fertig") return j.ergebnis as T
    if (j.status === "fehler") throw new Error(j.fehler || "Unbekannter Fehler")
    await new Promise((ok) => setTimeout(ok, 1200))
  }
}

/** Startet einen Job-Endpunkt (liefert {job}) und wartet auf das Ergebnis. */
export async function jobStarten<T = unknown>(pfad: string, body?: unknown, onSchritte?: (s: string[]) => void, methode: "POST" | "PUT" = "POST"): Promise<T> {
  const { job } = await api<{ job: string }>(pfad, { method: methode, body: body ?? {} })
  return warteAufJob<T>(job, onSchritte)
}
