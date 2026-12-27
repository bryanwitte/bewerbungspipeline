import { useState } from "react"
import { toast } from "sonner"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetFooter, SheetHeader, SheetTitle } from "@/components/ui/sheet"
import { fehlertext } from "@/lib/api"
import type { Kontakt } from "@/lib/typen"

/** Kaltmail lesen wie einen Brief, dann in Apple Mail öffnen und nach dem Abschicken abhaken. */
export function MailEntwurf({ offen, zu, an, entwurf, oeffnen, erledigt }: {
  offen: boolean
  zu: () => void
  an: Kontakt
  entwurf: { betreff: string; text: string; woerter?: number }
  oeffnen: () => Promise<unknown>
  erledigt: () => Promise<unknown>
}) {
  const [geoeffnet, setGeoeffnet] = useState(false)
  const inMail = async () => {
    try {
      await oeffnen()
      setGeoeffnet(true)
      toast.success("In Apple Mail geöffnet", { description: "Prüfen, abschicken, dann hier abhaken." })
    } catch (e) {
      toast.error(fehlertext(e))
    }
  }
  return (
    <Sheet open={offen} onOpenChange={(o) => !o && zu()}>
      <SheetContent className="w-[min(40rem,100vw)] gap-0 sm:max-w-none">
        <SheetHeader className="border-b px-8 pt-8 pb-5">
          <SheetDescription className="text-sm">
            an {an.name}
            {an.rolle ? `, ${an.rolle}` : ""}
            {an.email ? ` · ${an.email}` : ""}
          </SheetDescription>
          <SheetTitle className="text-2xl font-semibold">{entwurf.betreff}</SheetTitle>
        </SheetHeader>
        <div className="flex-1 overflow-auto px-8 py-6">
          <p className="max-w-[34rem] text-[16px] leading-relaxed whitespace-pre-wrap">{entwurf.text}</p>
          {entwurf.woerter && <p className="mt-6 text-sm text-muted-foreground">{entwurf.woerter} Wörter</p>}
        </div>
        <SheetFooter className="flex-row justify-end gap-2 border-t px-8 py-5">
          <Button variant={geoeffnet ? "outline" : "default"} onClick={inMail}>
            In Apple Mail öffnen
          </Button>
          <Button
            variant={geoeffnet ? "default" : "outline"}
            className={geoeffnet ? "bg-brand text-white hover:bg-brand/90" : ""}
            onClick={async () => {
              await erledigt()
              zu()
            }}
          >
            Geschickt
          </Button>
        </SheetFooter>
      </SheetContent>
    </Sheet>
  )
}
