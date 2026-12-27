// Reiter „Stellensuche“ als geführter Ablauf in fünf Schritten: Gerüst, Schrittleiste, gemeinsame Hilfen und
// Schritt 1 (Suchinterview, Suchprofil, Geschmack). Schritte 2 bis 5 in suche_finden.js, suche_sichten.js, suche_kontakte.js.
// Wird vor dem Hauptscript in index.html geladen und nutzt dessen Helfer ($, esc, api, warte, mikrofone,
// alertBox, ART, app, MIC_AKTIV) erst beim Aufruf.

const SU_ENTWURF = "suche";  // Schlüssel für unabgeschickte Antworten (gleicher Speicher wie bei den Befragungen)
const SU_ART = {praktikum: "Praktikum", werkstudent: "Werkstudent", festanstellung: "Festanstellung",
  abschlussarbeit: "Abschlussarbeit", trainee: "Trainee", freelance: "Freelance"};
const SU_UMFANG = {vollzeit: "Vollzeit", teilzeit: "Teilzeit", egal: "egal"};
const SU_REMOTE = {egal: "egal", bevorzugt: "bevorzugt", nur: "nur remote", nein: "nicht remote"};
const SU_GEWICHT = {hoch: "ok", mittel: "", niedrig: ""};
const SU_VORLAGE = `zusammenfassung: Praktikum vor dem Master, möglichst nah an Gründern.
hart:
  start_fruehestens: 2027-01
  start_spaetestens: 2027-01
  dauer_monate: 3
  umfang: vollzeit
  arten: [praktikum]
  orte: [Berlin, München, Remote]
  remote: egal
  sprachen: [de, en]
  ausschluss: [Zeitarbeit]
weich:
- text: Direkt mit Gründern arbeiten
  gewicht: hoch
kategorien:
- id: founders-associate
  name: Founders Associate
  beschreibung: Rechte Hand der Gründer in einem jungen Startup
  suchbegriffe: [Founders Associate, Founder's Associate, CEO Office Intern]
`;

// Zustand des Reiters: Profil, Interview, Entwurf, Tab im Profil, dazu Treffer und Kontakte für die Schrittleiste
let SU = {profil: null, yaml: "", fehler: null, iv: null, entwurf: "", tab: "ansicht", treffer: [], laeufe: [], gruende: {},
  kontakte: [], geschmack: null};
let SU_TIMER = null;
let SU_URL = "";  // Link, den das Formular „Neue Bewerbung“ übernehmen soll (Rückfall, wenn der Anzeigentext nicht lädt)

const SU_SCHRITTE = [
  ["profil", "Profil", "Was suchst du?"],
  ["finden", "Finden", "Stellen suchen und bewerten"],
  ["sichten", "Sichten", "Merken oder aussortieren"],
  ["gemerkt", "Gemerkt", "Kontakte, Bewerbung"],
  ["kontakte", "Kontakte", "Anschreiben, nachfassen"],
];
const SU_QUELLE = {arbeitsagentur: "Arbeitsagentur", arbeitnow: "Arbeitnow", linkedin: "LinkedIn", greenhouse: "Greenhouse",
  lever: "Lever", ashby: "Ashby", personio: "Personio", getro: "VC-Jobboard", firmen: "Karriereseiten"};
const SU_ATS = {greenhouse: "Greenhouse", lever: "Lever", ashby: "Ashby", personio: "Personio", getro: "Getro (VC-Board)"};
const SU_TYP = {startup: "Startup", scaleup: "Scale-up", mittelstand: "Mittelstand", konzern: "Konzern", big_tech: "Big Tech",
  forschung: "Forschung", beratung: "Beratung", andere: "Andere", vc: "VC", unklar: ""};

// Ungefähre Token-Kosten der KI-Schritte, gemessen am 19.10. (siehe HANDOVER.md), einheitlich an den Knöpfen
const SU_KOSTEN = {bewerten: "≈ 8k Tokens je 25 Treffer", entdecken: "≈ 35k Tokens", kontakte: "≈ 35k Tokens",
  person: "≈ 25k Tokens", kaltmail: "≈ 6k Tokens", nachricht: "≈ 5k Tokens", bewerbung: "≈ 100k Tokens", initiativ: "≈ 35k Tokens", firmeninfo: "≈ 5k Tokens je 25 Firmen"};
const suKosten = art => `<span class="kosten">${SU_KOSTEN[art]}</span>`;

