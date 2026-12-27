// Reiter „Statistik“: Kennzahlen, Sankey, Verlauf und ein paar Spielereien. Daten kommen fertig aus /api/statistik
// (cvpipe/statistik.py), hier wird nur gezeichnet. Diagramme sind schlichtes SVG ohne Bibliothek.

const ST_FARBE = {
  akzent: "#00a800", akzentDunkel: "#007a00", warn: "#b26a00", schlecht: "#b3261e", grau: "#b9beb6", hellgrau: "#dfe2dc",
  linie: "#e1e3dd", text: "#1a1a1a", leise: "#6f716c",
};
const ST_KNOTEN = {  // Farbe je Sankey-Station (immer mit Beschriftung, nie Farbe allein)
  "Erstellt": ST_FARBE.text, "Abgeschickt": ST_FARBE.akzentDunkel, "Nicht abgeschickt": ST_FARBE.hellgrau,
  "Rückmeldung": ST_FARBE.akzent, "Gespräch": ST_FARBE.akzent, "Angebot": ST_FARBE.akzentDunkel, "Gespräch läuft": ST_FARBE.akzent,
  "In Prüfung": ST_FARBE.warn, "Absage": ST_FARBE.schlecht, "Absage nach Gespräch": ST_FARBE.schlecht,
};
const ST_ERGEBNIS = {
  gespraech: "Gespräch", angebot: "Angebot", absage: "Absage", absage_nach_gespraech: "Absage nach Gespräch",
  in_pruefung: "In Prüfung", wartet: "Noch offen", keine_antwort: "Keine Antwort", zurueckgezogen: "Zurückgezogen",
};
let ST = {daten: null, zeitraum: 30, dimension: "Unternehmenstyp"};

const stProzent = q => q == null ? "–" : Math.round(q * 100) + " %";
const stZahl = n => n == null ? "–" : Number(n).toLocaleString("de-DE");
const stDatum = iso => new Date(iso + "T12:00").toLocaleDateString("de-DE", {day: "numeric", month: "short"});

async function viewStatistik() {
  app.innerHTML = '<div class="panel empty">Statistik wird berechnet …</div>';
  try { ST.daten = await api("/api/statistik"); } catch (e) { app.innerHTML = `<div class="err">${esc(e.message)}</div>`; return; }
  stZeichnen();
}

