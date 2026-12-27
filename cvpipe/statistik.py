"""Kennzahlen für den Reiter „Statistik“. Liest nur, was schon da ist (keine KI):
bewerbungen/*/meta.json und stelle.json, die Treffer der Stellensuche, Kontakte und das Verbrauchsprotokoll."""
from __future__ import annotations

import json
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional

from . import db

ANTWORT = ("rueckmeldung", "gespraech", "angebot", "abgelehnt")  # alles, was zeigt, dass die Firma reagiert hat
NACH_SENDEN = ANTWORT + ("abgeschickt", "zurueckgezogen")
WOCHENTAGE = ["Mo", "Di", "Mi", "Do", "Fr", "Sa", "So"]
TAGESZEITEN = [("Nacht", 0, 6), ("Morgen", 6, 12), ("Mittag", 12, 15), ("Nachmittag", 15, 18), ("Abend", 18, 24)]
GEISTER_TAGE = 30  # so lange ohne Reaktion gilt eine Bewerbung als „keine Antwort“


def _typ_namen() -> Dict[str, str]:
    try:
        from .prompts import TYP_NAMEN
        return dict(TYP_NAMEN)
    except Exception:
        return {}


def _json(p) -> Dict[str, Any]:
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _zeit(s: Optional[str]) -> Optional[datetime]:
    try:
        return datetime.fromisoformat(s) if s else None
    except ValueError:
        return None


def _eintrag(m: Dict[str, Any], stelle: Dict[str, Any]) -> Dict[str, Any]:
    """Eine Bewerbung auf das Wesentliche für die Statistik reduziert."""
    verlauf = sorted(((v.get("status"), _zeit(v.get("zeit"))) for v in m.get("status_verlauf") or []),
                     key=lambda x: x[1] or datetime.min)
    status = m.get("status") or "entwurf"
    erreicht = {s for s, _ in verlauf} | {status}
    gesendet = next((z for s, z in verlauf if s == "abgeschickt"), None)
    if gesendet is None:  # z. B. direkt von Entwurf auf Absage gesetzt: dann war sie offensichtlich verschickt
        gesendet = next((z for s, z in verlauf if s in NACH_SENDEN), None)
    antwort = next((z for s, z in verlauf if s in ANTWORT and (gesendet is None or z is None or z >= gesendet)), None)
    passung = m.get("passung") if isinstance(m.get("passung"), dict) else {}
    return {
        "id": m.get("id"), "firma": m.get("firma") or "", "rolle": m.get("rolle") or "", "status": status,
        "erstellt": _zeit(m.get("erstellt")), "gesendet": gesendet if (erreicht & set(NACH_SENDEN)) else None,
        "antwort": antwort, "erreicht": erreicht, "sprache": m.get("sprache") or "",
        "typ": stelle.get("unternehmenstyp") or "", "region": stelle.get("region") or "", "art": stelle.get("art") or "",
        "lead": (m.get("lead") or {}).get("art") or "portal", "score": passung.get("score"),
        "anschreiben": bool(m.get("anschreiben_version")),
    }


def bewerbungen() -> List[Dict[str, Any]]:
    out = []
    if not db.BEWERBUNGEN.exists():
        return out
    for o in sorted(db.BEWERBUNGEN.iterdir()):
        if o.name.startswith("_") or not (o / "meta.json").exists():
            continue
        out.append(_eintrag(_json(o / "meta.json"), _json(o / "stelle.json")))
    return out


def _quote(teil: int, ganz: int) -> Optional[float]:
    return round(teil / ganz, 3) if ganz else None


def _ergebnis(b: Dict[str, Any], heute: datetime) -> str:
    """Wo eine verschickte Bewerbung gerade steht (für Sankey und Aufschlüsselungen)."""
    e, s = b["erreicht"], b["status"]
    if "angebot" in e:
        return "angebot"
    if s == "zurueckgezogen":
        return "zurueckgezogen"
    if s == "abgelehnt":
        return "absage_nach_gespraech" if "gespraech" in e else "absage"
    if "gespraech" in e:
        return "gespraech"
    if s == "rueckmeldung":
        return "in_pruefung"
    alt = b["gesendet"] and (heute - b["gesendet"]).days >= GEISTER_TAGE
    return "keine_antwort" if alt else "wartet"