function suVorbelegung() { const u = SU_URL; SU_URL = ""; return u; }

function suDatum(iso) {
  if (!iso) return "";
  const d = new Date(iso.length === 10 ? iso + "T12:00:00" : iso);
  return isNaN(d) ? iso : d.toLocaleDateString("de-DE", {day: "2-digit", month: "2-digit"});
}

function suSlug(text) {  // wie suchprofil._slug, damit Firmen aus Treffern und Kontakten zusammenpassen
  return (text || "").toLowerCase().replace(/ä/g, "ae").replace(/ö/g, "oe").replace(/ü/g, "ue").replace(/ß/g, "ss")
    .normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "") || "kategorie";
}

// Wie firmenprofile.schluessel in Python: gleiche Firma trotz „GmbH“, Schreibweise oder Gender-Zusatz
function suFirmaKey(name) {
  const t = (name || "").toLowerCase()
    .replace(/\((?:[^)]*\b(?:m|w|f|d|x|gn|mwd|all genders?|alle geschlechter|div)\b[^)]*)\)|\bm\/w\/d\b|\bw\/m\/d\b/g, " ")
    .replace(/['’]/g, "").replace(/[^a-z0-9äöüß]+/g, " ").trim();
  return t.replace(/\b(gmbh|ag|se|kg|co|inc|ltd|ug|gbr|kgaa|mbh|haftungsbeschränkt|llc|bv|sas)\b/g, " ").trim().replace(/\s+/g, "-");
}

const suFirmenprofil = name => (SU.firmenprofile || {})[suFirmaKey(name)] || null;

// Steckbrief einer Firma für Karten: Kurzbeschreibung, Eckdaten, Themen, Herkunft der Angaben
// Ganz kurze Zeile zur Firma, z. B. „München, Robotik & KI, 3 Mio. Euro Seed“
function suFirmaZeile(name) {
  const p = suFirmenprofil(name);
  if (!p) return "";
  const themen = (p.themen || []).slice(0, 2).join(" & ");
  const geld = (p.finanzierung || "").length > 45 ? p.finanzierung.slice(0, 44) + "…" : (p.finanzierung || "");
  const phase = p.phase && !geld.toLowerCase().includes(p.phase.toLowerCase()) ? p.phase : "";
  return [p.ort, themen, [geld, phase].filter(Boolean).join(", ")].filter(Boolean).join(", ");
}

function suFirmaHtml(name, ausfuehrlich = true) {
  const p = suFirmenprofil(name);
  if (!p) return ausfuehrlich ? `<div class="small muted" style="margin-top:8px">Noch keine Infos zu ${esc(name)}.</div>` : "";
  const orte = [p.ort, ...(p.standorte || [])].filter(Boolean);
  const eck = [orte.length ? (orte.length > 1 ? `Sitz ${orte[0]}, auch ${orte.slice(1).join(", ")}` : `Sitz ${orte[0]}`) : "",
    p.gegruendet ? `gegründet ${p.gegruendet}` : "", p.phase, p.finanzierung, p.mitarbeiter ? `${p.mitarbeiter} Leute` : ""].filter(Boolean);
  return `<div class="small" style="margin-top:8px;padding:8px 10px;background:var(--bg);border-radius:8px">
      <b>${esc(name)}:</b> ${esc(p.kurz)}
      ${ausfuehrlich && eck.length ? `<div class="muted" style="margin-top:2px">${eck.map(esc).join(" · ")}</div>` : ""}
      ${ausfuehrlich && (p.themen || []).length ? `<div style="margin-top:4px">${p.themen.map(x => `<span class="chip">${esc(x)}</span>`).join(" ")}</div>` : ""}
      ${ausfuehrlich && p.quelle !== "websuche" ? '<div class="muted" style="margin-top:2px;font-size:11px">Laut Claude aus Anzeige und Vorwissen, nicht geprüft.</div>' : ""}</div>`;
}

const suIstFirma = t => t.typ === "firma";
const suTitel = t => suIstFirma(t) ? t.firma : t.titel;

function suPassung(t, gross = false) {
  const stil = gross ? "font-size:18px;padding:4px 12px" : "";
  if (!t.bewertung) return `<span class="chip" style="${stil}" title="Noch nicht bewertet">?</span>`;
  const p = t.bewertung.passung;
  return `<span class="chip ${p >= 80 ? "ok" : p >= 50 ? "mid" : "bad"}" style="${stil}" title="Passung laut Claude">${p}</span>`;
}

// Zähler für die Schrittleiste
const suZuSichten = () => SU.treffer.filter(t => t.status === "neu" && !t.urteil);
const suGemerkt = () => SU.treffer.filter(t => t.status === "gemerkt");
const suNachfassen = () => SU.kontakte.flatMap(f => f.kontakte).filter(k => k.nachfassen);

async function suDatenLaden() {
  const [tr, ko, fi, fp] = await Promise.all([api("/api/suche/treffer"), api("/api/suche/kontakte").catch(() => ({firmen: []})),
    api("/api/suche/firmen").catch(() => []), api("/api/suche/firmenprofile").catch(() => ({profile: {}, fehlend: 0}))]);
  SU = {...SU, treffer: tr.treffer, standorte: tr.standorte, laeufe: tr.laeufe, gruende: tr.gruende, kontakte: ko.firmen, hunter: ko.hunter, firmen: fi,
    firmenprofile: fp.profile, profileFehlend: fp.fehlend, notizMax: ko.notiz_max || 300, kaltmailMax: ko.kaltmail_max || 90};
}

function suSchrittleiste(aktiv) {
  const el = $("#suSchritte");
  if (!el) return;
  const info = {
    profil: SU.profil ? "✓ fertig" : "",
    finden: SU.treffer.length ? `${SU.treffer.length} Treffer` : "",
    sichten: suZuSichten().length ? `${suZuSichten().length} offen` : "",
    gemerkt: suGemerkt().length ? `${suGemerkt().length} gemerkt${suGemerkt().some(t => t.urteil === "top") ? `, ${suGemerkt().filter(t => t.urteil === "top").length} Top` : ""}` : "",
    kontakte: suNachfassen().length ? `${suNachfassen().length}× nachfassen` : (SU.kontakte.length ? `${SU.kontakte.length} ${SU.kontakte.length === 1 ? "Firma" : "Firmen"}` : ""),
  };
  el.innerHTML = SU_SCHRITTE.map(([k, t, s], i) => `<button class="schritt ${k === aktiv ? "on" : ""} ${k === "profil" && SU.profil ? "fertig" : ""}" data-schritt="${k}">
      <span class="nr">${i + 1}</span><span><span class="t">${t}</span><br><span class="s">${s}</span></span>
      ${info[k] ? `<span class="z">${esc(info[k])}</span>` : ""}</button>`).join("");
  el.querySelectorAll("[data-schritt]").forEach(b => b.onclick = () => { location.hash = "#suche/" + b.dataset.schritt; });
}

function suWeiter(schritt, text) {
  return `<button class="primary" data-weiter="${schritt}">${esc(text)} →</button>`;
}

function suWeiterVerdrahten(el) {
  el.querySelectorAll("[data-weiter]").forEach(b => b.onclick = () => { location.hash = "#suche/" + b.dataset.weiter; });
}

function suStandardSchritt() {
  if (!SU.profil) return "profil";
  return suZuSichten().length ? "sichten" : "finden";
}

async function viewSuche(arg) {
  app.innerHTML = '<div class="small muted">lädt …</div>';
  try {
    const [p, iv, entw, gs] = await Promise.all([api("/api/suche/profil"), api("/api/suche/interview"),
      api("/api/interviews/entwuerfe").catch(() => ({})), api("/api/suche/geschmack").catch(() => null), suDatenLaden()]);
    SU = {...SU, ...p, iv, entwurf: entw[SU_ENTWURF] || "", geschmack: gs};
  } catch (e) { app.innerHTML = ""; alertBox(app, e.message); return; }
  const schritt = SU_SCHRITTE.some(([k]) => k === arg) ? arg : suStandardSchritt();
  if (arg !== schritt) history.replaceState(null, "", "#suche/" + schritt);  // Adresse zeigt den Schritt, ohne neu zu laden
  app.innerHTML = `<div class="schritte" id="suSchritte"></div><div id="suInhalt"></div>`;
  suSchrittleiste(schritt);
  const el = $("#suInhalt");
  if (schritt !== "profil" && !SU.profil) {
    el.innerHTML = `<div class="panel"><p>Zuerst braucht es ein Suchprofil.</p>${suWeiter("profil", "Zu Schritt 1: Profil")}</div>`;
    return suWeiterVerdrahten(el);
  }
  const ansichten = {finden: suFindenAnsicht, sichten: suSichtenAnsicht, gemerkt: suGemerktAnsicht, kontakte: suKontakteStart};
  if (ansichten[schritt]) return ansichten[schritt](el);
  if (SU.profil) {  // Rückkehr: das fertige Profil steht im Mittelpunkt, das Interview ist zum Anpassen da
    const offen = SU.iv?.vorschlag && !SU.iv?.uebernommen;
    el.innerHTML = `<div style="max-width:1000px;margin:0 auto">
      <div class="panel"><div id="suProfil"></div></div>
      <details class="panel" style="margin-top:16px" ${offen ? "open" : ""}><summary><b>Profil im Gespräch anpassen</b>
        <span class="small muted">Claude fragt nach, was sich geändert hat, und macht daraus einen neuen Vorschlag.</span></summary>
        <div id="suIv" style="margin-top:14px"></div></details></div>`;
  } else {
    el.innerHTML = `<div class="grid2">
      <div class="panel"><h1>1. Suchinterview</h1>
        <p class="small muted" style="margin-top:-6px">Ein paar Fragen zu Zeitraum, Bereichen und Wünschen. „Auswerten“ macht daraus ein Suchprofil.
          Das Profil lässt sich jederzeit anpassen, ohne alles neu zu machen.</p>
        <div id="suIv"></div></div>
      <div class="panel"><div id="suProfil"></div></div></div>`;
  }
  suIvRendern();
  suProfilRendern();
}

// ------------------------------------------------------------------ Interview

function suEntwurf(text, sofort = false) {
  SU = {...SU, entwurf: text};
  clearTimeout(SU_TIMER);
  const speichern = () => api("/api/interviews/entwurf", {method: "PUT", body: {key: SU_ENTWURF, text}}).catch(() => {});
  if (sofort) speichern(); else SU_TIMER = setTimeout(speichern, 700);
}

function suBlase(v, i, s) {
  let h = `<div class="bub q">${esc(v.frage)}</div>`;
  if (v.uebersprungen) h += `<div class="bub a skip">übersprungen</div>`;
  else if (v.antwort) h += `<div class="bub a" data-i="${i}">${esc(v.antwort)}${s.id ? `<span class="edit" data-edit="${i}">bearbeiten</span>` : ""}</div>`;
  return h;
}

function suIvRendern(denkt = false) {
  const el = $("#suIv");
  if (!el) return;
  const s = SU.iv, beantwortet = s.verlauf.filter(v => v.antwort).length, gesperrt = denkt || s.laeuft;
  el.innerHTML = `
    <div class="row small muted" style="justify-content:space-between;margin-bottom:8px">
      <span>${beantwortet} Antworten · ${s.fertig ? "vollständig ✓" : `ca. ${s.fortschritt || 0} %`}</span>
      ${s.id ? `<button class="small ghost" id="suNeu" ${gesperrt ? "disabled" : ""}>Neu starten</button>` : ""}</div>
    <div class="bar" style="margin-bottom:14px"><div style="width:${s.fertig ? 100 : (s.fortschritt || 0)}%"></div></div>
    <div class="chat" id="suChat">${s.verlauf.map((v, i) => suBlase(v, i, s)).join("")}
      ${denkt ? '<div class="typing">Claude überlegt die nächste Frage …</div>' : ""}</div>
    ${s.fertig && !denkt ? '<div class="okmsg">Claude hat keine wichtigen Fragen mehr. Du kannst weiter antworten oder jetzt auswerten.</div>' : ""}
    <div style="margin-top:12px"><textarea id="suAntwort" data-mic placeholder="Antwort tippen oder über das Mikrofon diktieren … (⌘+Enter zum Senden)" ${gesperrt ? "disabled" : ""}></textarea></div>
    <div class="row" style="margin-top:10px">
      <button class="primary" id="suSenden" ${gesperrt ? "disabled" : ""}>Antworten</button>
      <button class="ghost" id="suSkip" ${gesperrt ? "disabled" : ""}>Überspringen</button>
      <span style="flex:1"></span>
      <button id="suAuswerten" ${gesperrt || !beantwortet || !s.id ? "disabled" : ""}>Auswerten</button>
    </div><div id="suBox">${s.laeuft && !denkt ? '<div class="progress"><div class="cur">› Auswertung läuft im Hintergrund …</div></div>' : ""}</div>`;
  mikrofone(el);
  const chat = $("#suChat", el); chat.scrollTop = chat.scrollHeight;
  const ta = $("#suAntwort", el);
  if (!denkt) { ta.value = SU.entwurf; ta.focus({preventScroll: true}); }
  ta.oninput = () => suEntwurf(ta.value);
  ta.onkeydown = e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) { e.preventDefault(); suSenden(false); } };
  $("#suSenden", el).onclick = () => suSenden(false);
  $("#suSkip", el).onclick = () => suSenden(true);
  $("#suAuswerten", el).onclick = suAuswerten;
  const nb = $("#suNeu", el);
  if (nb) nb.onclick = suNeuStarten;
  el.querySelectorAll("[data-edit]").forEach(b => b.onclick = () => suBearbeiten(+b.dataset.edit));
}