function stZeichnen() {
  const d = ST.daten, k = d.kennzahlen;
  if (!k.erstellt) {
    app.innerHTML = '<div class="panel" style="max-width:900px"><h1>Statistik</h1><p class="muted">Noch keine Bewerbungen. Sobald du welche erstellt und als abgeschickt markiert hast, siehst du hier, wie es läuft.</p></div>';
    return;
  }
  app.innerHTML = `<div class="stat">
    <div class="row" style="justify-content:space-between;margin-bottom:14px"><h1 style="margin:0">Statistik</h1>
      <span class="small muted">Grundlage ist der Status je Bewerbung. Stand ${new Date(d.stand).toLocaleString("de-DE", {dateStyle: "medium", timeStyle: "short"})}</span></div>
    <div class="kacheln">${stKacheln(k)}</div>
    <div class="panel"><h2>Wohin deine Bewerbungen gehen</h2><div id="stSankey"></div></div>
    <div class="panel"><div class="row" style="justify-content:space-between"><h2 style="margin:0">Abgeschickt pro Tag</h2>
      <div class="tabs" style="margin:0;border:0">${[[30, "30 Tage"], [90, "90 Tage"], [0, "Alles"]].map(([v, l]) =>
        `<button data-zr="${v}" class="${ST.zeitraum === v ? "on" : ""}">${l}</button>`).join("")}</div></div>
      <div id="stTage"></div><h3 style="margin-top:18px">Insgesamt</h3><div id="stSumme"></div></div>
    <div class="grid2">
      <div class="panel"><h2>Wann du abschickst</h2><p class="small muted" style="margin-top:-6px">Zeitpunkt, zu dem eine Bewerbung als abgeschickt markiert wurde.</p><div id="stHeat"></div></div>
      <div class="panel"><h2>Nebenbei bemerkt</h2>${stFakten(d)}</div>
    </div>
    <div class="panel"><div class="row" style="justify-content:space-between"><h2 style="margin:0">Wo es klappt</h2>
      <div class="tabs" style="margin:0;border:0">${Object.keys(d.aufschluesselung).map(n =>
        `<button data-dim="${esc(n)}" class="${ST.dimension === n ? "on" : ""}">${esc(n)}</button>`).join("")}</div></div>
      <p class="small muted">Balken = abgeschickte Bewerbungen, dunkler Teil = davon mit Rückmeldung (Absage, Prüfung oder Gespräch).</p>
      <div id="stDim"></div></div>
    <div class="grid2">
      <div class="panel"><h2>Passung laut Claude und was daraus wurde</h2><div id="stPassung"></div></div>
      <div class="panel"><h2>Stellensuche</h2><div id="stSuche"></div></div>
    </div>
    <div id="stTip" class="sttip hidden"></div></div>`;
  app.querySelectorAll("[data-zr]").forEach(b => b.onclick = () => { ST.zeitraum = +b.dataset.zr; stZeichnen(); });
  app.querySelectorAll("[data-dim]").forEach(b => b.onclick = () => { ST.dimension = b.dataset.dim; stZeichnen(); });
  $("#stSankey").innerHTML = stSankey(d.sankey.links);
  const tage = ST.zeitraum ? d.tage.slice(-ST.zeitraum) : d.tage;
  $("#stTage").innerHTML = stSaeulen(tage);
  $("#stSumme").innerHTML = stLinien(tage);
  $("#stHeat").innerHTML = stHeatmap(d.heatmap);
  $("#stDim").innerHTML = stBalken(d.aufschluesselung[ST.dimension] || []);
  $("#stPassung").innerHTML = stPassung(d.passung);
  $("#stSuche").innerHTML = stSuche(d.suche, d.ki);
  stTooltips(app.querySelector(".stat"));
}

function stKacheln(k) {
  const kachel = (wert, titel, sub = "", ton = "") => `<div class="kachel ${ton}"><div class="w">${wert}</div><div class="t">${titel}</div>${sub ? `<div class="s">${sub}</div>` : ""}</div>`;
  return [
    kachel(stZahl(k.abgeschickt), "abgeschickt", k.entwuerfe ? `${k.entwuerfe} noch Entwurf` : `${k.erstellt} erstellt`),
    kachel(stProzent(k.antwortquote), "Antwortquote", `${k.antworten} Rückmeldungen`),
    kachel(stProzent(k.gespraechsquote), "zum Gespräch", `${k.gespraeche} Gespräche`, "gut"),
    kachel(stProzent(k.angebotsquote), "Angebotsquote", `${k.angebote} Angebote`, k.angebote ? "gut" : ""),
    kachel(stProzent(k.absagequote), "Absagequote", `${k.absagen} Absagen`, "schlecht"),
    kachel(stZahl(k.offen), "noch offen", k.keine_antwort ? `+ ${k.keine_antwort} ohne Antwort seit 30 Tagen` : "warten auf Antwort"),
    kachel(k.tage_bis_antwort == null ? "–" : String(k.tage_bis_antwort).replace(".", ","), "Tage bis Antwort", "Median"),
  ].join("");
}

// ------------------------------------------------------------------ Sankey

