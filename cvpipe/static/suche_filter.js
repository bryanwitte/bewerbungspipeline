// Filter und Sortierung für Schritt 3 „Sichten“ und Schritt 4 „Gemerkt“. Beide teilen sich die Auswahl.
// Wird wie suche.js vor dem Hauptscript geladen und nutzt dessen Helfer erst beim Aufruf.

const SU_SORTIERUNG = {passung: "Beste Passung", neu: "Neueste zuerst", firma: "Firma A bis Z", ort: "Standort A bis Z"};
let SUL = {orte: [], sortierung: "passung"};
try {
  const gespeichert = JSON.parse(localStorage.getItem("su_filter") || "{}");
  SUL = {orte: Array.isArray(gespeichert.orte) ? gespeichert.orte : [],
         sortierung: SU_SORTIERUNG[gespeichert.sortierung] ? gespeichert.sortierung : "passung"};
} catch (e) {}

function suFilterSetzen(werte) {
  SUL = {...SUL, ...werte};
  try { localStorage.setItem("su_filter", JSON.stringify(SUL)); } catch (e) {}
}

function suStandorte(t) {
  const orte = (SU.standorte || {})[t.ort || ""] || (t.ort ? [t.ort] : []);
  return t.remote === true && !orte.includes("Remote") ? [...orte, "Remote"] : orte;
}

function suFiltern(liste) {
  return SUL.orte.length ? liste.filter(t => suStandorte(t).some(o => SUL.orte.includes(o))) : liste;
}

function suSortieren(liste) {
  const passung = t => t.bewertung ? t.bewertung.passung : -1;
  const text = (a, b) => (a || "").localeCompare(b || "", "de");
  const regeln = {
    passung: (a, b) => passung(b) - passung(a) || text(b.veroeffentlicht, a.veroeffentlicht),
    neu: (a, b) => text(b.veroeffentlicht, a.veroeffentlicht) || passung(b) - passung(a),
    firma: (a, b) => text(a.firma, b.firma) || passung(b) - passung(a),
    ort: (a, b) => text(suStandorte(a)[0], suStandorte(b)[0]) || passung(b) - passung(a),
  };
  return [...liste].sort(regeln[SUL.sortierung] || regeln.passung);
}

// liste: alle Treffer der Ansicht vor dem Standortfilter (für die Anzahl je Standort)
function suFilterHtml(liste) {
  const anzahl = {};
  liste.forEach(t => suStandorte(t).forEach(o => { anzahl[o] = (anzahl[o] || 0) + 1; }));
  SUL.orte.forEach(o => { anzahl[o] = anzahl[o] || 0; });  // Gewähltes bleibt sichtbar, auch ohne Treffer
  const orte = Object.keys(anzahl).sort((a, b) => anzahl[b] - anzahl[a] || a.localeCompare(b, "de"));
  const sichtbar = suFiltern(liste).length;
  return `<div class="row" style="gap:6px;margin:0 0 14px;align-items:center">
      <span class="small muted">Standort:</span>
      ${orte.map(o => `<button class="chip ${SUL.orte.includes(o) ? "ok" : ""}" style="cursor:pointer${SUL.orte.includes(o) ? "" : ";color:var(--ink)"}" data-ort="${esc(o)}" aria-pressed="${SUL.orte.includes(o)}">${esc(o)} ${anzahl[o]}</button>`).join("")}
      ${SUL.orte.length ? `<button class="linkknopf" data-ort-weg>Filter aufheben</button><span class="small muted">${sichtbar} von ${liste.length}</span>` : ""}
      <span style="flex:1"></span>
      <label class="small muted row" style="gap:6px;margin:0;align-items:center">Sortieren:
        <select data-sortierung style="width:auto;padding:4px 8px">${Object.entries(SU_SORTIERUNG).map(([k, v]) => `<option value="${k}" ${SUL.sortierung === k ? "selected" : ""}>${v}</option>`).join("")}</select></label>
    </div>`;
}

function suFilterVerdrahten(el, neu) {
  el.querySelectorAll("[data-ort]").forEach(b => b.onclick = () => {
    const o = b.dataset.ort;
    suFilterSetzen({orte: SUL.orte.includes(o) ? SUL.orte.filter(x => x !== o) : [...SUL.orte, o]});
    neu();
  });
  el.querySelectorAll("[data-ort-weg]").forEach(b => b.onclick = () => { suFilterSetzen({orte: []}); neu(); });
  const sortierung = $("[data-sortierung]", el);
  if (sortierung) sortierung.onchange = e => { suFilterSetzen({sortierung: e.target.value}); neu(); };
}
