// Stellensuche Phase 5: Kontakte je Firma, E-Mail über Hunter, Nachrichtenentwürfe, Status und Nachfassen.
// Wird wie suche.js vor dem Hauptscript geladen und nutzt dessen Helfer erst beim Aufruf.

const SUK_STATUS = {vorgeschlagen: "vorgeschlagen", angefragt: "Vernetzung angefragt", vernetzt: "vernetzt", gemailt: "Kaltmail geschickt",
  geschrieben: "nachgefasst", geantwortet: "hat geantwortet", gespraech: "Gespräch", abgelegt: "abgelegt"};
const SUK_EMAIL = {oeffentlich: "öffentlich", muster: "nach Muster vermutet", dienst: "Hunter", dienst_geprueft: "Hunter, geprüft"};
let SUK = {firma: null, daten: null, hunter: null};

async function suKontakteAnsicht(el) {
  el.innerHTML = `<div class="grid2" style="grid-template-columns:minmax(0,320px) minmax(0,1fr)">
    <div class="panel"><h1>5. Kontakte</h1>
      <p class="small muted">Ansprechpartner je Firma aus öffentlichen Quellen (Websuche, ≈ 35k Tokens je Firma). Am besten über
        „Kontakte finden“ bei einer gemerkten Stelle in Schritt 4 starten, oder hier eine Firma eintippen:</p>
      <div class="row" style="flex-wrap:nowrap"><input type="text" id="sukNeu" placeholder="Firma"><button id="sukNeuGo">Suchen</button></div>
      <div id="sukListe" style="margin-top:12px"></div><div id="sukHunter" style="margin-top:16px"></div></div>
    <div class="panel"><div id="sukBox"></div><div id="sukFirma"><p class="muted">Links eine Firma wählen.</p></div></div></div>`;
  $("#sukNeuGo").onclick = () => suRecherche($("#sukNeu").value);
  $("#sukNeu").onkeydown = e => { if (e.key === "Enter") suRecherche($("#sukNeu").value); };
  await suKontakteLaden();
  suHunterZeichnen();
}

async function suKontakteLaden() {
  try { SUK = {...SUK, daten: await api("/api/suche/kontakte")}; } catch (e) { alertBox($("#sukBox"), e.message); return; }
  const firmen = SUK.daten.firmen;
  if (!firmen.some(f => f.id === SUK.firma)) SUK = {...SUK, firma: firmen[0]?.id || null};
  suKontaktListe();
  suFirmaZeichnen();
}

function suKontaktListe() {
  const el = $("#sukListe");
  if (!el) return;
  el.innerHTML = SUK.daten.firmen.map(f => {
    const offen = f.kontakte.filter(k => k.nachfassen).length;
    const aktiv = f.kontakte.filter(k => !["vorgeschlagen", "abgelegt"].includes(k.status)).length;
    return `<div class="item ${f.id === SUK.firma ? "on" : ""}" data-fid="${esc(f.id)}" style="cursor:pointer;padding:8px 10px;border-radius:8px;${f.id === SUK.firma ? "background:var(--bg)" : ""}">
      <b>${esc(f.name)}</b> <span class="muted small">${f.kontakte.length} Kontakte${aktiv ? `, ${aktiv} aktiv` : ""}</span>
      ${offen ? `<span class="chip mid">${offen}× nachfassen</span>` : ""}</div>`;
  }).join("") || '<div class="small muted">Noch keine Kontakte recherchiert.</div>';
  el.querySelectorAll("[data-fid]").forEach(d => d.onclick = () => { SUK = {...SUK, firma: d.dataset.fid}; suKontaktListe(); suFirmaZeichnen(); });
}

