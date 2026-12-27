"""JavaScript, das im Bewerbungsformular läuft: Felder samt Beschriftung auslesen, Hindernisse erkennen, markieren.

Jedes gefundene Feld bekommt `data-cvpipe="fN"`, damit Python es nach Claudes Zuordnung wiederfindet. Radios und
Checkbox-Gruppen werden zu einem Feld mit Optionen zusammengefasst (Kennung am ersten Element der Gruppe)."""
from __future__ import annotations

FELDER = r"""
() => {
  const sichtbar = (el) => {
    const r = el.getBoundingClientRect(); const s = getComputedStyle(el)
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'
  }
  const sauber = (t) => (t || '').replace(/\s+/g, ' ').replace(/\*\s*$/, '').trim().slice(0, 220)
  const textVon = (ids) => ids.split(/\s+/).map((i) => document.getElementById(i)?.innerText || '').join(' ')
  const beschriftung = (el) => {
    if (el.getAttribute('aria-labelledby')) { const t = sauber(textVon(el.getAttribute('aria-labelledby'))); if (t) return t }
    if (el.id) { const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`); if (l && sauber(l.innerText)) return sauber(l.innerText) }
    const um = el.closest('label'); if (um && sauber(um.innerText)) return sauber(um.innerText)
    if (el.getAttribute('aria-label')) return sauber(el.getAttribute('aria-label'))
    let k = el.parentElement
    for (let i = 0; i < 4 && k; i++, k = k.parentElement) {
      const l = k.querySelector('label, legend, [class*="label" i], [class*="question" i]')
      if (l && !l.contains(el) && sauber(l.innerText)) return sauber(l.innerText)
    }
    return sauber(el.getAttribute('placeholder') || el.name || '')
  }
  const frage = (el, ausser = '') => {
    const lever = el.closest('.application-question')?.querySelector('.application-label'); if (lever && sauber(lever.innerText)) return sauber(lever.innerText)
    const fs = el.closest('fieldset'); const lg = fs?.querySelector('legend'); if (lg && sauber(lg.innerText)) return sauber(lg.innerText)
    const g = el.closest('[role="radiogroup"], [role="group"]')
    if (g?.getAttribute('aria-labelledby')) return sauber(textVon(g.getAttribute('aria-labelledby')))
    if (g?.getAttribute('aria-label')) return sauber(g.getAttribute('aria-label'))
    let k = el.parentElement
    for (let i = 0; i < 6 && k; i++, k = k.parentElement) {
      for (const l of k.querySelectorAll('label, legend, h3, h4, [class*="question" i], [class*="title" i]')) {
        if (l.contains(el) || l.querySelector('input, button')) continue
        const ziel = l.htmlFor && document.getElementById(l.htmlFor)
        if (ziel && ziel.tagName === 'INPUT' && ['radio', 'checkbox'].includes(ziel.type)) continue
        const t = sauber(l.innerText); if (t && t !== ausser) return t
      }
    }
    return ''
  }
  const dateiText = (el) => {
    // Steht am Feld nur ein allgemeiner Ablage-Text („Attach“, „Ablegen oder auswählen“, „Drop files here“), weiter oben
    // nach der Überschrift suchen („Cover Letter“), aber nur solange der Block kein weiteres Feld enthält.
    const ablage = /^(insgesamt \d+ datei\S* ausgewählt |\d+ files? selected )?(ablegen|auswählen|datei|dateien|hochladen|drag|drop|upload|choose|browse|select|attach|add|click|klicken|anhängen|anfügen|hinzufügen|joindre|ajouter)\b/i
    const allein = (k) => k.querySelectorAll('input, textarea, select').length <= 1
    const l = el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)
    const direkt = sauber(l?.innerText) || sauber(el.getAttribute('aria-label'))
    // Die Upload-Gruppe (Greenhouse) nennt das Feld in jeder Sprache, auch wenn der Knopftext unbekannt ist
    const g = el.closest('[role="group"][aria-labelledby]')
    const titel = g && allein(g) ? sauber(textVon(g.getAttribute('aria-labelledby'))) : ''
    const mitTitel = (t) => (titel && !t.includes(titel) ? sauber(`${titel} ${t}`) : t)
    if (direkt && !ablage.test(direkt)) return mitTitel(direkt)
    let k = el.parentElement; let erst = direkt
    for (let i = 0; i < 7 && k; i++, k = k.parentElement) {
      const t = sauber(k.innerText); if (!t) continue
      if (!erst) erst = t
      if (!ablage.test(t)) return mitTitel(t)
      if (!allein(k.parentElement || k)) break
    }
    return mitTitel(erst)
  }
  // Hilfetext eines Freitextfelds („add a cover letter or anything else“): Platzhalter und Text im eigenen Block
  const hilfetext = (el, label) => {
    let k = el; while (k.parentElement && k.parentElement.querySelectorAll('input, textarea, select').length <= 1 && !/^(FORM|BODY)$/.test(k.parentElement.tagName)) k = k.parentElement
    const block = k === el ? '' : (k.innerText || '').replace(/\s+/g, ' ').replace(label, '').replace(/^[\s*✱]+/, '')
    return [el.getAttribute('placeholder'), block].filter(Boolean).join(' ').replace(/\s+/g, ' ').trim().slice(0, 600) // Längenvorgaben stehen oft am Ende
  }
  const schwach = (t) => !t || t.length < 3 || /^(on|yes|no|ja|nein|true)$/i.test(t)
  const pflicht = (el) => el.required || el.getAttribute('aria-required') === 'true' || /\*\s*$/.test((beschriftung(el) || '') + (el.closest('label')?.innerText || ''))
  const felder = []; let n = 0; const gruppen = {}
  const merke = (el) => { const id = 'f' + (n++); el.setAttribute('data-cvpipe', id); return id }
  for (const el of document.querySelectorAll('input, textarea, select')) {
    const typ = (el.getAttribute('type') || el.tagName).toLowerCase()
    if (['hidden', 'submit', 'button', 'reset', 'image', 'password', 'search'].includes(typ)) continue
    if (el.disabled || el.readOnly && typ !== 'file') continue
    if (el.tabIndex < 0 && el.getAttribute('aria-hidden') === 'true' && /requiredInput/.test(el.className)) continue // Hilfsfeld eines Dropdowns (react-select)
    if (typ !== 'file' && !sichtbar(el) && !(typ === 'radio' || typ === 'checkbox')) continue
    if (typ === 'checkbox') {
      const knoepfe = [...(el.parentElement?.querySelectorAll(':scope > button[aria-pressed], :scope > [role="button"][aria-pressed]') || [])]
      if (knoepfe.length >= 2) {
        const id = merke(el)
        knoepfe.forEach((k) => { k.setAttribute('data-cvpipe-knopf', id); k.setAttribute('data-cvpipe-option', sauber(k.innerText)) })
        felder.push({ id, art: 'knopf', label: frage(el), pflicht: pflicht(el) || !!el.closest('[class*="required" i]'), optionen: knoepfe.map((k) => sauber(k.innerText)) })
        continue
      }
    }
    if (typ === 'radio' || typ === 'checkbox') {
      const lbl = sauber(el.closest('label')?.innerText || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`)?.innerText) || el.getAttribute('aria-label') || el.value)
      const sicht = sichtbar(el) || sichtbar(el.closest('label') || el.parentElement)
      if (!sicht) continue
      const name = el.name || ''
      const gleich = name ? document.querySelectorAll(`input[type="${typ}"][name="${CSS.escape(name)}"]`).length : 1
      if (typ === 'checkbox' && gleich <= 1) {
        const q = frage(el, lbl)
        const text = schwach(lbl) ? [q, lbl].filter(Boolean).join(': ') : lbl
        felder.push({ id: merke(el), art: 'haken', label: text || beschriftung(el), pflicht: pflicht(el) }); continue
      }
      const key = typ + ':' + name
      if (!gruppen[key]) {
        gruppen[key] = { id: merke(el), art: typ === 'radio' ? 'eins' : 'mehrere', label: frage(el) || sauber(el.name), pflicht: pflicht(el), optionen: [] }
        felder.push(gruppen[key])
      } else { el.setAttribute('data-cvpipe', gruppen[key].id) }
      el.setAttribute('data-cvpipe-option', lbl); gruppen[key].optionen.push(lbl); continue
    }
    if (el.tagName === 'SELECT') {
      const optionen = [...el.options].map((o) => sauber(o.text)).filter((t) => t && !/^(-+|bitte w|please select|select|choose)/i.test(t))
      felder.push({ id: merke(el), art: el.multiple ? 'mehrere' : 'liste', label: beschriftung(el), pflicht: pflicht(el), optionen: optionen.slice(0, 80) }); continue
    }
    if (typ === 'file') {
      felder.push({ id: merke(el), art: 'datei', label: dateiText(el), pflicht: pflicht(el), accept: el.accept || '' }); continue
    }
    const combo = el.getAttribute('role') === 'combobox' || el.getAttribute('aria-autocomplete') === 'list'
    felder.push({ id: merke(el), art: combo ? 'suche' : (el.tagName === 'TEXTAREA' ? 'langtext' : typ), label: beschriftung(el), pflicht: pflicht(el),
                  max: el.maxLength > 0 ? el.maxLength : undefined,
                  ...(el.tagName === 'TEXTAREA' ? { hinweis: hilfetext(el, beschriftung(el)) } : {}) })
  }
  return felder.filter((f) => f.label || f.art === 'datei')
}
"""

