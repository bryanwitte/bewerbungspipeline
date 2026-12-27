// Schritt 2 „Finden“: Suchrichtung wählen und in einem Lauf suchen (ohne KI), auf Wunsch passende Firmen für
// Initiativbewerbungen per Websuche finden (aus Suchrichtung und Profil abgeleitet) und neue Treffer bewerten lassen.
// Darunter die Firmen-Merkliste, deren Karriereseiten bei jedem Suchlauf mit abgefragt werden.
// Wird wie suche.js vor dem Hauptscript geladen und nutzt dessen Helfer erst beim Aufruf.

let SUF = {kategorie: null, bewerten: true, firmen: false, laeuft: false, ergebnis: null};

// Anpassungen nur für eine Suche (Orte, Wunsch an Claude), je Suchrichtung im Browser gemerkt
function suAnpassung(kid = SUF.kategorie) {
  try { return JSON.parse(localStorage.getItem("su_anpassung") || "{}")[kid] || {orte: "", wunsch: ""}; }
  catch (e) { return {orte: "", wunsch: ""}; }
}

function suAnpassungSetzen(werte, kid = SUF.kategorie) {
  try {
    const alle = JSON.parse(localStorage.getItem("su_anpassung") || "{}");
    localStorage.setItem("su_anpassung", JSON.stringify({...alle, [kid]: {...suAnpassung(kid), ...werte}}));
  } catch (e) { /* ohne Speicher gilt die Eingabe trotzdem für diese Suche */ }
}

const suOrteListe = text => (text || "").split(/[,;]/).map(s => s.trim()).filter(Boolean);
const suAnpassungAktiv = a => Boolean(suOrteListe(a.orte).length || (a.wunsch || "").trim());

function suAnpassungHtml() {
  const a = suAnpassung(), aktiv = suAnpassungAktiv(a);
  return `<details id="sufAnp" ${aktiv ? "open" : ""} style="margin-top:12px;padding:10px 12px;border:1px solid var(--line);border-radius:8px">
      <summary><b>Anpassungen für diese Suche</b> ${aktiv ? '<span class="chip ok">aktiv</span>' : '<span class="small muted">optional</span>'}</summary>
      <label for="sufOrte">Nur diese Orte (statt der Orte aus deinem Profil, gilt nur für diese Suche)</label>
      <input type="text" id="sufOrte" placeholder="z. B. Aachen oder Aachen, Köln" value="${esc(a.orte)}">
      <label for="sufWunsch">Wunsch an Claude (gilt für die Firmensuche und die Bewertung)</label>
      <textarea id="sufWunsch" style="min-height:60px" placeholder="z. B. Bitte nur Startups mit eigener Hardware, keine Agenturen">${esc(a.wunsch)}</textarea>
      <div class="small muted" style="margin-top:6px">Orte filtern Stellen und Firmen verlässlich ohne KI. Den Wunsch berücksichtigt Claude
        beim Suchen und Bewerten mit Vorrang vor dem Profil. Dein Suchprofil bleibt unverändert.
        ${aktiv ? '<button class="linkknopf" id="sufAnpLeeren">Zurücksetzen</button>' : ""}</div></details>`;
}

const suOhneBewertung = () => SU.treffer.filter(t => !t.bewertung && t.status !== "ausgeblendet" && t.kategorien.includes(SUF.kategorie));

async function suFindenAnsicht(el) {
  const kats = SU.profil.kategorien;
  if (!kats.some(k => k.id === SUF.kategorie)) SUF = {...SUF, kategorie: (kats.find(k => k.aktiv) || kats[0])?.id || null};
  el.innerHTML = `<div class="panel" style="max-width:1000px;margin:0 auto">
    <h1>2. Finden</h1>
    <div id="sufStellenText"><p class="small muted" style="margin-top:-6px">Wähle eine Suchrichtung. „Suche starten“ durchsucht Arbeitsagentur, Arbeitnow, LinkedIn und die
      Karriereseiten deiner Firmen (kostenlos) und lässt Claude die neuen Treffer danach bewerten (≈ 8k Tokens je 25 Treffer).
      Bisherige Treffer bleiben erhalten, es kommen nur neue dazu.</p></div>
    <div id="sufWahl"></div><div id="sufBox"></div><div id="sufErgebnis"></div>
    <details style="margin-top:18px" id="sufQuellen"><summary><b>Firmen-Merkliste ansehen und selbst ergänzen</b></summary>
      <div id="sufQuellenInhalt" style="margin-top:10px"></div></details></div>`;
  suFindenZeichnen();
  $("#sufQuellen").ontoggle = () => { if ($("#sufQuellen").open && !$("#sufListe")) suQuellenZeichnen(); };
}