async function suHunterZeichnen() {
  const el = $("#sukHunter");
  if (!el) return;
  let h;
  try { h = await api("/api/suche/hunter"); } catch (e) { h = {schluessel: false}; }
  SUK = {...SUK, hunter: h};
  const stand = h.schluessel ? (h.fehler ? `<span style="color:var(--bad)">${esc(h.fehler)}</span>`
    : `${esc(h.plan || "Hunter")}: ${h.verbraucht ?? "?"} von ${h.verfuegbar ?? "?"} Credits verbraucht`) : "Kein Schlüssel hinterlegt.";
  el.innerHTML = `<div class="sec">E-Mail-Dienst (Hunter.io)</div><div class="small muted">${stand}</div>
    <details style="margin-top:6px"><summary class="small">Schlüssel ${h.schluessel ? "ändern" : "eintragen"}</summary>
      <p class="small muted">Kostenloses Konto bei hunter.io, Schlüssel unter API. Wird nur lokal in suche/schluessel.yaml gespeichert.</p>
      <div class="row" style="flex-wrap:nowrap"><input type="password" id="sukKey" autocomplete="off" placeholder="API-Schlüssel"><button class="small" id="sukKeyGo">Speichern</button></div>
      <div id="sukKeyBox"></div></details>`;
  $("#sukKeyGo").onclick = async () => {
    try { await api("/api/suche/hunter", {method: "PUT", body: {schluessel: $("#sukKey").value}}); suHunterZeichnen(); }
    catch (e) { alertBox($("#sukKeyBox"), e.message); }
  };
}

function suKopierKnopf(text, label = "Kopieren") {
  return `<button class="small ghost" data-kopie="${esc(text)}">${label}</button>`;
}

const SUK_PRIO = {1: "zuerst anschreiben", 2: "danach", 3: "Reserve"};
const SUK_EBENE = {fuehrung: "Führung", leitung: "Leitung", teamlead: "Teamlead", mitarbeiter: "im Team", werkstudent: "Werkstudent/Praktikum"};
const SUK_CHANCE = {hoch: "antwortet wahrscheinlich", mittel: "", niedrig: "antwortet eher selten"};

function suMusterText(f) {  // „{first}.{last}“ → „vorname.nachname@firma.de“
  if (!f.muster) return "";
  return f.muster.replace("{first}", "vorname").replace("{last}", "nachname").replace("{f}", "v").replace("{l}", "n") + "@" + (f.domain || "…");
}

function suNachrichtenHtml(k) {
  const n = k.nachrichten;
  if (!n) return "";
  const mailto = k.email ? `<a class="small" href="mailto:${encodeURIComponent(k.email)}?subject=${encodeURIComponent(n.email_betreff)}&body=${encodeURIComponent(n.email_text)}">Im Mailprogramm öffnen</a>` : "";
  const block = (titel, text, extra = "") => `<div style="margin-top:10px"><div class="row" style="justify-content:space-between">
      <span class="small"><b>${titel}</b> ${extra}</span>${suKopierKnopf(text)}</div>
      <div class="small" style="white-space:pre-wrap;background:var(--bg);border-radius:8px;padding:8px 10px;margin-top:4px">${esc(text)}</div></div>`;
  const max = SU.notizMax || 300, nachfassen = n.nachfassen || n.nachricht || "";
  return `${block("Nachricht zur Vernetzungsanfrage", n.notiz, `<span class="${n.notiz.length > max ? "" : "muted"}" style="${n.notiz.length > max ? "color:var(--bad)" : ""}">${n.notiz.length}/${max} Zeichen</span>`)}
    ${nachfassen ? block("Nachfassen nach etwa einer Woche", nachfassen) : ""}
    ${n.email_text ? block("E-Mail", `${n.email_betreff}\n\n${n.email_text}`, mailto) : ""}
    <div class="small muted" style="margin-top:4px">${esc(n.sprache.toUpperCase())}, ${n.anrede === "sie" ? "Sie" : "du"}, entworfen ${esc(suDatum(n.zeit))}</div>`;
}

