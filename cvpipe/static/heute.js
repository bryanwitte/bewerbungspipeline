// Reiter „Heute“: Ablauf je Firma. Oben „Alles vorbereiten“ (die KI erledigt Recherche, Entwürfe, Bewerbungen),
// darunter je Firma die Handgriffe für heute (prüfen, abschicken, als erledigt markieren), dann was wartet.
// Abgeschickt wird nur von Hand. Daten: /api/ablauf (Regeln in cvpipe/ablauf.py), Kontakte aus /api/suche/kontakte.

let HE = {daten: null, kontakte: {}};
const HE_WEG = {parallel: "parallel", kontakt_zuerst: "Kontakt zuerst", initiativ: "initiativ"};

async function viewHeute() {
  app.innerHTML = '<div class="panel empty">Heute wird geladen …</div>';
  await heLaden();
}

async function heLaden() {
  try {
    const [daten, ko] = await Promise.all([api("/api/ablauf"), api("/api/suche/kontakte")]);
    HE = {daten, kontakte: Object.fromEntries(ko.firmen.map(f => [f.id, f]))};
  } catch (e) { app.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  heZeichnen();
}

function heKontakt(fid, kid) {
  return (HE.kontakte[fid]?.kontakte || []).find(k => k.id === kid) || null;
}

/** Vorschau eines Mail-Entwurfs, damit man vor dem Öffnen sieht, was rausgeht. */
function heMailVorschau(m) {
  if (!m?.text) return "";
  return `<details style="margin-top:4px"><summary class="small">Entwurf ansehen (${m.woerter || ""} Wörter)</summary>
    <div class="small" style="white-space:pre-wrap;background:var(--bg);border-radius:8px;padding:8px 10px;margin-top:4px"><b>${esc(m.betreff)}</b>\n\n${esc(m.text)}</div></details>`;
}

function heSchrittHtml(f, s) {
  const k = s.kontakt ? heKontakt(f.id, s.kontakt) : null;
  const knopf = (attr, text, art = "small") => `<button class="${art}" ${attr}>${text}</button>`;
  const kontakte = knopf(`data-he-kontakte`, "Kontakte öffnen", "linkknopf");
  const extra = {
    nachfassen_schicken: `${knopf(`data-he-mail="nachfassen" data-kid="${esc(s.kontakt)}"`, "In Apple Mail öffnen", "small primary")}
      ${knopf(`data-he-status="geschrieben" data-kid="${esc(s.kontakt)}"`, "Erledigt: nachgefasst")}${heMailVorschau(k?.kaltmail?.nachfassen)}`,
    linkedin_vernetzen: `<span class="small">${esc(k?.nachrichten?.notiz || "")}</span>
      ${knopf(`data-he-linkedin data-kid="${esc(s.kontakt)}"`, "Notiz kopieren und LinkedIn öffnen", "small primary")}
      ${knopf(`data-he-status="angefragt" data-kid="${esc(s.kontakt)}"`, "Anfrage gesendet")}`,
    linkedin_nachfassen: `<span class="small">${esc(k?.nachrichten?.nachfassen || k?.nachrichten?.nachricht || "")}</span>
      ${knopf(`data-he-linkedin="nachfassen" data-kid="${esc(s.kontakt)}"`, "Nachricht kopieren und LinkedIn öffnen", "small primary")}
      ${knopf(`data-he-status="geschrieben" data-kid="${esc(s.kontakt)}"`, "Erledigt: nachgefasst")}`,
    adresse_fehlt: kontakte, kein_aufhaenger: kontakte,
    bewerbung_abschicken: `<a class="small" href="#b/${encodeURIComponent(s.bewerbung)}">Bewerbung öffnen</a>
      ${s.formular ? `<a class="small" href="${esc(s.formular)}" rel="noreferrer">Formular öffnen</a>` : ""}
      ${s.mail ? '<span class="small muted">Mail-Entwurf in der Bewerbung</span>' : ""}
      ${knopf(`data-he-bew="${esc(s.bewerbung)}"`, "Erledigt: abgeschickt")}`,
    antwort: `${s.kontakt ? kontakte : ""} ${s.bewerbung ? `<a class="small" href="#b/${encodeURIComponent(s.bewerbung)}">Bewerbung öffnen</a>` : ""}`,
  }[s.art] || "";
  return `<div class="naechster" style="flex-wrap:wrap"><span class="was">${s.auto ? '<span class="chip">automatisch</span> ' : ""}${esc(s.text)}</span>${extra}</div>`;
}

function heFirmaHtml(f) {
  const weg = `<select data-he-weg style="width:auto;padding:3px 6px;font-size:12px">${Object.entries(HE.daten.wege).map(([w, t]) =>
    `<option value="${w}" ${f.weg === w ? "selected" : ""} title="${esc(t)}">${HE_WEG[w]}</option>`).join("")}</select>`;
  const auto = f.schritte.some(s => s.auto);
  return `<div class="card" data-fid="${esc(f.id)}">
    <div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><b>${esc(f.name)}</b> ${weg} <span class="small muted">${esc(f.weg_grund || "")}</span>
        ${f.bewerbung_id ? `<div class="small"><a href="#b/${encodeURIComponent(f.bewerbung_id)}">zur Bewerbung</a></div>` : ""}
        ${f.fehler ? `<div class="small" style="color:var(--bad)">Fehler beim letzten Vorbereiten: ${esc(f.fehler)}</div>` : ""}</div>
      <div class="row" style="gap:6px">${auto ? `<button class="small" data-he-vorbereiten>Vorbereiten</button>` : ""}
        ${f.beendet ? `<button class="linkknopf" data-he-fortsetzen>Fortsetzen</button>`
          : `<button class="linkknopf" data-he-beenden style="color:var(--muted)">Beenden</button>`}</div></div>
    ${f.schritte.map(s => heSchrittHtml(f, s)).join("")}
    ${!f.schritte.length && f.hinweis ? `<div class="small muted" style="margin-top:6px">${esc(f.hinweis)}</div>` : ""}
    <div data-he-box></div></div>`;
}

function heAbschnitt(titel, firmen, offen = true, leer = "") {
  if (!firmen.length && !leer) return "";
  return `<details class="panel" ${offen ? "open" : ""} style="margin-top:12px"><summary><h2 style="display:inline;margin:0">${titel}</h2>
      <span class="small muted">${firmen.length}</span></summary>
    ${firmen.map(heFirmaHtml).join("") || `<p class="small muted">${leer}</p>`}</details>`;
}

function heZeichnen() {
  const d = HE.daten, f = d.firmen;
  const hand = f.filter(x => x.zustand === "aktiv" && x.schritte.some(s => !s.auto));
  const auto = f.filter(x => x.zustand === "aktiv" && x.schritte.length && x.schritte.every(s => s.auto));
  const wartet = f.filter(x => x.zustand === "aktiv" && !x.schritte.length);
  const pausiert = f.filter(x => x.zustand === "pausiert"), rest = f.filter(x => ["fertig", "gesperrt"].includes(x.zustand));
  app.innerHTML = `<div style="max-width:980px;margin:0 auto">
    <div class="panel"><div class="row" style="justify-content:space-between">
        <h1 style="margin:0">Heute</h1>
        <span class="row" style="gap:6px"><button class="primary" id="heAlles" ${d.vorbereitbar ? "" : "disabled"}>Alles vorbereiten</button>
          <span class="kosten">${d.vorbereitbar} Firmen, je Firma ≈ 65k Tokens, mit Bewerbung ≈ 165k</span></span></div>
      <p class="small muted">Je Firma führt der Ablauf durch LinkedIn-Anfrage und Bewerbung. Kleinere Firmen: beides am selben Tag.
        Scale-ups und Konzerne: erst die LinkedIn-Anfrage, nach ${d.fristen.kontakt_zuerst_tage} Tagen trotzdem bewerben. Initiativ: erst
        LinkedIn-Anfrage und nach Annahme einmal nachfassen, nach ${d.fristen.initiativ_tage} Tagen ohne Antwort die Initiativbewerbung. Personen
        nacheinander, höchstens ${d.fristen.max_kontakte} je Firma.
        „Alles vorbereiten“ erledigt Recherche, Entwürfe und Bewerbungen. Abschicken machst du, danach „Erledigt“.
        Neue Firmen kommen über die Warteschlange oder „Ablauf starten“ bei gemerkten Stellen.</p>
      <div id="heBox"></div></div>
    ${heAbschnitt("Jetzt dran", hand, true, f.length ? "Gerade nichts von Hand zu tun." : "Noch keine Firma im Ablauf.")}
    ${heAbschnitt("Zum Vorbereiten", auto)}
    ${heAbschnitt("Wartet", wartet.sort((a, b) => (a.frist || "9999").localeCompare(b.frist || "9999")))}
    ${heAbschnitt("Pausiert wegen Antwort", pausiert)}
    ${heAbschnitt("Fertig oder gesperrt", rest, false)}
    <details class="panel" style="margin-top:12px"><summary><h2 style="display:inline;margin:0">Nicht kontaktieren</h2>
      <span class="small muted">${d.gesperrt.length}</span></summary>
      <p class="small muted">Firmen, die weder Anfrage noch Ablauf bekommen, z. B. dein aktueller Arbeitgeber.</p>
      ${d.gesperrt.map(g => `<div class="row small" style="gap:8px"><b>${esc(g.name)}</b><span class="muted">${esc(g.grund)}</span>
        <button class="linkknopf" data-entsperren="${esc(g.name)}">entfernen</button></div>`).join("")}
      <div class="row" style="flex-wrap:nowrap;gap:6px;margin-top:8px"><input id="heSperrName" placeholder="Firma">
        <input id="heSperrGrund" placeholder="Grund (optional)"><button class="small" id="heSperren">Sperren</button></div>
      <div id="heSperrBox"></div></details></div>`;
  heVerdrahten();
}

async function heJob(url, body, box, knopf) {
  if (knopf) knopf.disabled = true;
  try {
    const {job} = await api(url, {method: "POST", body});
    await warte(job, box);
    await heLaden();
  } catch (e) { alertBox(box, e.message); if (knopf) knopf.disabled = false; }
}

function heVerdrahten() {
  $("#heAlles").onclick = () => heJob("/api/ablauf/vorbereiten", {firma: ""}, $("#heBox"), $("#heAlles"));
  $("#heSperren").onclick = async () => {
    try { await api("/api/ablauf/sperren", {method: "POST", body: {name: $("#heSperrName").value, grund: $("#heSperrGrund").value}}); heLaden(); }
    catch (e) { alertBox($("#heSperrBox"), e.message); }
  };
  app.querySelectorAll("[data-entsperren]").forEach(b => b.onclick = async () => {
    await api("/api/ablauf/entsperren", {method: "POST", body: {name: b.dataset.entsperren}}); heLaden();
  });
  app.querySelectorAll(".card[data-fid]").forEach(karte => {
    const fid = karte.dataset.fid, f = HE.daten.firmen.find(x => x.id === fid), box = $("[data-he-box]", karte);
    const fehler = e => alertBox(box, e.message);
    const v = $("[data-he-vorbereiten]", karte);
    if (v) v.onclick = () => heJob("/api/ablauf/vorbereiten", {firma: fid}, box, v);
    $("[data-he-weg]", karte).onchange = e => api("/api/ablauf/weg", {method: "PUT", body: {firma: fid, weg: e.target.value}}).then(heLaden, fehler);
    const ende = $("[data-he-beenden]", karte);
    if (ende) ende.onclick = () => {
      const grund = prompt(`Ablauf für ${f.name} beenden? Grund (optional):`, "");
      if (grund !== null) api("/api/ablauf/beenden", {method: "POST", body: {firma: fid, grund}}).then(heLaden, fehler);
    };
    const weiter = $("[data-he-fortsetzen]", karte);
    if (weiter) weiter.onclick = () => api("/api/ablauf/fortsetzen", {method: "POST", body: {firma: fid}}).then(heLaden, fehler);
    karte.querySelectorAll("[data-he-kontakte]").forEach(b => b.onclick = () => suKontakteOeffnen(f.name, f.treffer_id || null));
    karte.querySelectorAll("[data-he-linkedin]").forEach(b => b.onclick = () => {
      const k = heKontakt(fid, b.dataset.kid);
      const n = k?.nachrichten;
      const text = b.dataset.heLinkedin === "nachfassen" ? n?.nachfassen || n?.nachricht : n?.notiz;
      if (text) suKopierenUndOeffnen(text, k.linkedin_url || k.linkedin_suche, b);
    });
    karte.querySelectorAll("[data-he-mail]").forEach(b => b.onclick = () =>
      api("/api/suche/kontakte/kaltmail/oeffnen", {method: "POST", body: {firma: fid, kontakt: b.dataset.kid, welche: b.dataset.heMail}})
        .then(() => { b.textContent = "✓ in Apple Mail geöffnet"; }, fehler));
    karte.querySelectorAll("[data-he-status]").forEach(b => b.onclick = () =>
      api("/api/suche/kontakte/status", {method: "PUT", body: {firma: fid, kontakt: b.dataset.kid, status: b.dataset.heStatus}}).then(heLaden, fehler));
    karte.querySelectorAll("[data-he-bew]").forEach(b => b.onclick = () =>
      api(`/api/bewerbungen/${encodeURIComponent(b.dataset.heBew)}/status`, {method: "PUT", body: {status: "abgeschickt", notiz: "über Heute"}}).then(heLaden, fehler));
  });
}

/** „Ablauf starten“ bei einer gemerkten Stelle (suche_sichten.js). */
async function heStarten(firma, trefferId, box) {
  try {
    await api("/api/ablauf/start", {method: "POST", body: {firma, treffer_id: trefferId}});
    location.hash = "#heute";
  } catch (e) { alertBox(box, e.message); }
}