function suFindenZeichnen() {
  const el = $("#sufWahl");
  if (!el) return;
  const kats = SU.profil.kategorien, kat = kats.find(k => k.id === SUF.kategorie);
  const zahl = kid => SU.treffer.filter(t => t.kategorien.includes(kid)).length;
  const ohne = suOhneBewertung().length;
  el.innerHTML = `<div class="wahl" style="margin-top:12px">${kats.map(k => `<button class="${k.id === SUF.kategorie ? "on" : ""}" data-kat="${esc(k.id)}" style="${k.aktiv ? "" : "opacity:.6"}">
        <b>${esc(k.name)}</b><br><span class="small muted">${zahl(k.id)} Treffer bisher</span></button>`).join("")}</div>
    ${kat ? `<div class="small muted" style="margin-top:8px">Suchbegriffe: ${esc(kat.suchbegriffe.join(", ") || "keine")}.
      Ändern unter <a href="#suche/profil">Schritt 1</a> (YAML).</div>` : ""}
    <label class="small" style="margin:14px 0 0;display:flex;gap:6px;align-items:center;color:var(--ink)">
      <input type="checkbox" id="sufBew" ${SUF.bewerten ? "checked" : ""}> neue Treffer gleich bewerten lassen ${suKosten("bewerten")}</label>
    <label class="small" style="margin:10px 0 0;display:flex;gap:8px;align-items:flex-start;color:var(--ink);padding:10px 12px;border:1px dashed var(--line);border-radius:8px">
      <input type="checkbox" id="sufFirmen" ${SUF.firmen ? "checked" : ""} style="margin-top:3px">
      <span><b>Auch Firmen für Initiativbewerbungen suchen</b> ${suKosten("entdecken")}<br>
        <span class="muted">Claude sucht per Websuche Firmen, die zu dieser Suchrichtung und deinem Profil passen, mit Steckbrief.
        Sie kommen als Initiativ-Karten in Schritt 3 und auf die Merkliste, damit auch ihre offenen Stellen mitkommen.
        ${(SU.firmen || []).length ? `Auf der Merkliste: ${SU.firmen.length} Firmen.` : ""}</span></span></label>
    ${suAnpassungHtml()}
    <div class="row" style="margin-top:14px"><button class="primary" id="sufGo" ${SUF.laeuft || !kat ? "disabled" : ""}>Suche starten</button>
      ${suAnpassungAktiv(suAnpassung()) ? `<span class="small muted">mit Anpassungen${suOrteListe(suAnpassung().orte).length ? `: nur ${esc(suOrteListe(suAnpassung().orte).join(", "))}` : ""}</span>` : ""}</div>
    ${ohne && !SUF.laeuft ? `<div class="small" style="margin-top:10px">${ohne} Treffer dieser Suchrichtung sind noch nicht bewertet.
      <button class="small ghost" id="sufNachholen">Jetzt bewerten</button> ${suKosten("bewerten")}</div>` : ""}
    ${suLaufHtml(SU.laeufe.find(l => l.kategorie === SUF.kategorie), SU.gruende)}`;
  el.querySelectorAll("[data-kat]").forEach(b => b.onclick = () => { SUF = {...SUF, kategorie: b.dataset.kat, ergebnis: null}; suFindenZeichnen(); $("#sufErgebnis").innerHTML = ""; });
  $("#sufBew").onchange = e => { SUF = {...SUF, bewerten: e.target.checked}; };
  $("#sufFirmen").onchange = e => { SUF = {...SUF, firmen: e.target.checked}; };
  $("#sufOrte").oninput = e => suAnpassungSetzen({orte: e.target.value});
  $("#sufWunsch").oninput = e => suAnpassungSetzen({wunsch: e.target.value});
  $("#sufOrte").onchange = $("#sufWunsch").onchange = () => suFindenZeichnen();  // Hinweis am Knopf aktualisieren
  const leeren = $("#sufAnpLeeren");
  if (leeren) leeren.onclick = () => { suAnpassungSetzen({orte: "", wunsch: ""}); suFindenZeichnen(); };
  $("#sufGo").onclick = () => {
    const a = suAnpassung();
    suFindenStarten("/api/suche/finden", {kategorie: SUF.kategorie, bewerten: SUF.bewerten, firmen: SUF.firmen,
      orte: suOrteListe(a.orte), wunsch: (a.wunsch || "").trim()});
  };
  const nach = $("#sufNachholen");
  if (nach) nach.onclick = () => suFindenStarten("/api/suche/bewerten", {kategorie: SUF.kategorie, wunsch: (suAnpassung().wunsch || "").trim()});
}

