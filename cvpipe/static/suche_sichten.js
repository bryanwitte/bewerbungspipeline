// Schritt 3 „Sichten“: eine Stelle nach der anderen, beste zuerst. Merken (→), Top für sehr Interessantes (↑),
// Passt nicht (←) blendet aus, Später (↓) schiebt nach hinten.
// Schritt 4 „Gemerkt“: je gemerkter Stelle Kontakte suchen oder die Bewerbung erstellen.
// Wird wie suche.js vor dem Hauptscript geladen und nutzt dessen Helfer erst beim Aufruf.

let SUS = {kategorie: "alle", uebersprungen: [], letzte: null};

function suOffene() {
  return suZuSichten().filter(t => SUS.kategorie === "alle" || t.kategorien.includes(SUS.kategorie));
}

function suStapel() {
  const liste = suSortieren(suFiltern(suOffene()));
  const vorne = liste.filter(t => !SUS.uebersprungen.includes(t.id));
  const hinten = SUS.uebersprungen.map(id => liste.find(t => t.id === id)).filter(Boolean);
  return [...vorne, ...hinten];
}

function suTrefferErsetzen(neu) {
  SU = {...SU, treffer: SU.treffer.map(t => t.id === neu.id ? neu : t)};
}

async function suUrteilSetzen(t, urteil, grund = "") {
  const neu = await api("/api/suche/treffer/urteil", {method: "PUT", body: {id: t.id, urteil, grund}});
  suTrefferErsetzen(neu);
  return neu;
}

// ------------------------------------------------------------------ Sichten

function suSichtenAnsicht(el) {
  el.innerHTML = `<div class="panel" style="max-width:820px;margin:0 auto"><div id="susKopf"></div><div id="susFilter"></div><div id="susLetzte"></div>
    <div id="susKarte"></div><div id="susBox"></div></div>`;
  suSichtenZeichnen();
}

function suKarteHtml(t) {
  const b = t.bewertung || {}, firma = suIstFirma(t);
  const eck = (firma ? [t.ort, SU_TYP[b.firmentyp] || ""]
    : [t.firma, t.ort + (t.remote ? " (remote möglich)" : ""), SU_ART[t.art] || "", SU_TYP[b.firmentyp] || "",
       t.veroeffentlicht ? "vom " + suDatum(t.veroeffentlicht) : ""]).filter(Boolean).map(esc).join(" · ");
  return `<div class="card" style="padding:18px">
      <div class="row" style="justify-content:space-between;align-items:flex-start;flex-wrap:nowrap">
        <div>${firma ? '<span class="chip ok">Initiativ</span> ' : ""}<span style="font-size:18px;font-weight:700" data-titel>${esc(suTitel(t))}</span>
          <div class="small" style="margin-top:4px">${eck}</div></div>
        ${suPassung(t, true)}</div>
      ${b.begruendung ? `<p style="margin:12px 0 6px">${esc(b.begruendung)}</p>` : '<p class="small muted">Noch nicht bewertet. Bewerten in Schritt 2.</p>'}
      ${b.bereich ? `<span class="chip">${esc(b.bereich)}</span>` : ""} ${b.zeitraum === "passt_nicht" ? '<span class="chip bad">Zeitraum passt nicht</span>' : ""}
      ${suFirmaHtml(t.firma)}
      ${!firma && t.kurztext ? `<details style="margin-top:10px"><summary class="small">Auszug aus der Anzeige</summary><p class="small muted">${esc(t.kurztext)}</p></details>` : ""}
      <div class="small" style="margin-top:10px">${firma ? "Website" : "Anzeige"} öffnen: ${t.quellen.map(q => `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(firma ? (q.url || "").replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "") : SU_QUELLE[q.quelle] || q.quelle)}</a>`).join(" · ")}</div>
    </div>
    <div class="row" style="justify-content:center;gap:12px;margin-top:14px">
      <button class="ghost nein" id="susNein" style="min-width:140px">← Passt nicht</button>
      <button class="ghost" id="susSpaeter">↓ Später</button>
      <button class="primary" id="susJa" style="min-width:140px">Merken →</button>
      <button class="top" id="susTop" style="min-width:150px" title="Sehr interessant: wird gemerkt, steht in Schritt 4 oben und zählt beim Lernen stärker">↑ Top, sehr interessant</button></div>`;
}