async function suSenden(ueberspringen) {
  if (MIC_AKTIV) await MIC_AKTIV();
  const antwort = $("#suAntwort").value;
  if (!ueberspringen && !antwort.trim()) return;
  const vorher = SU.iv, letzte = vorher.verlauf[vorher.verlauf.length - 1];
  const beantwortet = ueberspringen ? {...letzte, antwort: null, uebersprungen: true} : {...letzte, antwort: antwort.trim()};
  SU = {...SU, iv: {...vorher, verlauf: [...vorher.verlauf.slice(0, -1), beantwortet]}};
  suIvRendern(true);
  try {
    const {job} = await api("/api/suche/interview/antwort", {method: "POST", body: {antwort, ueberspringen}});
    const iv = await warte(job, document.createElement("div"));
    SU = {...SU, iv};
    suEntwurf("", true);
    suIvRendern();
  } catch (e) {
    // Die Antwort wird gesichert, bevor Claude gefragt wird: Stand neu laden statt sie zu verlieren
    const iv = await api("/api/suche/interview").catch(() => vorher);
    if (iv.verlauf.some(v => v.antwort === antwort.trim())) suEntwurf("", true);
    SU = {...SU, iv};
    suIvRendern();
    alertBox($("#suBox"), e.message);
  }
}

