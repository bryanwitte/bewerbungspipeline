import { useEffect } from "react"
import { Command, CommandDialog, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList, CommandShortcut } from "@/components/ui/command"
import { useDaten } from "@/lib/daten"
import { gehe } from "@/lib/router"
import { STATUS_TEXT, type Bewerbung } from "@/lib/typen"

type Aktion = { text: string; tun: () => void; kurz?: string }

/** ⌘K: zu jeder Ansicht und jeder Bewerbung springen, ohne die Maus. */
export function Befehle({ offen, setOffen, aktionen }: { offen: boolean; setOffen: (o: boolean) => void; aktionen: Aktion[] }) {
  const bew = useDaten<Bewerbung[]>(offen ? "/api/bewerbungen" : null)

  useEffect(() => {
    const taste = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault()
        setOffen(!offen)
      }
    }
    window.addEventListener("keydown", taste)
    return () => window.removeEventListener("keydown", taste)
  }, [offen, setOffen])

  const los = (fn: () => void) => () => {
    setOffen(false)
    fn()
  }
  const ansichten: Aktion[] = [
    { text: "Heute", tun: () => gehe("heute"), kurz: "G H" },
    { text: "Bewerbungen und Warteschlange", tun: () => gehe("liste"), kurz: "G B" },
    { text: "Kontakte", tun: () => gehe("kontakte"), kurz: "G K" },
    { text: "Profil und Daten", tun: () => gehe("daten"), kurz: "G D" },
    { text: "Statistik", tun: () => gehe("statistik") },
    { text: "Einstellungen", tun: () => gehe("einstellungen") },
    { text: "Was du suchst, Verfügbarkeit", tun: () => gehe("daten/suche") },
    { text: "Motivation", tun: () => gehe("daten/motivation") },
    { text: "Verbrauch", tun: () => gehe("verbrauch") },
  ]

  return (
    <CommandDialog open={offen} onOpenChange={setOffen} title="Suchen und springen" description="Ansicht, Aktion oder Bewerbung">
      <Command className="font-sans">
      <CommandInput placeholder="Firma, Rolle oder Befehl …" />
      <CommandList>
        <CommandEmpty>Nichts gefunden.</CommandEmpty>
        <CommandGroup heading="Aktionen">
          {aktionen.map((a) => (
            <CommandItem key={a.text} onSelect={los(a.tun)}>
              {a.text}
            </CommandItem>
          ))}
        </CommandGroup>
        <CommandGroup heading="Ansichten">
          {ansichten.map((a) => (
            <CommandItem key={a.text} onSelect={los(a.tun)}>
              {a.text}
              {a.kurz && <CommandShortcut>{a.kurz}</CommandShortcut>}
            </CommandItem>
          ))}
        </CommandGroup>
        {!!bew.daten?.length && (
          <CommandGroup heading="Bewerbungen">
            {bew.daten.map((b) => (
              <CommandItem key={b.id} value={`${b.firma} ${b.rolle} ${b.id}`} onSelect={los(() => gehe(`b/${encodeURIComponent(b.id)}`))}>
                <span className="truncate">
                  <span className="font-medium">{b.firma}</span>
                  <span className="text-muted-foreground"> · {b.rolle}</span>
                </span>
                <CommandShortcut>{STATUS_TEXT[b.status]}</CommandShortcut>
              </CommandItem>
            ))}
          </CommandGroup>
        )}
      </CommandList>
      </Command>
    </CommandDialog>
  )
}
