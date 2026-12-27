// Diktat: lokal mit Whisper (Server), sonst Spracherkennung des Browsers. Immer nur eine Aufnahme gleichzeitig.

type Stopp = () => Promise<void>
type Erkennung = {
  lang: string
  continuous: boolean
  interimResults: boolean
  onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  start: () => void
  stop: () => void
}

let aktiv: Stopp | null = null
let motor: Promise<string> | null = null
const SR = (window as unknown as { SpeechRecognition?: new () => Erkennung; webkitSpeechRecognition?: new () => Erkennung }).SpeechRecognition ??
  (window as unknown as { webkitSpeechRecognition?: new () => Erkennung }).webkitSpeechRecognition

export const diktatMotor = (): Promise<string> =>
  (motor ??= fetch("/api/diktat")
    .then((r) => r.json())
    .then((d: { motor?: string }) => d.motor ?? "browser")
    .catch(() => "browser"))

export const kannBrowser = () => Boolean(SR)

export function spracheLesen(): string {
  try {
    return localStorage.getItem("micLang") || "de-DE"
  } catch {
    return "de-DE"
  }
}
export function spracheSetzen(s: string) {
  try {
    localStorage.setItem("micLang", s)
  } catch {
    /* egal */
  }
}

/** Beendet eine laufende Aufnahme (z. B. vor dem Speichern), damit der erkannte Text noch ankommt. */
export async function diktatBeenden() {
  if (aktiv) await aktiv()
}

/** Startet die Aufnahme. anhaengen bekommt erkannte Stücke, zwischen den Zwischenstand (nur Browser). */
export async function diktatStarten(opt: { sprache: string; anhaengen: (t: string) => void; zwischen?: (t: string) => void; zustand: (z: string) => void }): Promise<Stopp> {
  await diktatBeenden()
  const m = await diktatMotor()
  const stopp = m === "whisper" ? await whisper(opt) : browser(opt)
  aktiv = stopp
  return stopp
}

async function whisper({ sprache, anhaengen, zustand }: { sprache: string; anhaengen: (t: string) => void; zustand: (z: string) => void }): Promise<Stopp> {
  const strom = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
  let ctx: AudioContext
  try {
    ctx = new AudioContext({ sampleRate: 16000 })
  } catch {
    ctx = new AudioContext()
  }
  const quelle = ctx.createMediaStreamSource(strom)
  const proc = ctx.createScriptProcessor(4096, 1, 1)
  const teile: Float32Array[] = []
  proc.onaudioprocess = (e) => teile.push(new Float32Array(e.inputBuffer.getChannelData(0)))
  quelle.connect(proc)
  proc.connect(ctx.destination)
  const t0 = Date.now()
  const uhr = setInterval(() => {
    const s = Math.floor((Date.now() - t0) / 1000)
    zustand(`${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`)
  }, 250)
  zustand("0:00")
  let fertig: Promise<void> | null = null
  const stopp: Stopp = () =>
    (fertig ??= (async () => {
      clearInterval(uhr)
      proc.disconnect()
      quelle.disconnect()
      strom.getTracks().forEach((t) => t.stop())
      const rate = ctx.sampleRate
      await ctx.close()
      zustand("erkennt …")
      const audio = new Float32Array(teile.reduce((n, t) => n + t.length, 0))
      let o = 0
      for (const t of teile) {
        audio.set(t, o)
        o += t.length
      }
      try {
        const r = await fetch(`/api/diktat?rate=${rate}&sprache=${sprache.slice(0, 2)}`, { method: "POST", body: audio.buffer, headers: { "Content-Type": "application/octet-stream" } })
        const d = (await r.json()) as { text?: string; info?: string; detail?: string }
        if (!r.ok) throw new Error(d.detail || r.statusText)
        if (d.text) anhaengen(d.text)
        zustand(d.text ? "" : d.info || "nichts erkannt")
      } catch (e) {
        zustand(`Diktat fehlgeschlagen: ${e instanceof Error ? e.message : e}`)
      }
      if (aktiv === stopp) aktiv = null
    })())
  return stopp
}

function browser({ sprache, anhaengen, zwischen, zustand }: { sprache: string; anhaengen: (t: string) => void; zwischen?: (t: string) => void; zustand: (z: string) => void }): Stopp {
  if (!SR) throw new Error("Dieser Browser kann nicht diktieren. Nutze die macOS-Diktierfunktion (zweimal Fn).")
  let rec: Erkennung | null = new SR()
  rec.lang = sprache
  rec.continuous = true
  rec.interimResults = true
  rec.onresult = (e) => {
    let fin = ""
    let zw = ""
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const t = e.results[i][0].transcript
      if (e.results[i].isFinal) fin += t
      else zw += t
    }
    if (fin) anhaengen(fin.trim())
    zwischen?.(zw)
  }
  rec.onerror = (e) => {
    if (e.error === "not-allowed" || e.error === "service-not-allowed") {
      zustand("Mikrofon verweigert")
      void stopp()
    }
  }
  rec.onend = () => {
    try {
      rec?.start()
    } catch {
      void stopp()
    }
  }
  const stopp: Stopp = async () => {
    if (rec) {
      rec.onend = null
      rec.stop()
    }
    rec = null
    zwischen?.("")
    zustand("")
    if (aktiv === stopp) aktiv = null
  }
  rec.start()
  zustand("hört zu …")
  return stopp
}