def _sankey(gesendet: List[Dict[str, Any]], entwuerfe: int, heute: datetime) -> Dict[str, Any]:
    fluss: Counter = Counter()
    for b in gesendet:
        r = _ergebnis(b, heute)
        if r in ("wartet", "keine_antwort"):
            fluss[("Abgeschickt", "Noch offen" if r == "wartet" else f"Keine Antwort ({GEISTER_TAGE}+ Tage)")] += 1
            continue
        if r == "zurueckgezogen" and not (b["erreicht"] & set(ANTWORT)):
            fluss[("Abgeschickt", "Zurückgezogen")] += 1
            continue
        fluss[("Abgeschickt", "Rückmeldung")] += 1
        ziel = {"in_pruefung": "In Prüfung", "absage": "Absage", "zurueckgezogen": "Zurückgezogen"}.get(r)
        if ziel:
            fluss[("Rückmeldung", ziel)] += 1
            continue
        fluss[("Rückmeldung", "Gespräch")] += 1
        fluss[("Gespräch", {"angebot": "Angebot", "absage_nach_gespraech": "Absage nach Gespräch",
                            "gespraech": "Gespräch läuft"}.get(r, "Zurückgezogen nach Gespräch"))] += 1
    links = [{"von": "Erstellt", "nach": "Abgeschickt", "wert": len(gesendet)}] if gesendet else []
    if entwuerfe:
        links.append({"von": "Erstellt", "nach": "Nicht abgeschickt", "wert": entwuerfe})
    links += [{"von": v, "nach": n, "wert": w} for (v, n), w in fluss.items()]
    return {"links": links}


def _tage(gesendet: List[Dict[str, Any]], alle: List[Dict[str, Any]], heute: date) -> List[Dict[str, Any]]:
    tage = [b["gesendet"].date() for b in gesendet] + [b["erstellt"].date() for b in alle if b["erstellt"]]
    if not tage:
        return []
    start, out, summe = min(tage), [], 0
    pro_tag = Counter(b["gesendet"].date() for b in gesendet)
    erstellt = Counter(b["erstellt"].date() for b in alle if b["erstellt"])
    antworten = Counter(b["antwort"].date() for b in gesendet if b["antwort"])
    t = start
    while t <= heute:
        summe += pro_tag[t]
        out.append({"datum": t.isoformat(), "abgeschickt": pro_tag[t], "erstellt": erstellt[t], "antworten": antworten[t],
                    "summe": summe})
        t += timedelta(days=1)
    return out


def _serien(tage: List[str]) -> Dict[str, Any]:
    """Längste und aktuelle Serie von Tagen mit mindestens einer verschickten Bewerbung."""
    menge = sorted({date.fromisoformat(t) for t in tage})
    laengste, lauf, vorher = 0, 0, None
    for t in menge:
        lauf = lauf + 1 if vorher and (t - vorher).days == 1 else 1
        laengste, vorher = max(laengste, lauf), t
    aktuell = 0
    if menge:
        t = date.today()
        if t not in menge:
            t -= timedelta(days=1)  # heute noch nichts verschickt: Serie bis gestern zählt noch
        while t in menge:
            aktuell, t = aktuell + 1, t - timedelta(days=1)
    return {"laengste": laengste, "aktuell": aktuell}


def _aufschluesseln(gesendet: List[Dict[str, Any]], feld: str, namen: Optional[Dict[str, str]] = None) -> List[Dict[str, Any]]:
    gruppen: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for b in gesendet:
        gruppen[b[feld] or "unbekannt"].append(b)
    out = []
    for k, bs in gruppen.items():
        antworten = sum(1 for b in bs if b["erreicht"] & set(ANTWORT))
        gespraeche = sum(1 for b in bs if b["erreicht"] & {"gespraech", "angebot"})
        out.append({"name": (namen or {}).get(k, k), "anzahl": len(bs), "antworten": antworten, "gespraeche": gespraeche,
                    "antwortquote": _quote(antworten, len(bs))})
    return sorted(out, key=lambda x: -x["anzahl"])


def _suche() -> Dict[str, Any]:
    try:
        from . import treffer, kontakte
        tr = list(treffer.laden()["treffer"].values())
        ko = [k for f in kontakte.laden().values() for k in f.get("kontakte", [])]
    except Exception:
        return {}
    st = Counter(k.get("status") for k in ko)
    return {
        "gefunden": len(tr), "gesichtet": sum(1 for t in tr if t.get("urteil")),
        "gemerkt": sum(1 for t in tr if t.get("urteil") in ("like", "top")), "top": sum(1 for t in tr if t.get("urteil") == "top"),
        "aussortiert": sum(1 for t in tr if t.get("urteil") == "dislike"),
        "mit_bewerbung": sum(1 for t in tr if t.get("bewerbung")),
        "kontakte": len(ko), "kontakte_angeschrieben": sum(v for s, v in st.items() if s not in ("vorgeschlagen", "abgelegt")),
        "kontakte_geantwortet": st["geantwortet"] + st["gespraech"],
    }


ANFRAGE_WEGE = {"linkedin": ("angefragt", ("angefragt", "vernetzt")), "mail": ("gemailt", ("gemailt",))}


def _anfragen(heute: date) -> Dict[str, int]:
    """Kontaktanfragen: LinkedIn-Einladungen und Kaltmails, je Kontakt höchstens einmal pro Weg. Datum aus dem
    Verlauf des Kontakts; ältere Kontakte ohne Verlauf zählen nur insgesamt."""
    try:
        from . import kontakte
        ko = [k for f in kontakte.laden().values() for k in f.get("kontakte", [])]
    except Exception:
        return {}
    ab = heute - timedelta(days=6)
    out: Dict[str, int] = {}
    for weg, (schritt, jetzt_status) in ANFRAGE_WEGE.items():
        gesamt = woche = 0
        for k in ko:
            eintrag = next((e for e in k.get("verlauf", []) if e.get("status") == schritt), None)
            if eintrag is None and k.get("status") not in jetzt_status:
                continue
            gesamt += 1
            z = _zeit(eintrag.get("zeit")) if eintrag else None
            woche += bool(z and z.date() >= ab)
        out[weg], out[f"{weg}_woche"] = gesamt, woche
    return out


