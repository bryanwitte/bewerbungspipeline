import { useState } from "react"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { post } from "@/lib/api"
import type { Aktion } from "./heute-firma"

/** Firmen, die weder Kaltmail noch Ablauf bekommen, z. B. der aktuelle Arbeitgeber. */
export function Sperrliste({ gesperrt, aktion }: { gesperrt: { name: string; grund: string }[]; aktion: Aktion }) {
  const [name, setName] = useState("")
  const [grund, setGrund] = useState("")
  const sperren = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    await aktion(`${name} steht auf der Sperrliste`, () => post("/api/ablauf/sperren", { name, grund }))
    setName("")
    setGrund("")
  }
  const [auf, setAuf] = useState(false)
  if (!auf)
    return (
      <button className="mt-6 block text-sm font-medium text-muted-foreground hover:text-foreground" onClick={() => setAuf(true)}>
        Sperrliste{gesperrt.length ? ` (${gesperrt.length})` : ""}
      </button>
    )
  return (
    <section className="mt-6">
      <button className="mb-2 text-sm font-medium text-muted-foreground hover:text-foreground" onClick={() => setAuf(false)}>
        Sperrliste ausblenden
      </button>
      <ul className="divide-y">
        {gesperrt.map((g) => (
          <li key={g.name} className="flex items-baseline gap-3 py-2 text-[15px]">
            <span className="shrink-0 font-medium">{g.name}</span>
            <span className="min-w-0 truncate text-muted-foreground" title={g.grund}>{g.grund}</span>
            <Button
              variant="ghost"
              size="xs"
              className="ml-auto text-muted-foreground"
              onClick={() => aktion(`${g.name} entfernt`, () => post("/api/ablauf/entsperren", { name: g.name }))}
            >
              Entfernen
            </Button>
          </li>
        ))}
      </ul>
      <form onSubmit={sperren} className="mt-3 flex gap-2">
        <Input className="max-w-56" placeholder="Firma" value={name} onChange={(e) => setName(e.target.value)} />
        <Input placeholder="Grund, optional" value={grund} onChange={(e) => setGrund(e.target.value)} />
        <Button type="submit" variant="outline" disabled={!name.trim()}>
          Sperren
        </Button>
      </form>
    </section>
  )
}
