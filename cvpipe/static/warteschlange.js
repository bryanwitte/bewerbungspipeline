// Warteschlange für Stellenlinks (Reiter „Bewerbungen“): Links einfügen, nacheinander abarbeiten lassen.
// Passende fertige Lebensläufe werden übernommen, sonst neu erstellt. Abgeschickt wird nichts.

let WS = {offen: false, daten: null, anschreiben: "auto"};
const WS_STATUS = {wartet: ["wartet", ""], laeuft: ["läuft", "mid"], fertig: ["fertig", "ok"], fehler: ["Fehler", "bad"]};

async function wsLaden() {
  try { WS.daten = await api("/api/warteschlange"); } catch (e) { WS.daten = {eintraege: [], laeuft: false}; }
  const offen = WS.daten.eintraege.filter(e => e.status === "wartet").length;
  const knopf = $("#wsKnopf");
  if (knopf) knopf.textContent = `Warteschlange${offen ? ` (${offen})` : ""}`;
  if (offen || WS.daten.laeuft) WS.offen = true;
  wsZeichnen();
}

function wsKurz(url) {
  try { const u = new URL(url); return (u.hostname.replace(/^www\./, "") + u.pathname).replace(/\/$/, "").slice(0, 70); } catch (e) { return url.slice(0, 70); }
}

function wsZeichnen() {
  const el = $("#wsPanel");
  if (!el) return;
  el.classList.toggle("hidden", !WS.offen);
  if (!WS.offen || !WS.daten) return;
  const ein = [...WS.daten.eintraege].reverse(), offen = ein.filter(e => e.status === "wartet").length;
  el.innerHTML = `<div class="card" style="margin-top:14px">
    <div class="row" style="justify-content:space-between"><h3 style="margin:0">Warteschlange</h3>
      <span class="small muted">Links aus einem Chat mit Claude landen über <code>warteschlange.txt</code> im Projektordner automatisch hier.</span></div>
    <textarea id="wsText" placeholder="Links zu Stellenanzeigen, einer pro Zeile (optional dahinter # Notiz). Initiativ: „initiativ: Firma https://website # verfügbar ab Februar 2027 für 6 Monate“" style="min-height:80px;margin-top:10px"></textarea>
    <div class="row" style="margin-top:8px">
      <button class="ghost small" id="wsDazu">Hinzufügen</button>
      <span style="flex:1" id="wsInfo" class="small muted"></span>
      <label class="small muted" style="margin:0">Anschreiben</label>
      <select id="wsAn" style="width:auto;padding:5px 8px">${[["auto", "nur wenn verlangt"], ["immer", "immer"], ["nie", "nie"]].map(([v, l]) =>
        `<option value="${v}" ${WS.anschreiben === v ? "selected" : ""}>${l}</option>`).join("")}</select>
      <button class="primary small" id="wsStart" ${!offen || WS.daten.laeuft ? "disabled" : ""}>${WS.daten.laeuft ? "läuft …" : `Abarbeiten (${offen})`}</button></div>
    <p class="small muted" style="margin:6px 0 0">Je Link: Anzeige analysieren, passenden fertigen Lebenslauf übernehmen (günstiger Abgleich) oder neu erstellen.
      Doppelte Links und Stellen, auf die du dich schon beworben hast, werden übersprungen. Initiativ-Zeilen bekommen Steckbrief, Ansprechpartner, Anschreiben und einen Mail-Entwurf mit Mappe (oder den Link zum Bewerbungsformular der Firma). Abgeschickt wird nichts.</p>
    <div id="wsBox"></div>
    ${ein.length ? `<table style="margin-top:10px">${ein.map(e => `<tr>
        <td style="width:70px"><span class="chip ${WS_STATUS[e.status]?.[1] || ""}">${WS_STATUS[e.status]?.[0] || e.status}</span></td>
        <td>${e.bewerbung ? `<a href="#b/${encodeURIComponent(e.bewerbung)}">${esc(e.firma || "")} · ${esc(e.rolle || "")}</a>` : `${e.art === "initiativ" ? `<span class="small muted">initiativ · </span>${esc(e.firma || "")} <a class="small" href="${esc(e.url)}" target="_blank" rel="noopener">${esc(wsKurz(e.url))}</a>` : `<a href="${esc(e.url)}" target="_blank" rel="noopener">${esc(wsKurz(e.url))}</a>`}`}
          ${e.notiz ? `<span class="small muted"> · ${esc(e.notiz)}</span>` : ""}
          ${e.cv_von ? `<div class="small muted">Lebenslauf übernommen von ${esc(e.cv_von.split("_").slice(2, 3).join(" ").replace(/-/g, " "))}</div>` : e.status === "fertig" && e.bewerbung ? '<div class="small muted">Lebenslauf neu erstellt</div>' : ""}
          ${e.status === "fertig" && !e.bewerbung ? '<div class="small"><a href="#heute">Im Reiter Heute</a></div>' : ""}
          ${e.fehler ? `<div class="small" style="color:var(--bad)">${esc(e.fehler)}</div>` : ""}
          ${e.hinweis ? `<div class="small" style="color:var(--warn)">${esc(e.hinweis)}</div>` : ""}</td>
        <td style="width:110px;text-align:right;white-space:nowrap">${e.status === "fehler" ? `<button class="small ghost" data-wserneut="${esc(e.id)}">Nochmal</button>` : ""}
          ${e.status !== "laeuft" ? `<button class="x" data-wsweg="${esc(e.id)}" title="Entfernen" style="background:none;color:var(--muted)">×</button>` : ""}</td></tr>`).join("")}</table>` : ""}</div>`;
  $("#wsAn").onchange = e => { WS.anschreiben = e.target.value; };
  $("#wsDazu").onclick = async () => {
    const text = $("#wsText").value;
    if (!text.trim()) return;
    try {
      const r = await api("/api/warteschlange", {method: "POST", body: {text}});
      await wsLaden();
      $("#wsInfo").textContent = `${r.neu} neu${r.doppelt.length ? `, ${r.doppelt.length} schon vorhanden` : ""}.`;
    } catch (e) { alertBox($("#wsBox"), e.message); }
  };
  $("#wsStart").onclick = async () => {
    const box = $("#wsBox");
    try {
      const {job} = await api("/api/warteschlange/start", {method: "POST", body: {anschreiben: WS.anschreiben}});
      WS.daten.laeuft = true; $("#wsStart").disabled = true; $("#wsStart").textContent = "läuft …";
      const r = await warte(job, box);
      BLISTE = await api("/api/bewerbungen"); listeZeichnen();
      await wsLaden();
      if (r && r.angehalten) alertBox($("#wsBox"), `Angehalten: ${r.angehalten} ${r.fertig} Bewerbungen angelegt, die übrigen Links warten.`);
    } catch (e) { alertBox(box, e.message); wsLaden(); }
  };
  el.querySelectorAll("[data-wsweg]").forEach(b => b.onclick = async () => { await api("/api/warteschlange/" + b.dataset.wsweg, {method: "DELETE"}); wsLaden(); });
  el.querySelectorAll("[data-wserneut]").forEach(b => b.onclick = async () => { await api(`/api/warteschlange/${b.dataset.wserneut}/erneut`, {method: "POST"}); wsLaden(); });
}