// Was ist für diesen Kontakt als Nächstes zu tun? Eine Zeile mit genau den passenden Knöpfen.
function suNaechsterHtml(f, k) {
  const n = k.nachrichten, s = k.status;
  const setze = (status, text) => `<button class="small" data-setze="${status}">${text}</button>`;
  const bew = f.treffer_ids?.length ? `<button class="linkknopf" data-bewkontakt>Bewerbung mit diesem Kontakt</button>${suKosten("bewerbung")}` : "";
  const zeile = (was, knoepfe) => `<div class="naechster"><span class="was">Nächster Schritt: ${was}</span>${knoepfe}</div>`;
  if (s === "abgelegt") return "";
  if ((s === "vorgeschlagen" && (!n?.notiz || n.notiz.length > 300)) ||
      (s === "vernetzt" && k.nachfassen && !(n?.nachfassen || n?.nachricht)))
    return zeile("Nachrichten entwerfen", `<button class="small primary" data-entwurf>Nachrichten entwerfen</button>${suKosten("nachricht")}`);
  if (s === "vorgeschlagen")
    return zeile("vernetzen mit Nachricht", `<button class="small primary" data-akt="notiz">Nachricht kopieren und LinkedIn öffnen</button>
      ${setze("angefragt", "Erledigt: Vernetzung angefragt")}
      ${k.email && n?.email_text ? `<button class="linkknopf" data-akt="mail">Lieber per E-Mail</button>` : ""}`);
  if (s === "angefragt")
    return zeile(k.nachfassen ? "seit einer Woche keine Reaktion. Per E-Mail versuchen oder abwarten"
      : "warten, bis die Anfrage angenommen ist", `${setze("vernetzt", "Ist vernetzt")} ${setze("geantwortet", "Hat geantwortet")}
      ${k.email && n?.email_text ? `<button class="linkknopf" data-akt="mail">Per E-Mail schreiben</button>` : ""}`);
  if (s === "vernetzt" || s === "geschrieben")
    return zeile(k.nachfassen ? "seit einer Woche keine Antwort. Kurz nachfassen" : "auf Antwort warten",
      `${setze("geantwortet", "Hat geantwortet")}
      ${k.nachfassen && n ? `<button class="small" data-akt="nachfassen">Nachfassen kopieren und LinkedIn öffnen</button>
        ${setze("geschrieben", "Erledigt: nachgefasst")}` : ""}`);
  if (s === "gemailt")
    return zeile(k.nachfassen ? "seit einer Woche keine Antwort. Kurz nachfassen oder auf LinkedIn vernetzen" : "auf Antwort warten",
      `${setze("geantwortet", "Hat geantwortet")} ${k.nachfassen ? setze("geschrieben", "Erledigt: nachgefasst") : ""}`);
  if (s === "geantwortet") return zeile("Gespräch vereinbaren oder bewerben", `${setze("gespraech", "Gespräch vereinbart")} ${bew}`);
  if (s === "gespraech") return zeile("bewerben, mit diesem Kontakt als Empfehlung", bew || "keine gemerkte Stelle");
  return "";
}

function suKontaktKarte(f, k) {
  const links = [k.linkedin_url ? `<a href="${esc(k.linkedin_url)}" rel="noreferrer">LinkedIn-Profil</a>` : "",
    `<a href="${esc(k.linkedin_suche)}" rel="noreferrer">Auf LinkedIn suchen</a>`,
    k.quelle_url ? `<a href="${esc(k.quelle_url)}" rel="noreferrer">Quelle</a>` : ""].filter(Boolean).join(" · ");
  const email = k.email ? `${esc(k.email)} <span class="chip ${k.email_quelle === "dienst_geprueft" ? "ok" : k.email_quelle === "muster" ? "mid" : ""}">${esc(SUK_EMAIL[k.email_quelle] || k.email_quelle)}</span>
      ${k.email_status && k.email_status !== "valid" ? `<span class="chip bad">${esc(k.email_status)}</span>` : ""} ${suKopierKnopf(k.email)}` : '<span class="muted">keine Adresse</span>';
  const hunter = SUK.daten.hunter && f.domain;
  return `<div class="card" data-kid="${esc(k.id)}" style="${k.status === "abgelegt" ? "opacity:.6" : ""}">
    <div class="row" style="justify-content:space-between;align-items:flex-start">
      <div><b>${esc(k.name)}</b> <span class="chip ${k.prioritaet === 1 ? "ok" : ""}">${SUK_PRIO[k.prioritaet] || ""}</span>
        ${k.ebene ? `<span class="chip ${k.ebene === "fuehrung" ? "mid" : ""}">${esc(SUK_EBENE[k.ebene] || k.ebene)}</span>` : ""}
        ${SUK_CHANCE[k.antwortchance] ? `<span class="small muted">${SUK_CHANCE[k.antwortchance]}</span>` : ""}
        ${k.nachfassen ? '<span class="chip mid">nachfassen</span>' : ""}<div class="small">${esc(k.rolle)}</div></div>
      <label class="small" style="margin:0;display:flex;gap:6px;align-items:center">Stand
        <select data-status style="width:auto;padding:5px 8px">${Object.entries(SUK_STATUS).map(([s, t]) =>
          `<option value="${s}" ${k.status === s ? "selected" : ""}>${t}</option>`).join("")}</select></label></div>
    <div class="small" style="margin-top:6px">${esc(k.warum)}</div>
    ${k.kann_empfehlen ? `<div class="small" style="color:var(--accent-ink)">Kann helfen: ${esc(k.kann_empfehlen)}</div>` : ""}
    ${k.aufhaenger ? `<div class="small muted">Aufhänger: ${esc(k.aufhaenger)}</div>` : ""}
    ${suNaechsterHtml(f, k)}
    ${k.status === "abgelegt" ? "" : suKaltmailHtml(f, k)}
    <div data-kbox></div>
    <details style="margin-top:10px"><summary class="small">Entwürfe, Links, E-Mail und eigene Notiz</summary>
      <div class="small" style="margin-top:8px">${links}</div>
      <div class="small" style="margin-top:6px">E-Mail: ${email}
        ${hunter ? `<button class="small ghost" data-mail="suchen" title="Kostet 1 Hunter-Credit">Über Hunter suchen</button>` : ""}
        ${hunter && k.email && k.email_quelle !== "dienst_geprueft" ? `<button class="small ghost" data-mail="pruefen" title="Kostet 1 Hunter-Credit">Prüfen</button>` : ""}</div>
      <textarea data-notiz placeholder="Eigene Notiz, z. B. was besprochen wurde" style="min-height:44px;margin-top:8px">${esc(k.notiz || "")}</textarea>
      ${suNachrichtenHtml(k)}
      ${k.nachrichten ? `<div class="row" style="margin-top:8px"><button class="linkknopf" data-entwurf>Entwürfe neu schreiben lassen</button>${suKosten("nachricht")}</div>` : ""}
    </details></div>`;
}