function suSichtenZeichnen() {
  const kopf = $("#susKopf");
  if (!kopf) return;
  const stapel = suStapel(), kats = SU.profil.kategorien, fsuchen = SU.profil.firmensuchen || [];
  const ohne = suZuSichten().filter(t => !t.bewertung).length;
  const ohneInfo = new Set(suZuSichten().filter(t => !suFirmenprofil(t.firma)).map(t => suFirmaKey(t.firma))).size;
  kopf.innerHTML = `<div class="row" style="justify-content:space-between"><h1 style="margin:0">3. Sichten</h1>
      <select id="susKat" style="width:auto;padding:6px 10px"><option value="alle">Alle Suchrichtungen</option>
        ${kats.map(k => `<option value="${esc(k.id)}" ${SUS.kategorie === k.id ? "selected" : ""}>${esc(k.name)}</option>`).join("")}
        ${fsuchen.map(f => `<option value="${esc(f.id)}" ${SUS.kategorie === f.id ? "selected" : ""}>Initiativ: ${esc(f.name)}</option>`).join("")}</select></div>
    <p class="small muted" style="margin:6px 0 12px">${suListenModus() ? "Merken legt die Stelle in Schritt 4, Top markiert sie als besonders interessant, Passt nicht blendet sie aus. Ein Klick auf den Titel zeigt Details. Mehrere auf einmal: Häkchen setzen."
      : "Merken (→) legt die Karte in Schritt 4, Top (↑) markiert sie als besonders interessant, Passt nicht (←) blendet sie aus."}
      Claude lernt daraus für die nächsten Bewertungen. ${stapel.length ? `Noch ${stapel.length} offen.` : ""}
      ${ohne ? `${ohne} davon sind noch nicht bewertet.` : ""}</p>
    ${ohneInfo ? `<div class="small row" style="margin:-4px 0 12px;gap:6px">Zu ${ohneInfo} Firmen fehlen noch Infos.
      <button class="linkknopf" id="susInfos">Firmeninfos ergänzen</button>${suKosten("firmeninfo")}</div>` : ""}`;
  $("#susKat").onchange = e => { SUS = {...SUS, kategorie: e.target.value}; suSichtenZeichnen(); };
  const filter = $("#susFilter"), offene = suOffene();
  filter.innerHTML = offene.length ? suFilterHtml(offene) : "";
  suFilterVerdrahten(filter, suSichtenZeichnen);
  const infos = $("#susInfos");
  if (infos) infos.onclick = () => suFirmeninfosErgaenzen(infos);
  suLetzteZeichnen();
  const karte = $("#susKarte");
  if (!stapel.length && offene.length) {
    karte.innerHTML = `<div class="empty" style="margin:20px 0">An diesem Standort ist nichts mehr offen, an anderen Standorten noch ${offene.length}.</div>
      <div class="row" style="justify-content:center"><button class="ghost" data-ort-weg>Filter aufheben</button></div>`;
    return suFilterVerdrahten(karte, suSichtenZeichnen);
  }
  if (!stapel.length) {
    karte.innerHTML = `<div class="empty" style="margin:20px 0">Alles gesichtet.</div>
      <div class="row" style="justify-content:center">${suGemerkt().length ? suWeiter("gemerkt", `Weiter zu Schritt 4: ${suGemerkt().length} gemerkte Stellen`) : ""}
        <button class="ghost" data-weiter="finden">Neue Stellen finden</button></div>`;
    return suWeiterVerdrahten(karte);
  }
  if (suListenModus()) return suListeZeichnen(karte, stapel);
  const t = stapel[0];
  karte.innerHTML = suKarteHtml(t);
  $("#susJa").onclick = () => suEntscheiden(t, "like");
  $("#susTop").onclick = () => suEntscheiden(t, "top");
  $("#susNein").onclick = () => suEntscheiden(t, "dislike");
  $("#susSpaeter").onclick = () => { SUS = {...SUS, uebersprungen: [...SUS.uebersprungen.filter(id => id !== t.id), t.id]}; suSichtenZeichnen(); };
}