function suBearbeiten(i) {
  const bub = document.querySelector(`#suChat .bub.a[data-i="${i}"]`);
  bub.innerHTML = `<textarea data-mic style="min-height:70px;background:#fff">${esc(SU.iv.verlauf[i].antwort)}</textarea>
    <div class="row" style="margin-top:6px"><button class="small primary">Speichern</button><button class="small ghost">Abbrechen</button></div>`;
  mikrofone(bub);
  const [ok, ab] = bub.querySelectorAll("button:not(.mic):not(.miclang)");
  ab.onclick = () => suIvRendern();
  ok.onclick = async () => {
    try {
      const iv = await api("/api/suche/interview/korrektur", {method: "POST", body: {index: i, antwort: $("textarea", bub).value}});
      SU = {...SU, iv};
      suIvRendern();
    } catch (e) { alert(e.message); }
  };
}

async function suAuswerten() {
  $("#suAuswerten").disabled = true;
  const box = $("#suBox");
  try {
    const {job} = await api("/api/suche/interview/auswerten", {method: "POST"});
    await warte(job, box);
    SU = {...SU, iv: await api("/api/suche/interview"), tab: "ansicht"};
    if ($("#suBox")) $("#suBox").innerHTML = "";
    suIvRendern();
    suProfilRendern();
  } catch (e) {
    SU = {...SU, iv: await api("/api/suche/interview").catch(() => SU.iv)};
    suIvRendern();
    alertBox($("#suBox"), e.message);
  }
}