function suFirmaStellen(f) {  // gemerkte Stellen dieser Firma, sonst die Stelle, von der aus recherchiert wurde
  const gemerkt = SU.treffer.filter(t => suSlug(t.firma) === f.id && t.status === "gemerkt");
  return gemerkt.length ? gemerkt.slice(0, 3) : SU.treffer.filter(t => t.id === (f.treffer_ids || [])[0]);
}

function suFirmaZeichnen() {
  const el = $("#sukFirma");
  const f = SUK.daten?.firmen.find(x => x.id === SUK.firma);
  if (!el || !f) return;
  const stellen = suFirmaStellen(f);
  el.innerHTML = `<div class="row" style="justify-content:space-between"><h1 style="margin:0">${esc(f.name)}</h1>
      <span class="row" style="gap:4px"><button class="small ghost" id="sukNochmal">Erneut recherchieren</button>${suKosten("kontakte")}</span></div>
    ${suFirmaHtml(f.name, false)}
    ${stellen.length ? `<div class="small" style="margin-top:6px">Es geht um: ${stellen.map(t => `<a href="${esc(t.url)}" rel="noreferrer">${esc(suIstFirma(t) ? "Initiativbewerbung" : t.titel)}</a>
      ${t.bewertung ? `<span class="muted">(${t.bewertung.passung})</span>` : ""}`).join(" · ")}</div>` : ""}
    <div class="small muted" style="margin-top:4px">${f.domain ? `E-Mail-Domain ${esc(f.domain)}` : "E-Mail-Domain unbekannt"}${f.muster ? `, Adressen meist wie ${esc(suMusterText(f))}` : ""} · recherchiert ${esc(suDatum(f.recherche))}</div>
    ${f.hinweise ? `<p class="small">${esc(f.hinweise)}</p>` : ""}
    <div class="small" style="margin:8px 0">Selbst auf LinkedIn suchen: ${f.linkedin_suchen.map(s => `<a href="${esc(s.url)}" rel="noreferrer">${esc(s.titel.split(": ").pop())}</a>`).join(" · ")}</div>
    <p class="small muted">Beim Vernetzen die persönliche Notiz einfügen. Nach dem Senden mit „Zurück“ wieder hierher wechseln und den Versand bestätigen.</p>
    ${f.kontakte.map(k => suKontaktKarte(f, k)).join("") || '<p class="muted">Keine Kontakte gefunden.</p>'}`;
  $("#sukNochmal").onclick = () => { if (confirm(`Ansprechpartner bei ${f.name} neu recherchieren? Websuche, ${SU_KOSTEN.kontakte}.`)) suRecherche(f.name); };
  el.querySelectorAll("[data-kopie]").forEach(b => b.onclick = async () => { await navigator.clipboard.writeText(b.dataset.kopie); b.textContent = "✓ kopiert"; });
  el.querySelectorAll(".card[data-kid]").forEach(karte => suKarteVerdrahten(f, karte));
}