function suLaufHtml(lauf, gruende) {
  if (!lauf) return '<p class="small muted" style="margin-top:14px">Für diese Suchrichtung gab es noch keinen Suchlauf.</p>';
  const raus = Object.entries(lauf.gefiltert).sort((a, b) => b[1] - a[1]).map(([g, n]) => `${esc(gruende[g] || g)} ${n}`).join(" · ");
  const fehler = Object.entries(lauf.quellen).filter(([, q]) => q.fehler)
    .map(([k, q]) => `<div>${esc(SU_QUELLE[k] || k)}: ${esc(q.fehler)}</div>`).join("");
  const quellen = Object.entries(lauf.quellen).map(([k, q]) => `${esc(SU_QUELLE[k] || k)} ${q.roh}`).join(" · ");
  return `<details class="small" style="margin-top:14px;padding:10px 12px;border-radius:8px;background:var(--bg)">
      <summary>Letzter Suchlauf ${esc(suDatum(lauf.zeit))} ${esc((lauf.zeit || "").slice(11, 16))}: ${lauf.behalten} passend, ${lauf.neu} neu
        ${fehler ? '<span style="color:var(--warn)">(eine Quelle hatte Probleme)</span>' : ""}</summary>
      <div class="muted" style="margin-top:6px">${lauf.roh} Anzeigen geprüft. Quellen: ${quellen}</div>
      ${raus ? `<div class="muted">Aussortiert: ${raus}</div>` : ""}
      ${fehler ? `<div style="color:var(--warn);margin-top:4px">${fehler}</div>` : ""}</details>`;
}

function suFindenErgebnisHtml(r) {
  if (!r) return "";
  const lauf = r.lauf, b = r.bewertung || (r.bewertet !== undefined ? r : null), f = r.firmen;
  const teile = [lauf?.orte ? `Nur ${lauf.orte.join(", ")}` : "",
    f ? `${f.neu_firmen} neue Firmen für Initiativbewerbungen${f.namen?.length ? ` (${f.namen.join(", ")})` : ""}` : "",
    f?.aussortiert_ort ? `${f.aussortiert_ort} Firmen außerhalb der Orte aussortiert` : "",
    lauf ? `${lauf.neu} neue Stellen` : "", b ? `${b.bewertet} bewertet` : "",
    b && b.offen ? `${b.offen} noch ohne Bewertung (nochmal „Jetzt bewerten“)` : ""].filter(Boolean);
  return `<div class="okmsg">${esc(teile.join(", "))}.</div>
    ${r.firmen_fehler ? `<div class="err">Firmensuche hat nicht geklappt: ${esc(r.firmen_fehler)}</div>` : ""}
    ${r.bewertung_fehler ? `<div class="err">Bewerten hat nicht geklappt: ${esc(r.bewertung_fehler)}</div>` : ""}
    ${suZuSichten().length ? `<div style="margin-top:12px">${suWeiter("sichten", `Weiter zu Schritt 3: ${suZuSichten().length} Stellen sichten`)}</div>` : ""}`;
}

async function suFindenStarten(pfad, body) {
  SUF = {...SUF, laeuft: true};
  suFindenZeichnen();
  const box = $("#sufBox");
  let r = null;
  try {
    const {job} = await api(pfad, {method: "POST", body});
    r = await warte(job, box);
    if (box.isConnected) box.innerHTML = "";
  } catch (e) { if (box.isConnected) alertBox(box, e.message); }
  SUF = {...SUF, laeuft: false};
  await suDatenLaden().catch(() => {});
  suSchrittleiste("finden");
  suFindenZeichnen();
  const erg = $("#sufErgebnis");
  if (erg && r) { erg.innerHTML = suFindenErgebnisHtml(r); suWeiterVerdrahten(erg); }
  if ($("#sufListe")) suFirmenLaden();
}