async function suNeuStarten() {
  if (!confirm("Neues Suchinterview beginnen? Das bisherige wird unter suche/_alt/ abgelegt, dein Profil bleibt.")) return;
  try {
    SU = {...SU, iv: await api("/api/suche/interview/neu", {method: "POST"})};
    suIvRendern();
    suProfilRendern();
  } catch (e) { alertBox($("#suBox"), e.message); }
}

// ------------------------------------------------------------------ Profil

function suMonat(s) {
  if (!s) return "";
  const d = new Date(s + "-01T12:00:00");
  return isNaN(d) ? s : d.toLocaleDateString("de-DE", {month: "long", year: "numeric"});
}

function suZeitraum(h) {
  const teile = [];
  if (h.start_fruehestens) teile.push("ab " + suMonat(h.start_fruehestens));
  if (h.start_spaetestens) teile.push("spätestens " + suMonat(h.start_spaetestens));
  return teile.join(", ") || "offen";
}

function suChips(liste, leer = "keine Angabe") {
  return liste.length ? liste.map(x => `<span class="chip">${esc(x)}</span>`).join(" ") : `<span class="muted">${leer}</span>`;
}

function suProfilHtml(p) {
  const h = p.hart;
  const zeilen = [
    ["Start", esc(suZeitraum(h))],
    ["Dauer", h.dauer_monate ? `${h.dauer_monate} Monate` : "offen"],
    ["Umfang", esc(SU_UMFANG[h.umfang] || h.umfang)],
    ["Art", suChips(h.arten.map(a => SU_ART[a] || a), "alle")],
    ["Orte", suChips(h.orte, "überall")],
    ["Remote", esc(SU_REMOTE[h.remote] || h.remote)],
    ["Sprachen", suChips(h.sprachen)],
    ["Ausschluss", suChips(h.ausschluss, "nichts")],
  ];
  const kats = p.kategorien.map(k => `<div class="card" style="${k.aktiv ? "" : "opacity:.55"}">
      <div class="row" style="justify-content:space-between"><b>${esc(k.name)}</b>${k.aktiv ? "" : '<span class="chip">pausiert</span>'}</div>
      ${k.beschreibung ? `<div class="small">${esc(k.beschreibung)}</div>` : ""}
      ${k.warum ? `<div class="small muted" style="margin-top:4px">${esc(k.warum)}</div>` : ""}
      <div style="margin-top:8px">${suChips(k.suchbegriffe, "keine Suchbegriffe")}</div></div>`).join("");
  return `${p.zusammenfassung ? `<p>${esc(p.zusammenfassung)}</p>` : ""}
    <div class="sec">Harte Kriterien</div>
    <table>${zeilen.map(([k, v]) => `<tr><th style="width:110px">${k}</th><td>${v}</td></tr>`).join("")}</table>
    <div class="sec">Weiche Kriterien</div>
    <div class="row" style="gap:6px">${p.weich.map(w => `<span class="chip ${SU_GEWICHT[w.gewicht] || ""}" title="Gewicht: ${esc(w.gewicht)}">${esc(w.text)}</span>`).join("") || '<span class="muted small">keine</span>'}</div>
    <div class="sec">Suchrichtungen</div>
    ${kats || '<div class="muted small">Noch keine Suchrichtungen.</div>'}`;
}

