import { useLayoutEffect, useMemo, useRef, useState } from "react"
import { sankey, sankeyLinkHorizontal, type SankeyLink, type SankeyNode } from "d3-sankey"
import { cn } from "@/lib/utils"

// Fluss von „Erstellt“ bis zum Ergebnis. Layout rechnet d3-sankey, gezeichnet wird ein eigenes SVG in den Farben der
// Oberfläche. Farbe trägt nur den Stand (läuft gut, wartet auf Entscheidung, Absage, ruht); jeder Knoten hat seinen
// Namen und seine Zahl als Text daneben, Hover zeigt den genauen Fluss.

export type Fluss = { von: string; nach: string; wert: number }
type Knoten = { name: string }
type K = SankeyNode<Knoten, object>
type L = SankeyLink<Knoten, object>

const HOEHE = 340
const KNOTEN_BREITE = 11
const RAND_RECHTS = 200 // Platz für die Beschriftung der letzten Spalte

// Reihenfolge von oben nach unten innerhalb einer Spalte: Gutes oben, Ruhendes unten.
const ORDNUNG = [
  "Erstellt", "Abgeschickt", "Rückmeldung", "Gespräch", "Angebot", "Gespräch läuft", "In Prüfung",
  "Absage nach Gespräch", "Absage", "Zurückgezogen nach Gespräch", "Zurückgezogen", "Noch offen", "Nicht abgeschickt",
]

function rang(name: string): number {
  const i = ORDNUNG.indexOf(name)
  return i < 0 ? (name.startsWith("Keine Antwort") ? ORDNUNG.length - 1.5 : ORDNUNG.length) : i
}

function farbe(name: string): string {
  if (["Abgeschickt", "Rückmeldung", "Gespräch", "Angebot", "Gespräch läuft"].includes(name)) return "var(--brand-ink)"
  if (name === "In Prüfung") return "var(--warn)"
  if (name.startsWith("Absage")) return "var(--destructive)"
  if (name === "Erstellt") return "var(--foreground)"
  return "oklch(0.72 0 0)"
}

function useBreite() {
  const ref = useRef<HTMLDivElement>(null)
  const [breite, setBreite] = useState(0)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setBreite(Math.floor(e.contentRect.width)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, breite] as const
}

type Hinweis = { x: number; y: number; text: string }

export function Sankey({ links }: { links: Fluss[] }) {
  const [ref, breite] = useBreite()
  const [aktiv, setAktiv] = useState<string | null>(null)
  const [hinweis, setHinweis] = useState<Hinweis | null>(null)

  const layout = useMemo(() => {
    if (breite < 300 || !links.length) return null
    const namen = [...new Set(links.flatMap((l) => [l.von, l.nach]))]
    const gen = sankey<Knoten, object>()
      .nodeId((n) => n.name)
      .nodeWidth(KNOTEN_BREITE)
      .nodePadding(16)
      .nodeSort((a, b) => rang(a.name) - rang(b.name))
      .extent([[1, 6], [breite - RAND_RECHTS, HOEHE - 6]])
    return gen({
      nodes: namen.map((name) => ({ name })),
      links: links.map((l) => ({ source: l.von, target: l.nach, value: l.wert })),
    })
  }, [links, breite])

  const gesamt = links.filter((l) => l.von === "Erstellt").reduce((s, l) => s + l.wert, 0) || 1
  const zeigen = (e: React.MouseEvent, text: string) => {
    const box = ref.current?.getBoundingClientRect()
    if (box) setHinweis({ x: e.clientX - box.left, y: e.clientY - box.top, text })
  }
  const weg = () => {
    setAktiv(null)
    setHinweis(null)
  }
  const anteil = (n: number) => `${Math.round((n / gesamt) * 100)} %`
  const name = (k: K | string | number) => (typeof k === "object" ? k.name : String(k))

  return (
    <div ref={ref} className="relative w-full" onMouseLeave={weg}>
      {layout && (
        <svg width={breite} height={HOEHE} role="img" aria-label="Fluss der Bewerbungen vom Erstellen bis zum Ergebnis">
          <g fill="none">
            {layout.links.map((l: L, i) => {
              const id = `l${i}`
              const hervor = aktiv === id || aktiv === name(l.source) || aktiv === name(l.target)
              return (
                <path
                  key={id}
                  d={sankeyLinkHorizontal()(l) ?? ""}
                  stroke={farbe(name(l.target))}
                  strokeWidth={Math.max(1.5, l.width ?? 1)}
                  className="transition-[stroke-opacity] duration-150"
                  strokeOpacity={aktiv ? (hervor ? 0.5 : 0.1) : 0.28}
                  onMouseEnter={() => setAktiv(id)}
                  onMouseMove={(e) => zeigen(e, `${name(l.source)} → ${name(l.target)}: ${l.value}`)}
                />
              )
            })}
          </g>
          {layout.nodes.map((k) => {
            const x0 = k.x0 ?? 0, x1 = k.x1 ?? 0, y0 = k.y0 ?? 0, y1 = k.y1 ?? 0
            const letzte = !(k.sourceLinks?.length)
            return (
              <g
                key={k.name}
                onMouseEnter={() => setAktiv(k.name)}
                onMouseMove={(e) => zeigen(e, `${k.name}: ${k.value} (${anteil(k.value ?? 0)} der erstellten)`)}
              >
                <rect x={x0} y={y0} width={x1 - x0} height={Math.max(2, y1 - y0)} rx={3} fill={farbe(k.name)} />
                <text
                  x={x1 + 8}
                  y={(y0 + y1) / 2}
                  dy="0.35em"
                  className={cn("text-[13px]", !letzte && "[paint-order:stroke] [stroke:var(--background)] [stroke-width:4px] [stroke-linejoin:round]")}
                >
                  <tspan className="fill-foreground font-medium">{k.name}</tspan>
                  <tspan className="fill-muted-foreground tabular-nums" dx={6}>{k.value}</tspan>
                </text>
              </g>
            )
          })}
        </svg>
      )}
      {!layout && <div style={{ height: HOEHE }} />}
      {hinweis && (
        <div
          className="pointer-events-none absolute z-10 rounded-md bg-foreground px-2.5 py-1.5 text-xs whitespace-nowrap text-background shadow-md"
          style={{ left: Math.min(hinweis.x + 12, Math.max(0, breite - 220)), top: hinweis.y + 14 }}
        >
          {hinweis.text}
        </div>
      )}
    </div>
  )
}