async function suKopierenUndOeffnen(text, url, knopf) {
  try { await navigator.clipboard.writeText(text || ""); } catch (e) { knopf.textContent = "Bitte Notiz manuell kopieren"; return; }
  location.assign(url);
  knopf.textContent = "✓ kopiert, LinkedIn geöffnet";
}

function suKarteVerdrahten(f, karte) {
  const kid = karte.dataset.kid, body = {firma: f.id, kontakt: kid}, box = $("[data-kbox]", karte);
  const k = f.kontakte.find(x => x.id === kid);
  const ersetzen = neu => {
    SUK = {...SUK, daten: {...SUK.daten, firmen: SUK.daten.firmen.map(x => x.id !== f.id ? x
      : {...x, kontakte: x.kontakte.map(y => y.id === kid ? {...y, ...neu, nachfassen: false} : y)})}};
    suFirmaZeichnen(); suKontaktListe();
    SU = {...SU, kontakte: SUK.daten.firmen};
    suSchrittleiste("kontakte");
  };
  const status = async neu => {
    try { ersetzen(await api("/api/suche/kontakte/status", {method: "PUT", body: {...body, status: neu}})); }
    catch (err) { alertBox(box, err.message); }
  };
  $("[data-status]", karte).onchange = e => status(e.target.value);
  karte.querySelectorAll("[data-setze]").forEach(b => b.onclick = () => status(b.dataset.setze));
  karte.querySelectorAll("[data-akt]").forEach(b => b.onclick = () => {
    const ziel = k.linkedin_url || k.linkedin_suche, n = k.nachrichten || {};
    if (b.dataset.akt === "notiz") return suKopierenUndOeffnen(n.notiz, ziel, b);
    if (b.dataset.akt === "nachfassen") return suKopierenUndOeffnen(n.nachfassen || n.nachricht, ziel, b);
    location.href = `mailto:${encodeURIComponent(k.email)}?subject=${encodeURIComponent(n.email_betreff || "")}&body=${encodeURIComponent(n.email_text || "")}`;
  });
  $("[data-notiz]", karte).onchange = async e => {
    try { await api("/api/suche/kontakte/notiz", {method: "PUT", body: {...body, notiz: e.target.value}}); }
    catch (err) { alertBox(box, err.message); }
  };
  karte.querySelectorAll("[data-mail]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { ersetzen(await api("/api/suche/kontakte/email", {method: "POST", body: {...body, aktion: b.dataset.mail}})); suHunterZeichnen(); }
    catch (err) { alertBox(box, err.message); b.disabled = false; }
  });
  karte.querySelectorAll("[data-entwurf]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try {
      const {job} = await api("/api/suche/kontakte/nachrichten", {method: "POST", body});
      ersetzen(await warte(job, box));
    } catch (err) { alertBox(box, err.message); b.disabled = false; }
  });
  suKaltmailVerdrahten(f, karte, k, box, ersetzen);
  karte.querySelectorAll("[data-bewkontakt]").forEach(bk => bk.onclick = async () => {
    const stelle = suFirmaStellen(f)[0];
    if (!stelle) return alertBox(box, "Für diese Firma ist keine gemerkte Stelle da.");
    if (!confirm(`${suIstFirma(stelle) ? "Initiativbewerbung" : `Bewerbung für „${stelle.titel}“`} erstellen, mit ${k.name} als Kontakt? ${SU_KOSTEN.bewerbung}.`)) return;
    bk.disabled = true;
    try {
      const {job} = await api("/api/suche/treffer/bewerbung", {method: "POST", body: {id: stelle.id, ...body}});
      location.hash = "#b/" + encodeURIComponent(await warte(job, box));
    } catch (err) { alertBox(box, err.message); bk.disabled = false; }
  });
}