function stSankey(links) {
  if (!links.length) return '<p class="muted small">Noch nichts abgeschickt.</p>';
  const knoten = {}, tiefe = {Erstellt: 0};
  links.forEach(l => { for (const n of [l.von, l.nach]) knoten[n] = knoten[n] || {name: n, rein: 0, raus: 0, ausO: 0, einO: 0}; });
  links.forEach(l => { knoten[l.von].raus += l.wert; knoten[l.nach].rein += l.wert; });
  for (let i = 0; i < 6; i++) links.forEach(l => { if (tiefe[l.von] != null) tiefe[l.nach] = Math.max(tiefe[l.nach] ?? 0, tiefe[l.von] + 1); });
  const spalten = [];
  Object.values(knoten).forEach(n => { n.wert = Math.max(n.rein, n.raus); (spalten[tiefe[n.name] || 0] = spalten[tiefe[n.name] || 0] || []).push(n); });
  const W = 960, H = 320, knotenB = 12, abstand = 14, rechtsRand = 170;
  const gesamt = knoten.Erstellt.wert;
  const maxN = Math.max(...spalten.map(s => s.length));
  const skala = (H - (maxN - 1) * abstand) / gesamt;
  const dx = (W - rechtsRand - knotenB) / Math.max(1, spalten.length - 1);
  spalten.forEach((s, i) => {
    let y = 0;
    s.forEach(n => { n.x = i * dx; n.y = y; n.h = Math.max(3, n.wert * skala); y += n.h + abstand; });
  });
  const farbe = n => ST_KNOTEN[n] || ST_FARBE.grau;
  const pfade = links.map(l => {
    const a = knoten[l.von], b = knoten[l.nach], h = Math.max(1.5, l.wert * skala);
    const y0 = a.y + a.ausO + h / 2, y1 = b.y + b.einO + h / 2;
    a.ausO += h; b.einO += h;
    const x0 = a.x + knotenB, x1 = b.x, m = (x0 + x1) / 2;
    return `<path d="M${x0},${y0} C${m},${y0} ${m},${y1} ${x1},${y1}" fill="none" stroke="${farbe(l.nach)}" stroke-opacity=".28"
      stroke-width="${h}" data-tip="${esc(`${l.von} → ${l.nach}: ${l.wert}`)}"/>`;
  }).join("");
  const kn = Object.values(knoten).map(n => {
    const quote = n.name === "Erstellt" ? "" : ` · ${Math.round(n.wert / gesamt * 100)} %`;
    return `<rect x="${n.x}" y="${n.y}" width="${knotenB}" height="${n.h}" rx="2" fill="${farbe(n.name)}" data-tip="${esc(`${n.name}: ${n.wert}${quote}`)}"/>
      <text x="${n.x + knotenB + 6}" y="${n.y + n.h / 2}" dominant-baseline="middle" class="lab"><tspan font-weight="700">${esc(n.name)}</tspan> <tspan class="leise">${n.wert}</tspan></text>`;
  }).join("");
  return `<svg viewBox="-2 -6 ${W + 4} ${H + 12}" class="chart" role="img" aria-label="Sankey der Bewerbungen">${pfade}${kn}</svg>`;
}

// ------------------------------------------------------------------ Verlauf

