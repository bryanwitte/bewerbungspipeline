import { useState } from "react"
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog"
import { Input } from "@/components/ui/input"

export function BeendenDialog({ offen, setOffen, name, beenden }: { offen: boolean; setOffen: (o: boolean) => void; name: string; beenden: (grund: string) => Promise<unknown> }) {
  const [grund, setGrund] = useState("")
  return (
    <AlertDialog open={offen} onOpenChange={setOffen}>
      <AlertDialogContent>
        <AlertDialogHeader>
          <AlertDialogTitle>{name} beenden?</AlertDialogTitle>
          <AlertDialogDescription>Keine weiteren Schritte. Fortsetzen geht jederzeit.</AlertDialogDescription>
        </AlertDialogHeader>
        <Input autoFocus placeholder="Grund, optional" value={grund} onChange={(e) => setGrund(e.target.value)} />
        <AlertDialogFooter>
          <AlertDialogCancel>Abbrechen</AlertDialogCancel>
          <AlertDialogAction onClick={() => beenden(grund)}>Beenden</AlertDialogAction>
        </AlertDialogFooter>
      </AlertDialogContent>
    </AlertDialog>
  )
}