async function suRecherche(firma, trefferId = null) {
  firma = (firma || "").trim();
  if (!firma) return;
  const box = $("#sukBox");
  try {
    const {job} = await api("/api/suche/kontakte/recherche", {method: "POST", body: {firma, treffer_id: trefferId}});
    const f = await warte(job, box);
    box.innerHTML = "";
    SUK = {...SUK, firma: f.id};
    await suKontakteLaden();
    SU = {...SU, kontakte: SUK.daten.firmen};
    suSchrittleiste("kontakte");
  } catch (e) { if (box.isConnected) alertBox(box, e.message); }
}

async function suKontakteStart(el) {
  const start = SUK.start;
  SUK = {...SUK, start: null};
  await suKontakteAnsicht(el);
  if (!start) return;
  const vorhanden = SUK.daten?.firmen.find(f => f.name.toLowerCase() === start.firma.toLowerCase());
  if (vorhanden) { SUK = {...SUK, firma: vorhanden.id}; suKontaktListe(); suFirmaZeichnen(); return; }
  if (confirm(`Ansprechpartner bei ${start.firma} recherchieren? Websuche, ${SU_KOSTEN.kontakte}.`)) suRecherche(start.firma, start.trefferId);
}

function suKontakteOeffnen(firma, trefferId = null) {
  SUK = {...SUK, start: {firma, trefferId}};
  location.hash = "#suche/kontakte";
}

// ------------------------------------------------------------------ Reiter „Stellensuche“ in der Bewerbungsansicht

async function suBewerbungTab(el, bid) {
  el.innerHTML = '<div class="small muted">lädt …</div>';
  let r;
  try {
    [r] = await Promise.all([api("/api/suche/bewerbung/" + encodeURIComponent(bid)), SU.treffer.length ? null : suDatenLaden().catch(() => {})]);
  } catch (e) { alertBox(el, e.message); return; }
  if (!el.isConnected) return;
  const k = r.kontakte, st = r.status_text || {};
  const stellen = r.stellen.map(t => `<div class="small" style="margin:4px 0">${suPassung(t)} <a href="${esc(t.url)}" rel="noreferrer">${esc(t.typ === "firma" ? "Initiativbewerbung" : t.titel)}</a>
      ${t.bewertung?.begruendung ? `<div class="muted">${esc(t.bewertung.begruendung)}</div>` : ""}</div>`).join("");
  const profil = r.firmenprofil;
  const kontakte = k ? k.kontakte.map(x => {
    const letzte = (x.verlauf || []).slice(-1)[0] || {};
    return `<div class="card" style="padding:10px 12px">
      <div class="row" style="justify-content:space-between"><b>${esc(x.name)}</b><span class="chip ${["geantwortet", "gespraech"].includes(x.status) ? "ok" : ""}">${esc(st[x.status] || x.status)}</span></div>
      <div class="small">${esc(x.rolle)} · seit ${esc(suDatum(letzte.zeit))}${letzte.notiz ? ` · ${esc(letzte.notiz)}` : ""}</div>
      ${x.notiz ? `<div class="small muted" style="margin-top:4px">Notiz: ${esc(x.notiz)}</div>` : ""}
      ${x.nachrichten ? `<details style="margin-top:6px"><summary class="small">Entwürfe</summary>${suNachrichtenHtml(x)}</details>` : ""}</div>`;
  }).join("") : "";
  el.innerHTML = `<h3>${esc(r.firma)}</h3>
    ${profil ? suFirmaHtml(r.firma) : '<div class="small muted">Kein Firmenprofil vorhanden.</div>'}
    <h3 style="margin-top:16px">Aus der Stellensuche</h3>
    ${stellen || '<div class="small muted">Diese Bewerbung ist nicht über die Stellensuche entstanden.</div>'}
    <h3 style="margin-top:16px">Kontakte</h3>
    ${kontakte || '<div class="small muted">Noch keine Kontakte zu dieser Firma.</div>'}
    <div class="small muted" style="margin-top:8px">Kontaktschritte stehen auch im Reiter „Verlauf“; der Status der Bewerbung bleibt deiner.</div>
    <button class="small" id="sukZurSuche" style="margin-top:10px">${k ? "Kontakte in der Stellensuche öffnen" : "Kontakte finden"}</button>`;
  el.querySelectorAll("[data-kopie]").forEach(b => b.onclick = async () => { await navigator.clipboard.writeText(b.dataset.kopie); b.textContent = "✓ kopiert"; });
  $("#sukZurSuche").onclick = () => suKontakteOeffnen(r.firma, r.stellen[0]?.id || null);
}