def _ki(anzahl_gesendet: int) -> Dict[str, Any]:
    eintraege = db.nutzung(tage=100000)
    tokens = sum(int(e.get("neu", 0)) + int(e.get("cache", 0)) + int(e.get("aus", 0)) for e in eintraege)
    sek = sum(float(e.get("sek", 0) or 0) for e in eintraege)
    return {"aufrufe": len(eintraege), "tokens": tokens, "minuten": round(sek / 60),
            "tokens_pro_bewerbung": round(tokens / anzahl_gesendet) if anzahl_gesendet else None}


def berechnen(jetzt: Optional[datetime] = None) -> Dict[str, Any]:
    jetzt = jetzt or datetime.now()
    alle = bewerbungen()
    gesendet = [b for b in alle if b["gesendet"]]
    n = len(gesendet)
    antworten = [b for b in gesendet if b["erreicht"] & set(ANTWORT)]
    gespraeche = [b for b in gesendet if b["erreicht"] & {"gespraech", "angebot"}]
    angebote = [b for b in gesendet if "angebot" in b["erreicht"]]
    absagen = [b for b in gesendet if b["status"] == "abgelehnt"]
    ergebnisse = Counter(_ergebnis(b, jetzt) for b in gesendet)
    dauer = [(b["antwort"] - b["gesendet"]).total_seconds() / 86400 for b in antworten if b["antwort"] and b["gesendet"]]

    heat = [[0] * len(TAGESZEITEN) for _ in WOCHENTAGE]
    for b in gesendet:
        z = b["gesendet"]
        heat[z.weekday()][next(i for i, (_, a, e) in enumerate(TAGESZEITEN) if a <= z.hour < e)] += 1
    tage = _tage(gesendet, alle, jetzt.date())
    rekord = max(tage, key=lambda t: t["abgeschickt"], default=None)
    firmen = Counter(b["firma"].split(" (")[0] for b in alle)
    scores = [{"score": b["score"], "ergebnis": _ergebnis(b, jetzt), "firma": b["firma"], "rolle": b["rolle"]}
              for b in gesendet if isinstance(b["score"], (int, float))]

    return {
        "stand": jetzt.isoformat(timespec="seconds"),
        "kennzahlen": {
            "erstellt": len(alle), "abgeschickt": n, "entwuerfe": len(alle) - n, "antworten": len(antworten),
            "gespraeche": len(gespraeche), "angebote": len(angebote), "absagen": len(absagen),
            "offen": ergebnisse["wartet"] + ergebnisse["in_pruefung"], "keine_antwort": ergebnisse["keine_antwort"],
            "antwortquote": _quote(len(antworten), n), "gespraechsquote": _quote(len(gespraeche), n),
            "angebotsquote": _quote(len(angebote), n), "absagequote": _quote(len(absagen), n),
            "tage_bis_antwort": round(statistics.median(dauer), 1) if dauer else None,
        },
        "sankey": _sankey(gesendet, len(alle) - n, jetzt),
        "tage": tage,
        "heatmap": {"zeilen": WOCHENTAGE, "spalten": [t[0] for t in TAGESZEITEN], "werte": heat},
        "aufschluesselung": {
            "Unternehmenstyp": _aufschluesseln(gesendet, "typ", _typ_namen()),
            "Art der Stelle": _aufschluesseln(gesendet, "art"),
            "Sprache": _aufschluesseln(gesendet, "sprache", {"de": "Deutsch", "en": "Englisch"}),
            "Region": _aufschluesseln(gesendet, "region", {"europa": "Europa", "usa": "USA"}),
            "Weg": _aufschluesseln(gesendet, "lead", {"portal": "Stellenportal", "initiativ": "Initiativ",
                                                      "empfehlung": "Empfehlung", "kontakt": "Kontakt"}),
        },
        "passung": scores,
        "fakten": {
            "serie": _serien([t["datum"] for t in tage if t["abgeschickt"]]),
            "rekordtag": {"datum": rekord["datum"], "anzahl": rekord["abgeschickt"]} if rekord and rekord["abgeschickt"] else None,
            "lieblingsfirmen": [{"firma": f, "anzahl": c} for f, c in firmen.most_common(5) if c > 1],
            "mit_anschreiben": sum(1 for b in gesendet if b["anschreiben"]),
            "erste": min((b["gesendet"] for b in gesendet), default=None) and min(b["gesendet"] for b in gesendet).date().isoformat(),
        },
        "suche": _suche(),
        "anfragen": _anfragen(jetzt.date()),
        "ki": _ki(n),
    }
