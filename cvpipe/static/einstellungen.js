// Einstellungsfenster (Zahnrad oben rechts): Ansicht, ausgewählte Werte aus config.yaml und die Regeln.
// Ansichtsoptionen liegen nur im Browser (localStorage), alles andere in config.yaml bzw. daten/regeln*.md.

let EINST = {tab: "allgemein", rart: "cv"};

function ansicht(schluessel, standard) {
  try { return localStorage.getItem(schluessel) || standard; } catch (e) { return standard; }
}
function ansichtSetzen(schluessel, wert) {
  try { localStorage.setItem(schluessel, wert); } catch (e) {}
}

function einstellungenOeffnen(tab) {
  if (tab) EINST.tab = tab;
  document.querySelectorAll(".overlay.einst").forEach(o => o.remove());
  const ov = document.createElement("div");
  ov.className = "overlay einst";
  ov.innerHTML = `<div class="panel modal" style="width:min(920px,100%)">
    <div class="row" style="justify-content:space-between"><h2 style="margin:0">Einstellungen</h2><button class="x" data-zu style="font-size:22px">×</button></div>
    <div class="tabs" style="margin-top:10px">${[["allgemein", "Allgemein"], ["regeln", "Regeln"]].map(([k, l]) =>
      `<button data-et="${k}" class="${EINST.tab === k ? "on" : ""}">${l}</button>`).join("")}</div>
    <div id="einstInhalt"></div></div>`;
  document.body.appendChild(ov);
  const zu = () => { ov.remove(); document.removeEventListener("keydown", esc_); if (location.hash === "#regeln") history.replaceState(null, "", "#liste"); };
  const esc_ = e => { if (e.key === "Escape") zu(); };
  document.addEventListener("keydown", esc_);
  ov.querySelectorAll("[data-zu]").forEach(b => b.onclick = zu);
  ov.addEventListener("mousedown", e => { if (e.target === ov) zu(); });
  ov.querySelectorAll("[data-et]").forEach(b => b.onclick = () => einstellungenOeffnen(b.dataset.et));
  (EINST.tab === "regeln" ? einstRegeln : einstAllgemein)($("#einstInhalt", ov));
}

async function einstAllgemein(el) {
  const sichten = ansicht("sichtenAnsicht", "liste");
  el.innerHTML = `<h3>Ansicht</h3>
    <div class="einstzeile"><span>Stellensuche, Schritt 3 „Sichten“</span>
      <div class="wahl"><button data-sa="liste" class="${sichten === "liste" ? "on" : ""}">Liste</button><button data-sa="karten" class="${sichten === "karten" ? "on" : ""}">Karten</button></div></div>
    <h3 style="margin-top:20px">Bewerbungen</h3><div id="einstCfg" class="small muted">lädt …</div><div id="einstBox"></div>`;
  el.querySelectorAll("[data-sa]").forEach(b => b.onclick = () => {
    ansichtSetzen("sichtenAnsicht", b.dataset.sa);
    el.querySelectorAll("[data-sa]").forEach(x => x.classList.toggle("on", x === b));
    if (location.hash.startsWith("#suche") && typeof suSichtenZeichnen === "function") suSichtenZeichnen();
  });
  let liste;
  try { liste = await api("/api/einstellungen"); } catch (e) { return alertBox($("#einstBox"), e.message); }
  const feld = e => e.art === "bool"
    ? `<label class="schalter"><input type="checkbox" data-cfg="${esc(e.pfad)}" ${e.wert ? "checked" : ""}><span></span></label>`
    : `<select data-cfg="${esc(e.pfad)}" style="width:auto;padding:6px 10px">${e.art.map(v => `<option value="${esc(v)}" ${v === e.wert ? "selected" : ""}>${esc(String(v))}</option>`).join("")}</select>`;
  $("#einstCfg").outerHTML = liste.map(e => `<div class="einstzeile"><span>${esc(e.titel)}</span>${feld(e)}</div>`).join("") +
    '<p class="small muted" style="margin-top:10px">Wird sofort in <code>config.yaml</code> gespeichert und gilt für neue Versionen. Weitere Einstellungen (Modelle, Dateinamen, Suche) stehen direkt in der Datei.</p>';
  el.querySelectorAll("[data-cfg]").forEach(f => f.onchange = async () => {
    const e = liste.find(x => x.pfad === f.dataset.cfg);
    let wert = f.type === "checkbox" ? f.checked : f.value;
    if (Array.isArray(e.art) && typeof e.art[0] === "number") wert = Number(wert);
    try { await api("/api/einstellungen", {method: "PUT", body: {werte: {[e.pfad]: wert}}}); $("#einstBox").innerHTML = '<div class="okmsg">Gespeichert.</div>'; }
    catch (err) { alertBox($("#einstBox"), err.message); }
  });
}

async function einstRegeln(el) {
  el.innerHTML = '<div class="small muted">lädt …</div>';
  let text;
  try { ({text} = await api("/api/regeln?art=" + EINST.rart)); } catch (e) { return alertBox(el, e.message); }
  el.innerHTML = `<div class="wahl" style="margin-bottom:10px"><button data-r="cv" class="${EINST.rart === "cv" ? "on" : ""}">Lebenslauf</button>
      <button data-r="anschreiben" class="${EINST.rart === "anschreiben" ? "on" : ""}">Anschreiben &amp; E-Mail</button></div>
    <p class="muted small" style="margin-top:0">Gelten für jede Bewerbung. Änderungswünsche in einer Bewerbung gelten nur für diese; was immer gelten soll, steht hier.
      Neue Regeln aus deinen Anmerkungen landen automatisch unter „Gelernte Regeln“.</p>
    <textarea class="code" id="einstR" style="min-height:420px;white-space:pre-wrap">${esc(text)}</textarea>
    <div class="row" style="margin-top:10px"><button class="primary" id="einstSv">Speichern</button></div><div id="einstRBox"></div>`;
  el.querySelectorAll("[data-r]").forEach(b => b.onclick = () => { EINST.rart = b.dataset.r; einstRegeln(el); });
  $("#einstSv").onclick = async () => {
    try { await api("/api/regeln?art=" + EINST.rart, {method: "PUT", body: {text: $("#einstR").value}}); $("#einstRBox").innerHTML = '<div class="okmsg">Gespeichert.</div>'; }
    catch (e) { alertBox($("#einstRBox"), e.message); }
  };
}