// ------------------------------------------------------------------ Quellen: Merkliste und Entdecken

function suQuellenZeichnen() {
  const el = $("#sufQuellenInhalt");
  el.innerHTML = `<p class="small muted">Firmen auf dieser Liste werden bei jedem Suchlauf direkt abgefragt. Erkannt werden
      Greenhouse, Lever, Ashby und Personio, außerdem Getro-Jobboards von VCs (z. B. jobs.earlybird.com, liefert die Stellen
      aller Portfoliofirmen). Firmen mit anderem System bleiben auf der Liste, werden aber nicht abgefragt.</p>
    <div class="row" style="flex-wrap:nowrap;margin-top:12px"><input type="text" id="sufName" placeholder="Firma" style="max-width:220px">
      <input type="url" id="sufUrl" placeholder="https://… (Karriere- oder Jobseite)" style="flex:1"><button id="sufPlus">Selbst hinzufügen</button></div>
    <div id="sufFBox"></div><div id="sufListe"><div class="small muted">lädt …</div></div>`;
  $("#sufPlus").onclick = suFirmaHinzufuegen;
  $("#sufUrl").onkeydown = e => { if (e.key === "Enter") suFirmaHinzufuegen(); };
  suFirmenLaden();
}

async function suFirmenLaden() {
  let liste;
  try { liste = await api("/api/suche/firmen"); } catch (e) { alertBox($("#sufFBox"), e.message); return; }
  const el = $("#sufListe");
  if (!el) return;
  if (liste.length !== (SU.firmen || []).length) { SU = {...SU, firmen: liste}; suFindenZeichnen(); }
  el.innerHTML = liste.length ? `<table style="margin-top:14px"><tr><th>Firma (${liste.length})</th><th>System</th><th>Karriereseite</th><th></th></tr>
    ${liste.map(f => `<tr><td><b>${esc(f.name)}</b>${f.quelle === "entdeckt" ? ' <span class="chip">entdeckt</span>' : ""}
        ${f.warum ? `<div class="small muted" style="max-width:420px">${esc(f.warum)}</div>` : ""}</td>
      <td>${f.ats ? `<span class="chip ${f.hinweis ? "mid" : "ok"}" title="${esc(f.hinweis)}">${esc(SU_ATS[f.ats] || f.ats)}${f.hinweis ? " (geraten)" : ""}</span>`
        : `<span class="chip mid" title="${esc(f.hinweis)}">wird nicht abgefragt</span>`}</td>
      <td class="small"><a href="${esc(f.karriere_url)}" target="_blank" rel="noopener">${esc(f.karriere_url.replace(/^https?:\/\//, "").slice(0, 48))}</a></td>
      <td><button class="x" data-weg="${esc(f.id)}" title="Entfernen">×</button></td></tr>`).join("")}</table>`
    : `<div class="empty" style="margin-top:14px">Noch keine Firmen auf der Merkliste.</div>`;
  el.querySelectorAll("[data-weg]").forEach(b => b.onclick = async () => {
    try { await api("/api/suche/firmen/" + encodeURIComponent(b.dataset.weg), {method: "DELETE"}); await suFirmenLaden(); }
    catch (e) { alertBox($("#sufFBox"), e.message); }
  });
}

async function suFirmaHinzufuegen() {
  const knopf = $("#sufPlus");
  knopf.disabled = true;
  try {
    const f = await api("/api/suche/firmen", {method: "POST", body: {name: $("#sufName").value, url: $("#sufUrl").value}});
    $("#sufName").value = ""; $("#sufUrl").value = "";
    $("#sufFBox").innerHTML = f.hinweis ? `<div class="err" style="background:var(--warn-soft);color:var(--warn)">${esc(f.hinweis)}</div>`
      : `<div class="okmsg">${esc(f.name)} hinzugefügt (${esc(SU_ATS[f.ats] || f.ats)}). Beim nächsten „Stellen finden“ ist sie dabei.</div>`;
    await suFirmenLaden();
  } catch (e) { alertBox($("#sufFBox"), e.message); }
  knopf.disabled = false;
}