function suVorschlagHtml(iv) {
  if (!iv.vorschlag || iv.uebernommen) return "";
  const rf = (iv.rueckfragen || []).length
    ? `<div class="small" style="margin-top:10px"><b>Noch offen:</b><ul style="margin:4px 0 0 18px;padding:0">${iv.rueckfragen.map(r => `<li>${esc(r)}</li>`).join("")}</ul>
       <span class="muted">Du kannst im Gespräch weiter antworten und erneut auswerten.</span></div>` : "";
  return `<div class="card" style="border-color:var(--accent);background:#fbfefa">
      <div class="row" style="justify-content:space-between"><h2 style="margin:0">Vorschlag aus dem Interview</h2>
        <button class="primary small" id="suUebernehmen">Übernehmen</button></div>
      ${SU.profil ? '<div class="small muted">Ersetzt das bisherige Profil.</div>' : ""}
      <div style="margin-top:10px">${suProfilHtml(iv.vorschlag)}</div>${rf}</div>`;
}

function suProfilRendern() {
  const el = $("#suProfil");
  if (!el) return;
  const tabs = [["ansicht", "Ansicht"], ["yaml", "YAML bearbeiten"]];
  let inhalt;
  if (SU.tab === "yaml") {
    inhalt = `<p class="small muted">Direkt bearbeiten, z. B. Suchbegriffe ergänzen oder eine Suchrichtung (im YAML unter <code>kategorien</code>) mit <code>aktiv: false</code> pausieren.</p>
      <textarea class="code" id="suYaml" style="min-height:460px">${esc(SU.yaml || SU_VORLAGE)}</textarea>
      <div class="row" style="margin-top:10px"><button class="primary" id="suYamlSpeichern">Speichern</button></div>`;
  } else {
    inhalt = SU.profil ? suProfilHtml(SU.profil)
      : `<p class="muted">Noch kein Suchprofil. Beantworte links ein paar Fragen und klick dann auf „Auswerten“. Oder leg es unter „YAML bearbeiten“ selbst an.</p>`;
  }
  el.innerHTML = `<div class="row" style="justify-content:space-between"><h1 style="margin:0">${SU.profil ? "1. Dein Suchprofil" : "Suchprofil"}</h1>
      <span class="row">${SU.profil && SU.profil.stand ? `<span class="small muted">Stand ${esc(SU.profil.stand)}</span>` : ""}
        ${SU.profil ? suWeiter("finden", "Weiter zu Schritt 2: Stellen finden") : ""}</span></div>
    <div class="tabs" style="margin-top:12px">${tabs.map(([k, t]) => `<button data-sutab="${k}" class="${SU.tab === k ? "on" : ""}">${t}</button>`).join("")}</div>
    ${SU.fehler ? `<div class="err">${esc(SU.fehler)}</div>` : ""}
    ${SU.tab === "ansicht" ? suVorschlagHtml(SU.iv) : ""}
    ${inhalt}<div id="suPBox"></div>${SU.tab === "ansicht" ? suGeschmackHtml(SU.geschmack) : ""}
`;
  el.querySelectorAll("[data-sutab]").forEach(b => b.onclick = () => { SU = {...SU, tab: b.dataset.sutab}; suProfilRendern(); });
  const ub = $("#suUebernehmen", el);
  if (ub) ub.onclick = () => suProfilSetzen(ub, () => api("/api/suche/interview/uebernehmen", {method: "POST"}));
  suWeiterVerdrahten(el);
  const gb = $("#suGeschmack", el);
  if (gb) gb.onclick = suGeschmackNeu;
  const yb = $("#suYamlSpeichern", el);
  if (yb) yb.onclick = () => suProfilSetzen(yb, () => api("/api/suche/profil", {method: "PUT", body: {text: $("#suYaml").value}}));
}