HINDERNIS = r"""
() => {
  const sicht = (el) => { const r = el.getBoundingClientRect(); return r.width > 30 && r.height > 30 }
  if ([...document.querySelectorAll('input[type="password"]')].some((el) => el.getBoundingClientRect().width > 30)) return 'login'
  if (/just a moment|checking your browser|verify you are human/i.test(document.title + ' ' + (document.body?.innerText || '').slice(0, 400))) return 'pruefung'
  for (const f of document.querySelectorAll('iframe')) {
    const s = f.src || ''
    if (/size=invisible/i.test(s)) continue
    if (/recaptcha|hcaptcha|challenges\.cloudflare|turnstile|arkoselabs|funcaptcha/i.test(s) && sicht(f)) return 'captcha'
  }
  return ''
}
"""

# Felder einfärben: grün = ausgefüllt, gelb = bitte prüfen (unsicher, nicht gefunden oder Pflicht ohne Wert)
MARKIEREN = r"""
(liste) => {
  if (!document.getElementById('cvpipe-stil')) {
    const s = document.createElement('style'); s.id = 'cvpipe-stil'
    s.textContent = `[data-cvpipe-mark="ok"]{outline:2px solid rgba(55,174,42,.55)!important;outline-offset:2px}
      [data-cvpipe-mark="pruefen"]{outline:3px solid #e0a100!important;outline-offset:2px;background-color:#fff8e1!important}`
    document.head.appendChild(s)
  }
  let erstes = null
  for (const [id, mark] of liste) {
    for (const el of document.querySelectorAll(`[data-cvpipe="${id}"]`)) {
      const sicht = el.getBoundingClientRect().width > 2
      const ziel = (el.type === 'radio' || el.type === 'checkbox') ? (el.closest('fieldset, [role="radiogroup"], label') || (sicht ? el : el.parentElement)) :
                   (el.type === 'file' ? (el.closest('div') || el) : el)
      ziel.setAttribute('data-cvpipe-mark', mark)
      if (mark === 'pruefen' && !erstes) erstes = ziel
    }
  }
  if (erstes) erstes.scrollIntoView({ block: 'center' })
}
"""