// ------------------------------------------------------------------ Sichten als Liste (Standard, umschaltbar in den Einstellungen)

let SUSL = {offen: new Set(), markiert: new Set()};
const suListenModus = () => ansicht("sichtenAnsicht", "liste") === "liste";

function suListeZeile(t) {
  const b = t.bewertung || {}, firma = suIstFirma(t), auf = SUSL.offen.has(t.id);
  const eck = (firma ? ["Initiativ", t.ort, SU_TYP[b.firmentyp] || ""]
    : [t.firma, t.ort + (t.remote ? " (remote)" : ""), SU_ART[t.art] || "", SU_TYP[b.firmentyp] || "", t.veroeffentlicht ? suDatum(t.veroeffentlicht) : ""])
    .filter(Boolean).map(esc).join(" · ");
  const detail = auf ? `<tr class="detail" data-id="${esc(t.id)}"><td></td><td colspan="3">
      ${b.begruendung ? `<p style="margin:8px 0 6px">${esc(b.begruendung)}</p>` : '<p class="small muted">Noch nicht bewertet. Bewerten in Schritt 2.</p>'}
      ${b.bereich ? `<span class="chip">${esc(b.bereich)}</span>` : ""} ${b.zeitraum === "passt_nicht" ? '<span class="chip bad">Zeitraum passt nicht</span>' : ""}
      ${suFirmaHtml(t.firma)}
      ${!firma && t.kurztext ? `<details style="margin-top:8px"><summary class="small">Auszug aus der Anzeige</summary><p class="small muted">${esc(t.kurztext)}</p></details>` : ""}
      <div class="small" style="margin-top:8px">${firma ? "Website" : "Anzeige"} öffnen: ${t.quellen.map(q => `<a href="${esc(q.url)}" target="_blank" rel="noopener">${esc(firma ? (q.url || "").replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "") : SU_QUELLE[q.quelle] || q.quelle)}</a>`).join(" · ")}</div></td></tr>` : "";
  return `<tr class="zeile" data-id="${esc(t.id)}">
      <td style="width:28px"><input type="checkbox" data-mark="${esc(t.id)}" ${SUSL.markiert.has(t.id) ? "checked" : ""} style="width:auto"></td>
      <td style="width:44px">${suPassung(t)}</td>
      <td><button class="titel" data-auf="${esc(t.id)}">${auf ? "▾" : "▸"} ${esc(suTitel(t))}</button><div class="small muted">${eck}</div></td>
      <td class="akt"><button class="small ghost nein" data-u="dislike" data-tid="${esc(t.id)}">Passt nicht</button><button class="small ghost" data-u="like" data-tid="${esc(t.id)}">Merken</button><button class="small top" data-u="top" data-tid="${esc(t.id)}">Top</button></td></tr>${detail}`;
}