function stSaeulen(tage) {
  if (!tage.length) return "";
  const W = 960, H = 170, unten = 22, links = 28;
  const max = Math.max(1, ...tage.map(t => t.abgeschickt));
  const schritt = max <= 5 ? 1 : max <= 10 ? 2 : 5;
  const breite = (W - links) / tage.length, b = Math.min(24, Math.max(2, breite - 2));
  const y = v => H - unten - v / max * (H - unten - 8);
  let raster = "";
  for (let v = 0; v <= max; v += schritt)
    raster += `<line x1="${links}" x2="${W}" y1="${y(v)}" y2="${y(v)}" class="raster"/><text x="${links - 6}" y="${y(v)}" text-anchor="end" dominant-baseline="middle" class="achse">${v}</text>`;
  const jeLabel = Math.ceil(tage.length / 10);
  const saeulen = tage.map((t, i) => {
    const x = links + i * breite + (breite - b) / 2, h = H - unten - y(t.abgeschickt);
    const tip = `${stDatum(t.datum)}: ${t.abgeschickt} abgeschickt${t.erstellt ? `, ${t.erstellt} erstellt` : ""}${t.antworten ? `, ${t.antworten} Rückmeldung${t.antworten > 1 ? "en" : ""}` : ""}`;
    const r = Math.min(4, b / 2, h);
    const form = t.abgeschickt ? `<path d="M${x},${H - unten} V${y(t.abgeschickt) + r} Q${x},${y(t.abgeschickt)} ${x + r},${y(t.abgeschickt)} H${x + b - r} Q${x + b},${y(t.abgeschickt)} ${x + b},${y(t.abgeschickt) + r} V${H - unten} Z" fill="${ST_FARBE.akzent}"/>` : "";
    const lab = i % jeLabel === 0 ? `<text x="${x + b / 2}" y="${H - 6}" text-anchor="middle" class="achse">${stDatum(t.datum)}</text>` : "";
    return `<g data-tip="${esc(tip)}"><rect x="${links + i * breite}" y="0" width="${breite}" height="${H - unten}" fill="transparent"/>${form}${lab}</g>`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="chart">${raster}<line x1="${links}" x2="${W}" y1="${H - unten}" y2="${H - unten}" class="basis"/>${saeulen}</svg>`;
}

function stLinien(tage) {
  if (!tage.length) return "";
  const W = 960, H = 140, unten = 22, links = 28;
  let ant = 0;
  const reihe = tage.map(t => ({...t, ant: (ant += t.antworten)}));
  const start = ST.daten.tage.length - tage.length;
  const basis = ST.daten.tage.slice(0, start).reduce((s, t) => s + t.antworten, 0);
  reihe.forEach(t => t.ant += basis);
  const max = Math.max(1, ...reihe.map(t => t.summe));
  const x = i => links + (reihe.length === 1 ? 0 : i / (reihe.length - 1) * (W - links - 150));
  const y = v => H - unten - v / max * (H - unten - 10);
  const pfad = f => reihe.map((t, i) => `${i ? "L" : "M"}${x(i)},${y(f(t))}`).join(" ");
  const letzte = reihe[reihe.length - 1], li = reihe.length - 1;
  const raster = [0, Math.round(max / 2), max].map(v => `<line x1="${links}" x2="${W - 150}" y1="${y(v)}" y2="${y(v)}" class="raster"/><text x="${links - 6}" y="${y(v)}" text-anchor="end" dominant-baseline="middle" class="achse">${v}</text>`).join("");
  const punkte = reihe.map((t, i) => `<rect x="${x(i) - (W / reihe.length) / 2}" y="0" width="${W / reihe.length}" height="${H}" fill="transparent" data-tip="${esc(`${stDatum(t.datum)}: ${t.summe} abgeschickt, ${t.ant} Rückmeldungen insgesamt`)}"/>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" class="chart">${raster}
    <path d="${pfad(t => t.summe)}" fill="none" stroke="${ST_FARBE.akzent}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <path d="${pfad(t => t.ant)}" fill="none" stroke="${ST_FARBE.text}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
    <circle cx="${x(li)}" cy="${y(letzte.summe)}" r="4" fill="${ST_FARBE.akzent}" stroke="#fff" stroke-width="2"/>
    <circle cx="${x(li)}" cy="${y(letzte.ant)}" r="4" fill="${ST_FARBE.text}" stroke="#fff" stroke-width="2"/>
    <text x="${x(li) + 10}" y="${y(letzte.summe)}" dominant-baseline="middle" class="lab">Abgeschickt ${letzte.summe}</text>
    <text x="${x(li) + 10}" y="${Math.max(y(letzte.ant), y(letzte.summe) + 16)}" dominant-baseline="middle" class="lab">Rückmeldungen ${letzte.ant}</text>
    <text x="${links}" y="${H - 6}" class="achse">${stDatum(reihe[0].datum)}</text><text x="${x(li)}" y="${H - 6}" text-anchor="end" class="achse">${stDatum(letzte.datum)}</text>
    ${punkte}</svg>`;
}

// ------------------------------------------------------------------ Heatmap, Balken, Passung, Suche

function stHeatmap(h) {
  const max = Math.max(1, ...h.werte.flat());
  const ton = v => v ? `rgba(0,168,0,${0.15 + 0.85 * v / max})` : "#f1f2ee";
  return `<table class="heat"><tr><th></th>${h.spalten.map(s => `<th>${esc(s)}</th>`).join("")}</tr>
    ${h.zeilen.map((z, i) => `<tr><th>${esc(z)}</th>${h.werte[i].map((v, j) =>
      `<td style="background:${ton(v)};color:${v / max > .55 ? "#fff" : ST_FARBE.text}" data-tip="${esc(`${z}, ${h.spalten[j]}: ${v} abgeschickt`)}">${v || ""}</td>`).join("")}</tr>`).join("")}</table>`;
}

function stFakten(d) {
  const f = d.fakten, k = d.kennzahlen, zeilen = [];
  const tagSumme = d.heatmap.werte.map(r => r.reduce((a, b) => a + b, 0));
  const lieblingstag = tagSumme.indexOf(Math.max(...tagSumme));
  if (f.rekordtag) zeilen.push(["Rekordtag", `${f.rekordtag.anzahl} Bewerbungen am ${new Date(f.rekordtag.datum).toLocaleDateString("de-DE", {day: "numeric", month: "long"})}`]);
  zeilen.push(["Serie", `${f.serie.aktuell} Tag${f.serie.aktuell === 1 ? "" : "e"} in Folge, Bestwert ${f.serie.laengste}`]);
  if (Math.max(...tagSumme)) zeilen.push(["Lieblingstag", `${["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"][lieblingstag]} (${tagSumme[lieblingstag]} abgeschickt)`]);
  if (f.lieblingsfirmen.length) zeilen.push(["Lieblingsfirma", f.lieblingsfirmen.map(x => `${esc(x.firma)} (${x.anzahl}×)`).join(", ")]);
  if (f.erste) {
    const wochen = Math.max(1, (Date.now() - new Date(f.erste)) / 6048e5);
    zeilen.push(["Tempo", `${String((k.abgeschickt / wochen).toFixed(1)).replace(".", ",")} Bewerbungen pro Woche seit ${new Date(f.erste).toLocaleDateString("de-DE", {day: "numeric", month: "long"})}`]);
  }
  zeilen.push(["Mit Anschreiben", `${f.mit_anschreiben} von ${k.abgeschickt}`]);
  if (d.ki.tokens) zeilen.push(["Claude", `${stZahl(Math.round(d.ki.tokens / 1e6 * 10) / 10)} Mio. Tokens in ${stZahl(d.ki.aufrufe)} Aufrufen, ${stZahl(d.ki.minuten)} Minuten Rechenzeit${d.ki.tokens_pro_bewerbung ? `, etwa ${stZahl(Math.round(d.ki.tokens_pro_bewerbung / 1000))}k Tokens je abgeschickter Bewerbung` : ""}`]);
  if (k.abgeschickt && k.gespraeche) zeilen.push(["Faustregel", `Auf ein Gespräch kommen bei dir etwa ${Math.round(k.abgeschickt / k.gespraeche)} Bewerbungen`]);
  return `<table class="fakten">${zeilen.map(([a, b]) => `<tr><th>${a}</th><td>${b}</td></tr>`).join("")}</table>`;
}

function stBalken(liste) {
  if (!liste.length) return '<p class="muted small">Keine Daten.</p>';
  const max = Math.max(...liste.map(x => x.anzahl));
  return `<div class="balken">${liste.map(x => `<div class="bz" data-tip="${esc(`${x.name}: ${x.anzahl} abgeschickt, ${x.antworten} Rückmeldungen, ${x.gespraeche} Gespräche`)}">
      <div class="n">${esc(x.name)}</div>
      <div class="spur"><div class="voll" style="width:${x.anzahl / max * 100}%"><div class="teil" style="width:${x.anzahl ? x.antworten / x.anzahl * 100 : 0}%"></div></div></div>
      <div class="z">${x.anzahl} <span class="muted">· ${stProzent(x.antwortquote)} Antwort</span></div></div>`).join("")}</div>`;
}

function stPassung(punkte) {
  if (!punkte.length) return '<p class="muted small">Noch keine bewerteten Bewerbungen.</p>';
  const gruppen = [["Gespräch oder Angebot", ["gespraech", "angebot", "absage_nach_gespraech"], ST_FARBE.akzent],
    ["Absage", ["absage"], ST_FARBE.schlecht], ["In Prüfung", ["in_pruefung"], ST_FARBE.warn],
    ["Offen oder keine Antwort", ["wartet", "keine_antwort", "zurueckgezogen"], ST_FARBE.grau]];
  const da = gruppen.filter(([, arten]) => punkte.some(q => arten.includes(q.ergebnis)));
  const W = 460, links = 150, zeile = 34, H = da.length * zeile + 26;
  const x = s => links + s / 100 * (W - links - 10);
  const reihen = da.map(([name, arten, farbe], i) => {
    const p = punkte.filter(q => arten.includes(q.ergebnis)), y = 16 + i * zeile;
    const mittel = p.length ? Math.round(p.reduce((s, q) => s + q.score, 0) / p.length) : null;
    return `<text x="0" y="${y}" dominant-baseline="middle" class="lab">${esc(name)}</text>
      <line x1="${links}" x2="${W - 10}" y1="${y}" y2="${y}" class="raster"/>
      ${mittel != null ? `<line x1="${x(mittel)}" x2="${x(mittel)}" y1="${y - 11}" y2="${y + 11}" stroke="${ST_FARBE.leise}" stroke-width="1.5" stroke-dasharray="4 3"/>` : ""}
      ${p.map((q, j) => `<circle cx="${x(q.score)}" cy="${y + ((j % 3) - 1) * 4}" r="5" fill="${farbe}" stroke="#fff" stroke-width="2"
        data-tip="${esc(`${q.firma}: ${q.score} Passung, ${ST_ERGEBNIS[q.ergebnis] || q.ergebnis}`)}"/>`).join("")}
      <text x="${W}" y="${y}" text-anchor="end" dominant-baseline="middle" class="achse">${mittel != null ? "Ø " + mittel : ""}</text>`;
  }).join("");
  const achse = [0, 25, 50, 75, 100].map(v => `<text x="${x(v)}" y="${H - 4}" text-anchor="middle" class="achse">${v}</text>`).join("");
  return `<svg viewBox="0 0 ${W + 4} ${H}" class="chart">${reihen}${achse}</svg>
    <p class="small muted">Jeder Punkt ist eine Bewerbung, die gestrichelte Linie der Durchschnitt der Gruppe.</p>`;
}

function stSuche(s, ki) {
  if (!s || !s.gefunden) return '<p class="muted small">Die Stellensuche wurde noch nicht genutzt.</p>';
  const stufen = [["gefunden", s.gefunden], ["gesichtet", s.gesichtet], ["gemerkt", s.gemerkt], ["davon Top", s.top], ["Bewerbung erstellt", s.mit_bewerbung]];
  const max = s.gefunden;
  return `<div class="balken">${stufen.map(([n, v]) => `<div class="bz" data-tip="${esc(`${n}: ${v}`)}"><div class="n">${n}</div>
      <div class="spur"><div class="voll" style="width:${v / max * 100}%"></div></div><div class="z">${stZahl(v)}</div></div>`).join("")}</div>
    <table class="fakten" style="margin-top:12px"><tr><th>Aussortiert</th><td>${stZahl(s.aussortiert)}</td></tr>
      <tr><th>Kontakte</th><td>${stZahl(s.kontakte)} gefunden, ${stZahl(s.kontakte_angeschrieben)} angeschrieben, ${stZahl(s.kontakte_geantwortet)} geantwortet</td></tr></table>`;
}

function stTooltips(wurzel) {
  const tip = $("#stTip");
  if (!wurzel || !tip) return;
  wurzel.addEventListener("mousemove", e => {
    const ziel = e.target.closest("[data-tip]");
    if (!ziel) { tip.classList.add("hidden"); return; }
    tip.textContent = ziel.dataset.tip;
    tip.classList.remove("hidden");
    const r = tip.getBoundingClientRect();
    tip.style.left = Math.min(window.innerWidth - r.width - 8, e.clientX + 14) + "px";
    tip.style.top = (e.clientY - r.height - 10) + "px";
  });
  wurzel.addEventListener("mouseleave", () => tip.classList.add("hidden"));
}
