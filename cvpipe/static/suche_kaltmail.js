// Kaltmail an einen Kontakt: erst Personenrecherche (belegte Fakten mit Link), dann eine kurze Mail ohne Anhang,
// als Entwurf in Apple Mail. Wird von suKontaktKarte (suche_kontakte.js) eingebunden; Abschicken machst du selbst.

const SUK_ART = {stelle: "zur Stelle", coffee: "Coffee Chat"};

/** Zeigt Recherche und Entwurf. @param {object} f Firma  @param {object} k Kontakt  @returns {string} */
function suKaltmailHtml(f, k) {
  const p = k.person, m = k.kaltmail;
  if (!p) return `<div class="row" style="margin-top:8px;gap:6px"><button class="small" data-km-person>Person recherchieren für eine Kaltmail</button>${suKosten("person")}</div>`;
  const fakten = p.fakten.map(x => `<li>${esc(x.fakt)} <a href="${esc(x.url)}" target="_blank" rel="noopener">Quelle</a></li>`).join("");
  const stelle = (f.treffer_ids || []).length > 0, hervor = !m && p.tragfaehig;  // ohne Aufhänger nichts hervorheben
  const knoepfe = `${stelle ? `<button class="small ${hervor ? "primary" : ""}" data-km-art="stelle">Kaltmail zur Stelle</button>` : ""}
    <button class="small ${hervor && !stelle ? "primary" : ""}" data-km-art="coffee">Coffee-Chat-Mail</button>${suKosten("kaltmail")}
    <button class="linkknopf" data-km-person>neu recherchieren</button>`;
  return `<details style="margin-top:10px" ${m ? "" : "open"}><summary class="small">Kaltmail: ${p.tragfaehig ? '<span class="chip ok">Aufhänger gefunden</span>' : '<span class="chip mid">kein tragfähiger Aufhänger</span>'}
      <span class="muted">recherchiert ${esc(suDatum(p.zeit))}</span></summary>
    ${p.taetigkeit ? `<div class="small" style="margin-top:6px">${esc(p.taetigkeit)}</div>` : ""}
    ${fakten ? `<ul class="small" style="margin:6px 0 0 18px;padding:0">${fakten}</ul>` : ""}
    ${p.aufhaenger ? `<div class="small" style="color:var(--accent-ink);margin-top:4px">Aufhänger: ${esc(p.aufhaenger)}</div>` : ""}
    ${p.eigene_worte?.length ? `<div class="small muted">Eigene Worte: ${p.eigene_worte.map(esc).join(", ")}</div>` : ""}
    ${!p.tragfaehig && p.grund ? `<div class="small muted">${esc(p.grund)}</div>` : ""}
    ${p.offen ? `<div class="small muted">Unklar: ${esc(p.offen)}</div>` : ""}
    <div class="row" style="margin-top:8px;gap:6px">${knoepfe}</div></details>
    ${m ? suKaltmailEntwurfHtml(k, m) : ""}`;
}

function suKaltmailEntwurfHtml(k, m) {
  const max = m.max_woerter || SU.kaltmailMax || 90, zuLang = m.woerter > max;
  const oeffnen = k.email ? `<button class="small primary" data-km-oeffnen>In Apple Mail öffnen</button>`
    : '<span class="small muted">Für Apple Mail fehlt die Adresse (unten über Hunter suchen).</span>';
  const erledigt = ["angefragt", "vernetzt"].includes(k.status)  // bei „vorgeschlagen“ steht der Knopf im nächsten Schritt
    ? `<button class="small" data-setze="gemailt">Erledigt: Kaltmail geschickt</button>` : "";
  return `<div style="margin-top:10px"><div class="row" style="justify-content:space-between">
      <span class="small"><b>Kaltmail ${esc(SUK_ART[m.art] || m.art)}</b>
        <span style="${zuLang ? "color:var(--bad)" : ""}" class="${zuLang ? "" : "muted"}">${m.woerter}/${max} Wörter</span>
        ${m.ohne_aufhaenger ? '<span class="chip mid">ohne Aufhänger</span>' : ""}</span>
      ${suKopierKnopf(`${m.betreff}\n\n${m.text}`)}</div>
    <div class="small" style="white-space:pre-wrap;background:var(--bg);border-radius:8px;padding:8px 10px;margin-top:4px"><b>${esc(m.betreff)}</b>\n\n${esc(m.text)}</div>
    <div class="small muted" style="margin-top:4px">${esc((m.sprache || "de").toUpperCase())}, ${m.anrede === "sie" ? "Sie" : "du"}, ohne Anhang, entworfen ${esc(suDatum(m.zeit))}${m.erstellt ? `, Entwurf gespeichert ${esc(suDatum(m.erstellt))}` : ""}</div>
    <div class="row" style="margin-top:6px;gap:6px">${k.status === "vorgeschlagen" ? "" : oeffnen} ${erledigt}</div></div>`;
}

/** Knöpfe einer Kontaktkarte verdrahten. ersetzen(neu) übernimmt den Kontakt vom Server und zeichnet neu. */
function suKaltmailVerdrahten(f, karte, k, box, ersetzen) {
  const body = {firma: f.id, kontakt: k.id};
  const lauf = async (b, url, extra = {}) => {
    b.disabled = true;
    try {
      const {job} = await api(url, {method: "POST", body: {...body, ...extra}});
      ersetzen(await warte(job, box));
    } catch (err) { alertBox(box, err.message); b.disabled = false; }
  };
  karte.querySelectorAll("[data-km-person]").forEach(b => b.onclick = () => {
    if (k.person && !confirm(`${k.name} neu recherchieren? Websuche, ${SU_KOSTEN.person}.`)) return;
    lauf(b, "/api/suche/kontakte/person");
  });
  karte.querySelectorAll("[data-km-art]").forEach(b => b.onclick = () => {
    const erzwingen = !k.person?.tragfaehig;
    if (erzwingen && !confirm(`Für ${k.name} gibt es keinen belegten Aufhänger. Solche Mails werden selten beantwortet. Trotzdem schreiben?`)) return;
    lauf(b, "/api/suche/kontakte/kaltmail", {art: b.dataset.kmArt, erzwingen});
  });
  karte.querySelectorAll("[data-km-oeffnen]").forEach(b => b.onclick = async () => {
    b.disabled = true;
    try { ersetzen(await api("/api/suche/kontakte/kaltmail/oeffnen", {method: "POST", body})); }
    catch (err) { alertBox(box, err.message); b.disabled = false; }
  });
}