function suListeZeichnen(el, stapel) {
  const ids = new Set(stapel.map(t => t.id));
  SUSL.markiert = new Set([...SUSL.markiert].filter(id => ids.has(id)));
  const n = SUSL.markiert.size;
  el.innerHTML = `${n ? `<div class="massen"><span style="flex:1">${n} markiert</span>
        <button class="small ghost" style="color:#fff;border-color:#3a473d" data-massen="dislike">Alle aussortieren</button>
        <button class="small primary" data-massen="like">Alle merken</button><button class="small ghost" style="color:#fff;border-color:#3a473d" data-massen="">Auswahl aufheben</button></div>` : ""}
    <table class="sulist"><tr><th><input type="checkbox" data-alle style="width:auto" ${n && n === stapel.length ? "checked" : ""} title="Alle markieren"></th>
      <th>Passung</th><th>Stelle</th><th></th></tr>${stapel.map(suListeZeile).join("")}</table>`;
  el.querySelectorAll("[data-auf]").forEach(b => b.onclick = () => {
    const id = b.dataset.auf;
    SUSL.offen.has(id) ? SUSL.offen.delete(id) : SUSL.offen.add(id);
    suListeZeichnen(el, stapel);
  });
  el.querySelectorAll("[data-mark]").forEach(c => c.onchange = () => {
    c.checked ? SUSL.markiert.add(c.dataset.mark) : SUSL.markiert.delete(c.dataset.mark);
    suListeZeichnen(el, stapel);
  });
  el.querySelector("[data-alle]").onchange = e => { SUSL.markiert = e.target.checked ? new Set(stapel.map(t => t.id)) : new Set(); suListeZeichnen(el, stapel); };
  el.querySelectorAll("[data-u]").forEach(b => b.onclick = () => {
    const t = SU.treffer.find(x => x.id === b.dataset.tid);
    if (t) { b.disabled = true; suEntscheiden(t, b.dataset.u); }
  });
  el.querySelectorAll("[data-massen]").forEach(b => b.onclick = async () => {
    const urteil = b.dataset.massen;
    if (!urteil) { SUSL.markiert.clear(); return suListeZeichnen(el, stapel); }
    el.querySelectorAll("button").forEach(x => x.disabled = true);
    try {
      for (const id of SUSL.markiert) { const t = SU.treffer.find(x => x.id === id); if (t) await suUrteilSetzen(t, urteil); }
      SUS = {...SUS, letzte: null};
      SUSL.markiert.clear();
    } catch (e) { alertBox($("#susBox"), e.message); }
    suSchrittleiste("sichten");
    suSichtenZeichnen();
  });
}

async function suEntscheiden(t, urteil) {
  try {
    await suUrteilSetzen(t, urteil);
    SUS = {...SUS, letzte: {id: t.id, titel: suTitel(t), urteil}, uebersprungen: SUS.uebersprungen.filter(id => id !== t.id)};
    suSchrittleiste("sichten");
    suSichtenZeichnen();
  } catch (e) { alertBox($("#susBox"), e.message); }
}

async function suFirmeninfosErgaenzen(knopf) {
  knopf.disabled = true;
  const box = $("#susBox");
  try {
    const {job} = await api("/api/suche/firmenprofile/ergaenzen", {method: "POST"});
    await warte(job, box);
    box.innerHTML = "";
    await suDatenLaden();
    suSichtenZeichnen();
  } catch (e) { alertBox(box, e.message); knopf.disabled = false; }
}

function suLetzteZeichnen() {
  const el = $("#susLetzte");
  const l = SUS.letzte;
  if (!el || !l) { if (el) el.innerHTML = ""; return; }
  el.innerHTML = `<div class="small row" style="background:var(--bg);border-radius:8px;padding:8px 10px;margin-bottom:12px;gap:8px">
      <span><b>${{top: "Als Top gemerkt", like: "Gemerkt", dislike: "Aussortiert"}[l.urteil]}</b>: ${esc(l.titel)}</span>
      ${l.urteil === "dislike" ? `<input type="text" id="susGrund" placeholder="Grund (optional), z. B. zu vertriebslastig" style="flex:1;min-width:180px;padding:5px 8px">
        <button class="small ghost" id="susGrundOk">Grund speichern</button>` : ""}
      <button class="small ghost" id="susZurueck">Rückgängig</button></div>`;
  const t = SU.treffer.find(x => x.id === l.id);
  $("#susZurueck").onclick = async () => {
    try { await suUrteilSetzen(t, ""); SUS = {...SUS, letzte: null}; suSchrittleiste("sichten"); suSichtenZeichnen(); }
    catch (e) { alertBox($("#susBox"), e.message); }
  };
  const ok = $("#susGrundOk");
  if (ok) {
    const speichern = async () => {
      try { await suUrteilSetzen(t, "dislike", $("#susGrund").value); ok.textContent = "✓ gespeichert"; }
      catch (e) { alertBox($("#susBox"), e.message); }
    };
    ok.onclick = speichern;
    $("#susGrund").onkeydown = e => { e.stopPropagation(); if (e.key === "Enter") speichern(); };
  }
}

