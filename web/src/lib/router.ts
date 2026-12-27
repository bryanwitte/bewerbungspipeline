import { useSyncExternalStore } from "react"

// Hash-Routing wie in der alten Oberfläche (#heute, #liste, #b/<id>), damit Links aus beiden Welten funktionieren.

function abonnieren(fn: () => void) {
  window.addEventListener("hashchange", fn)
  return () => window.removeEventListener("hashchange", fn)
}

export type Route = { ansicht: string; arg: string }

export function leseRoute(hash: string): Route {
  const h = hash.replace(/^#/, "") || "heute"
  const [ansicht, ...rest] = h.split("/")
  return { ansicht, arg: decodeURIComponent(rest.join("/")) }
}

export function useRoute(): Route {
  const hash = useSyncExternalStore(abonnieren, () => location.hash)
  return leseRoute(hash)
}

// Vorige Ansicht merken, damit z. B. die Bewerbung „Zurück zu Heute“ anbieten kann statt immer zur Liste.
let vorige = ""
let aktuelle = location.hash
window.addEventListener("hashchange", () => {
  vorige = aktuelle
  aktuelle = location.hash
})
export const vorigeAnsicht = () => leseRoute(vorige).ansicht

// Scrollstand je Verlaufseintrag, damit „Zurück“ an dieselbe Stelle führt.
let warte = 0
window.addEventListener("scroll", () => {
  window.clearTimeout(warte)
  warte = window.setTimeout(() => history.replaceState({ ...history.state, scrollY: window.scrollY }, ""), 150)
})

export function scrollWiederherstellen() {
  const y = history.state?.scrollY
  if (typeof y !== "number" || y <= 0) return window.scrollTo(0, 0)
  const start = Date.now()
  const versuchen = () => {
    window.scrollTo(0, y)
    if (Math.abs(window.scrollY - y) > 2 && Date.now() - start < 2000) requestAnimationFrame(versuchen)
  }
  versuchen()
}

export const gehe = (ziel: string) => {
  location.hash = ziel
}

/** „Erst umsehen“ beim Einrichten: Heute zeigt für diese Sitzung das normale Dashboard. */
export const UMSEHEN = "cvpipe:umsehen"
export const umgesehen = () => sessionStorage.getItem(UMSEHEN) === "1"
