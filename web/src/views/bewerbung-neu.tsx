import { useState } from "react"
import { ChevronRight } from "lucide-react"
import { toast } from "sonner"
import { JobZeilen } from "@/components/seite"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { Textarea } from "@/components/ui/textarea"
import { fehlertext, jobStarten, post } from "@/lib/api"
import { geaendert } from "@/lib/daten"
import { gehe } from "@/lib/router"
import { LEADS } from "./bewerbung-typen"

/** Eine Stelle per Link: der schnelle Weg, Details eingeklappt. „In die Warteschlange“ speichert alles ohne KI,
 *  die Bewerbung entsteht dann beim nächsten Lauf der Warteschlange (geht also auch bei aufgebrauchtem Limit). */
export function NeueBewerbung({ offen, setOffen }: { offen: boolean; setOffen: (o: boolean) => void }) {
  const [url, setUrl] = useState("")
  const [text, setText] = useState("")
  const [hinweise, setHinweise] = useState("")
  const [sprache, setSprache] = useState("auto")
  const [anschreiben, setAnschreiben] = useState(true)
  const [leadArt, setLeadArt] = useState("portal")
  const [leadDetails, setLeadDetails] = useState("")
  const [mehr, setMehr] = useState(false)
  const [schritte, setSchritte] = useState<string[] | null>(null)
  const [fehler, setFehler] = useState("")

  const los = async (e: React.FormEvent) => {
    e.preventDefault()
    setFehler("")
    setSchritte([])
    try {
      const bid = await jobStarten<string>(
        "/api/bewerbungen",
        { url, text, sprache, hinweise, anschreiben, lead_art: leadArt, lead_details: leadDetails, art: "auto", typ: "auto", anrede: "auto" },
        setSchritte,
      )
      geaendert()
      gehe(`b/${encodeURIComponent(bid)}`)
    } catch (err) {
      setFehler(fehlertext(err))
      setSchritte(null)
    }
  }
  const laeuft = schritte !== null

  const einreihen = async () => {
    setFehler("")
    try {
      const r = await post<{ neu: number; doppelt: { url: string; wo: string }[] }>("/api/warteschlange/einzeln", {
        url, text, sprache, hinweise, anschreiben, lead_art: leadArt, lead_details: leadDetails,
      })
      if (!r.neu) {
        setFehler(`Schon da: ${r.doppelt[0]?.wo === "warteschlange" ? "in der Warteschlange" : r.doppelt[0]?.wo}`)
        return
      }
      toast.success("In der Warteschlange", { description: "Die Bewerbung entsteht beim nächsten Lauf." })
      geaendert()
      setUrl(""); setText(""); setHinweise(""); setLeadArt("portal"); setLeadDetails("")
      setOffen(false)
    } catch (err) {
      setFehler(fehlertext(err))
    }
  }

  return (
    <Dialog open={offen} onOpenChange={(o) => !laeuft && setOffen(o)}>
      <DialogTrigger asChild>
        <Button>+ Neue Bewerbung</Button>
      </DialogTrigger>
      <DialogContent className="sm:max-w-xl">
        <form onSubmit={los} className="grid gap-5">
          <DialogHeader>
            <DialogTitle className="text-2xl font-semibold">Neue Bewerbung</DialogTitle>
            <DialogDescription>Link zur Anzeige. Erstellen dauert zwei bis vier Minuten, die Warteschlange braucht jetzt keine KI.</DialogDescription>
          </DialogHeader>
          <Input autoFocus type="url" placeholder="https://…" value={url} onChange={(e) => setUrl(e.target.value)} disabled={laeuft} />

          <button type="button" onClick={() => setMehr(!mehr)} className="flex items-center gap-1 text-left text-sm text-muted-foreground hover:text-foreground">
            <ChevronRight className={`size-3.5 transition-transform ${mehr ? "rotate-90" : ""}`} />
            Mehr Optionen
          </button>
          {mehr && (
            <div className="grid gap-4">
              <div className="grid gap-1.5">
                <Label htmlFor="nbText">Anzeigentext (hat Vorrang vor dem Link)</Label>
                <Textarea id="nbText" rows={5} value={text} onChange={(e) => setText(e.target.value)} />
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="grid gap-1.5">
                  <Label>Sprache</Label>
                  <Select value={sprache} onValueChange={setSprache}>
                    <SelectTrigger className="w-full">
                      <SelectValue />
                    </SelectTrigger>
                    <SelectContent>
                      <SelectItem value="auto">wie die Anzeige</SelectItem>
                      <SelectItem value="de">Deutsch</SelectItem>
                      <SelectItem value="en">Englisch</SelectItem>
                    </SelectContent>
                  </Select>
                </div>
                <label className="flex items-end gap-2 pb-2 text-sm">
                  <Checkbox checked={anschreiben} onCheckedChange={(c) => setAnschreiben(c === true)} />
                  Anschreiben gleich mit
                </label>
              </div>
              <div className="grid gap-1.5">
                <Label>Kontakt</Label>
                <Select value={leadArt} onValueChange={setLeadArt}>
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    {Object.entries(LEADS).map(([w, t]) => (
                      <SelectItem key={w} value={w}>{t}</SelectItem>
                    ))}
                  </SelectContent>
                </Select>
                <Textarea rows={2} placeholder="Name, Rolle, Mail oder LinkedIn, woher ihr euch kennt" value={leadDetails} onChange={(e) => setLeadDetails(e.target.value)} />
              </div>
              <div className="grid gap-1.5">
                <Label htmlFor="nbHinweise">Hinweise fürs Anschreiben</Label>
                <Textarea id="nbHinweise" rows={2} placeholder="z. B. verfügbar ab Februar 2027 für 6 Monate" value={hinweise} onChange={(e) => setHinweise(e.target.value)} />
              </div>
            </div>
          )}

          {laeuft && <JobZeilen schritte={schritte} />}
          {fehler && <p className="text-sm text-destructive">{fehler}</p>}
          <DialogFooter>
            <Button type="button" variant="secondary" disabled={laeuft || (!url.trim() && !text.trim())} onClick={einreihen} title="Ohne KI speichern, die Bewerbung entsteht beim nächsten Lauf">
              In die Warteschlange
            </Button>
            <Button type="submit" disabled={laeuft || (!url.trim() && !text.trim())}>
              {laeuft ? "Wird erstellt …" : "Erstellen"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
