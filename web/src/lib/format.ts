const DATUM = new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "short" })
const DATUM_JAHR = new Intl.DateTimeFormat("de-DE", { day: "numeric", month: "short", year: "numeric" })

/** „14. Dez.“, im laufenden Jahr ohne Jahreszahl. */
export function datum(iso?: string | null): string {
  if (!iso) return ""
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return (d.getFullYear() === new Date().getFullYear() ? DATUM : DATUM_JAHR).format(d)
}

/** „vor 3 Tagen“, „heute“, „in 2 Tagen“. */
export function relativ(iso?: string | null): string {
  if (!iso) return ""
  const tag = 86_400_000
  const heute = new Date()
  heute.setHours(0, 0, 0, 0)
  const d = new Date(iso)
  d.setHours(0, 0, 0, 0)
  const diff = Math.round((d.getTime() - heute.getTime()) / tag)
  if (diff === 0) return "heute"
  if (diff === 1) return "morgen"
  if (diff === -1) return "gestern"
  return diff > 0 ? `in ${diff} Tagen` : `vor ${-diff} Tagen`
}

export function kurzUrl(url: string, max = 64): string {
  try {
    const u = new URL(url)
    return (u.hostname.replace(/^www\./, "") + u.pathname).replace(/\/$/, "").slice(0, max)
  } catch {
    return url.slice(0, max)
  }
}

export const prozent = (x: number) => `${Math.round(x * 100)} %`