# Link oder Knopf, der von der Anzeige zum Formular führt
BEWERBEN_KNOPF = r"""
() => {
  const muster = /^(jetzt )?(bewerben|apply( now| for this (job|position|role))?|zur bewerbung|i'?m interested|bewerbung starten)\b/i
  const kandidaten = [...document.querySelectorAll('a, button, [role="button"]')].filter((el) => {
    const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0 && muster.test((el.innerText || el.getAttribute('aria-label') || '').trim())
  })
  if (!kandidaten.length) return null
  const el = kandidaten[0]; el.setAttribute('data-cvpipe-bewerben', '1')
  return el.tagName === 'A' && el.href && !el.href.startsWith('javascript') ? el.href : '#klick'
}
"""


# Aktuelle Werte der markierten Felder (für das Antwortgedächtnis): id -> Text, Optionen mit „|“ verbunden.
WERTE = """() => {
  const sauber = (t) => (t || '').replace(/\\s+/g, ' ').trim()
  // Dropdowns wie bei Greenhouse zeigen die Auswahl neben dem Eingabefeld, das selbst leer bleibt
  const auswahl = (el) => [...(el.closest('[class*="control"]')?.querySelectorAll('[class*="single-value"], [class*="singleValue"], [class*="multi-value__label"]') || [])]
    .map((t) => sauber(t.innerText)).filter(Boolean).join('|')
  const out = {}
  for (const el of document.querySelectorAll('[data-cvpipe]')) {
    const id = el.getAttribute('data-cvpipe')
    const typ = (el.getAttribute('type') || el.tagName).toLowerCase()
    if (typ === 'file') continue
    const knoepfe = [...document.querySelectorAll(`[data-cvpipe-knopf="${id}"]`)]
    if (knoepfe.length) {
      out[id] = knoepfe.filter((k) => k.getAttribute('aria-pressed') === 'true').map((k) => k.getAttribute('data-cvpipe-option')).join('|')
      continue
    }
    if (typ === 'radio' || typ === 'checkbox') {
      if (!el.hasAttribute('data-cvpipe-option')) { out[id] = el.checked ? 'true' : 'false'; continue }
      const liste = out[id] ? out[id].split('|') : []
      if (el.checked) liste.push(el.getAttribute('data-cvpipe-option'))
      out[id] = liste.filter(Boolean).join('|')
      continue
    }
    if (el.tagName === 'SELECT') { out[id] = [...el.selectedOptions].map((o) => sauber(o.text)).join('|'); continue }
    const dropdown = el.closest('[class*="value-container"], [class*="ValueContainer"]')
    out[id] = auswahl(el) || (dropdown ? '' : sauber(el.value)) // getippt, aber nicht ausgewählt, zählt nicht
  }
  return out
}"""