async function suProfilSetzen(knopf, aufruf) {
  knopf.disabled = true;
  try {
    const r = await aufruf();
    SU = {...SU, ...r, tab: "ansicht"};
    if (SU.iv && SU.iv.vorschlag) SU = {...SU, iv: await api("/api/suche/interview")};
    suProfilRendern();
    $("#suPBox").innerHTML = '<div class="okmsg">Gespeichert.</div>';
  } catch (e) {
    knopf.disabled = false;
    alertBox($("#suPBox"), e.message);
  }
}

// ------------------------------------------------------------------ Geschmack (Phase 4)

function suGeschmackHtml(gs) {
  if (!gs || (!gs.geschmack && !gs.urteile)) return "";  // erst sinnvoll, sobald es Urteile gibt
  const g = gs.geschmack;
  const chips = (liste, klasse) => (liste || []).map(x => `<span class="chip ${klasse}">${esc(x)}</span>`).join(" ");
  return `<div class="sec" style="margin-top:20px">Was Claude über deine Vorlieben gelernt hat</div>
    ${g ? `<p style="margin:6px 0">${esc(g.text)}</p><div class="row" style="gap:6px">${chips(g.mag, "ok")} ${chips(g.mag_nicht, "bad")}</div>
      <div class="small muted" style="margin-top:6px">Aus ${g.urteile} Urteilen, Stand ${esc((g.stand || "").slice(0, 10))}.
        ${gs.faellig ? "Wird bei der nächsten Bewertung aufgefrischt." : ""}</div>`
      : `<p class="small muted">Noch keine Zusammenfassung. Sie entsteht automatisch, sobald du ein paar Karten gemerkt oder aussortiert hast (bisher ${gs.urteile}).</p>`}
    <button class="small ghost" id="suGeschmack" style="margin-top:8px" ${gs.urteile ? "" : "disabled"}>Jetzt neu zusammenfassen</button>
    <div id="suGBox"></div>`;
}

async function suGeschmackNeu() {
  $("#suGeschmack").disabled = true;
  try {
    const {job} = await api("/api/suche/geschmack", {method: "POST"});
    await warte(job, $("#suGBox"));
    SU = {...SU, geschmack: await api("/api/suche/geschmack")};
    suProfilRendern();
  } catch (e) { alertBox($("#suGBox"), e.message); $("#suGeschmack").disabled = false; }
}