document.addEventListener("keydown", e => {
  if (!$("#susKarte") || ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
  const knopf = {ArrowLeft: "#susNein", ArrowRight: "#susJa", ArrowDown: "#susSpaeter", ArrowUp: "#susTop"}[e.key];
  if (knopf && $(knopf)) { e.preventDefault(); $(knopf).click(); }
});

// ------------------------------------------------------------------ Gemerkt

function suGemerktAnsicht(el) {
  el.innerHTML = `<div class="panel" style="max-width:1000px;margin:0 auto">
    <h1>4. Gemerkt</h1>
    <p class="small muted" style="margin-top:-6px">Für jede Stelle zeigt der grüne Knopf den nächsten Schritt: erst Kontakte finden und
      anschreiben (Schritt 5), dann die Bewerbung erstellen. Die Bewerbung lädt die volle Anzeige und baut Lebenslauf und Anschreiben.</p>
    <div id="sugInfos"></div><div id="sugBox"></div><div id="sugFilter"></div><div id="sugListe"></div><div id="sugAus"></div></div>`;
  suGemerktZeichnen();
}

function suFirmaKontakte(firma) {
  return SU.kontakte.find(f => f.id === suSlug(firma));
}

function suGemerktKarte(t) {
  const b = t.bewertung || {}, ko = suFirmaKontakte(t.firma);
  const aktiv = ko ? ko.kontakte.filter(k => !["vorgeschlagen", "abgelegt"].includes(k.status)).length : 0;
  const stand = [ko ? `${ko.kontakte.length} Kontakte${aktiv ? `, ${aktiv} angeschrieben` : ""}` : "noch keine Kontakte",
    t.bewerbung ? "Bewerbung erstellt" : "noch keine Bewerbung"].join(" · ");
  // Genau eine Hauptaktion je Stand: erst Kontakte, dann Bewerbung, dann zur Bewerbung
  const firma = suIstFirma(t), bewText = firma ? "Initiativbewerbung erstellen" : "Bewerbung erstellen";
  const haupt = t.bewerbung ? `<a class="primary" style="padding:6px 12px;border-radius:8px;background:var(--accent);color:#04210a;text-decoration:none;font-weight:600;font-size:13px"
        href="#b/${encodeURIComponent(t.bewerbung)}">Zur Bewerbung</a>`
    : ko ? `<button class="small primary" data-bew>${bewText}</button>${suKosten("bewerbung")}`
    : `<button class="small primary" data-kontakte>Kontakte finden</button>${suKosten("kontakte")}`;
  const neben = [
    ko ? '<button class="linkknopf" data-kontakte>Kontakte ansehen</button>' : "",
    !ko && !t.bewerbung ? `<button class="linkknopf" data-bew>${firma ? "Direkt initiativ bewerben" : "Direkt bewerben"}</button>${suKosten("bewerbung")}` : "",
    `<button class="linkknopf" data-ablauf title="Kaltmail und Bewerbung nach Plan, im Reiter Heute">Ablauf starten</button>`,
    `<button class="linkknopf" data-mehr title="Claude sucht per Websuche Firmen wie diese, für Initiativbewerbungen und für die Merkliste">Ähnliche Firmen finden</button>${suKosten("entdecken")}`,
  ].filter(Boolean).join(" ");
  const top = t.urteil === "top";
  return `<div class="card ${top ? "top" : ""}" data-tid="${esc(t.id)}">
    <div class="row" style="justify-content:space-between;align-items:flex-start;flex-wrap:nowrap">
      <div>${top ? '<span class="chip ok" style="font-weight:700">Top</span> ' : ""}${firma ? '<span class="chip ok">Initiativ</span> ' : ""}<a href="${esc(t.url)}" target="_blank" rel="noopener"><b>${esc(suTitel(t))}</b></a>
        ${suFirmaZeile(t.firma) ? `<div class="small" style="margin-top:2px;color:var(--accent-ink);font-weight:600"
          title="${esc(suFirmenprofil(t.firma)?.kurz || "")}">${firma ? "" : `${esc(t.firma)}: `}${esc(suFirmaZeile(t.firma))}</div>` : ""}
        <div class="small">${firma ? "" : `${esc(t.firma)} · `}${esc(t.ort)}${b.bereich ? ` · ${esc(b.bereich)}` : ""}</div>
        ${b.begruendung ? `<div class="small muted" style="margin-top:4px">${esc(b.begruendung)}</div>` : ""}
        <div class="small" style="margin-top:6px">${esc(stand)}</div></div>
      ${suPassung(t)}</div>
    <div class="row" style="margin-top:10px;gap:6px">${haupt}<span style="width:8px"></span>${neben}
      <span style="flex:1"></span><button class="linkknopf" data-topwechsel>${top ? "Top entfernen" : "Als Top markieren"}</button>
      <button class="linkknopf" data-weg title="Doch nicht interessant" style="color:var(--muted)">Entfernen</button></div>
    <div data-box></div></div>`;
}

function suGemerktZeichnen() {
  const el = $("#sugListe");
  if (!el) return;
  const ohneInfo = new Set(suGemerkt().filter(t => !suFirmenprofil(t.firma)).map(t => suFirmaKey(t.firma))).size;
  $("#sugInfos").innerHTML = ohneInfo ? `<div class="small row" style="margin:-4px 0 10px;gap:6px">Zu ${ohneInfo} Firmen fehlt noch die Kurzbeschreibung.
    <button class="linkknopf" id="sugInfosGo">Firmeninfos ergänzen</button>${suKosten("firmeninfo")}</div>` : "";
  const infos = $("#sugInfosGo");
  if (infos) infos.onclick = async () => {
    infos.disabled = true;
    try {
      const {job} = await api("/api/suche/firmenprofile/ergaenzen", {method: "POST"});
      await warte(job, $("#sugBox"));
      $("#sugBox").innerHTML = "";
      await suDatenLaden();
      suGemerktZeichnen();
    } catch (e) { alertBox($("#sugBox"), e.message); infos.disabled = false; }
  };
  const top = t => t.urteil === "top" ? 1 : 0;
  const alle = suGemerkt(), filter = $("#sugFilter");
  filter.innerHTML = alle.length ? suFilterHtml(alle) : "";
  suFilterVerdrahten(filter, suGemerktZeichnen);
  // Top steht bei der Standard-Sortierung oben; wer anders sortiert, will genau diese Reihenfolge sehen
  const sortiert = suSortieren(suFiltern(alle));
  const liste = SUSL.sortierung === "passung" ? [...sortiert].sort((a, b) => top(b) - top(a)) : sortiert;
  el.innerHTML = liste.length ? liste.map(suGemerktKarte).join("")
    : alle.length ? `<div class="empty">Keine gemerkte Stelle an diesem Standort.</div>`
    : `<div class="empty">Noch nichts gemerkt.</div><div class="row" style="justify-content:center;margin-top:10px">${suWeiter("sichten", "Zu Schritt 3: Sichten")}</div>`;
  suWeiterVerdrahten(el);
  el.querySelectorAll(".card[data-tid]").forEach(karte => {
    const t = liste.find(x => x.id === karte.dataset.tid), box = $("[data-box]", karte);
    const ko = $("[data-kontakte]", karte);
    if (ko) ko.onclick = () => suKontakteOeffnen(t.firma, t.id);
    const bew = $("[data-bew]", karte);
    if (bew) bew.onclick = () => suBewerbung(t, bew, box);
    $("[data-mehr]", karte).onclick = () => suAehnliche(t, $("[data-mehr]", karte), box);
    $("[data-ablauf]", karte).onclick = () => heStarten(t.firma, t.id, box);
    $("[data-topwechsel]", karte).onclick = async () => {
      try { await suUrteilSetzen(t, t.urteil === "top" ? "like" : "top"); suSchrittleiste("gemerkt"); suGemerktZeichnen(); } catch (e) { alertBox(box, e.message); }
    };
    $("[data-weg]", karte).onclick = async () => {
      try { await suUrteilSetzen(t, "dislike"); suSchrittleiste("gemerkt"); suGemerktZeichnen(); } catch (e) { alertBox(box, e.message); }
    };
  });
  suAusgeblendetZeichnen();
}

function suAusgeblendetZeichnen() {
  const el = $("#sugAus");
  const aus = SU.treffer.filter(t => t.status === "ausgeblendet");
  if (!el || !aus.length) { if (el) el.innerHTML = ""; return; }
  el.innerHTML = `<details style="margin-top:18px"><summary class="small">Ausgeblendet (${aus.length})</summary>
    ${aus.map(t => `<div class="row small" style="padding:6px 0;border-bottom:1px solid var(--line)" data-tid="${esc(t.id)}">
      <span style="flex:1">${esc(suTitel(t))}${suIstFirma(t) ? " (Initiativ)" : ` · ${esc(t.firma)}`}${t.urteil_grund ? ` <span class="muted">(${esc(t.urteil_grund)})</span>` : ""}</span>
      <button class="small ghost" data-zurueck>Zurückholen</button></div>`).join("")}</details>`;
  el.querySelectorAll("[data-zurueck]").forEach(b => b.onclick = async () => {
    const t = aus.find(x => x.id === b.closest("[data-tid]").dataset.tid);
    try { await suUrteilSetzen(t, ""); suSchrittleiste("gemerkt"); suAusgeblendetZeichnen(); } catch (e) { alertBox($("#sugBox"), e.message); }
  });
}

async function suAehnliche(t, knopf, box) {
  knopf.disabled = true;
  try {
    const {job} = await api("/api/suche/initiativ", {method: "POST", body: {kategorie: t.kategorien[0], treffer_id: t.id}});
    const r = await warte(job, box);
    await suDatenLaden();
    suSchrittleiste("gemerkt");
    box.innerHTML = r.neu_firmen ? `<div class="okmsg">${r.neu_firmen} ähnliche Firmen gefunden (${esc(r.namen.join(", "))}).
      Sie warten in Schritt 3 als Initiativ-Karten und stehen auf der Merkliste.</div>` : '<div class="okmsg">Keine neuen ähnlichen Firmen gefunden.</div>';
  } catch (e) { alertBox(box, e.message); }
  knopf.disabled = false;
}

async function suBewerbung(t, knopf, box, kontakt = null) {
  if (!confirm(`${suIstFirma(t) ? "Initiativbewerbung" : `Bewerbung für „${t.titel}“`} bei ${t.firma} erstellen?\nLebenslauf und Anschreiben laufen wie bei „Neue Bewerbung“ (${SU_KOSTEN.bewerbung}).`)) return;
  knopf.disabled = true;
  try {
    const {job} = await api("/api/suche/treffer/bewerbung", {method: "POST", body: {id: t.id, ...(kontakt || {})}});
    location.hash = "#b/" + encodeURIComponent(await warte(job, box));
  } catch (e) {
    knopf.disabled = false;
    if (!box.isConnected) return;
    alertBox(box, e.message);
    box.insertAdjacentHTML("beforeend", '<button class="small" data-formular style="margin-top:8px">Im Formular „Neue Bewerbung“ öffnen</button>');
    $("[data-formular]", box).onclick = () => { SU_URL = t.url; location.hash = "#neu"; };
  }
}
