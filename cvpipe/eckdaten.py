"""Eckdaten einer Station: die festen Angaben, die man eintippt statt erzählt (Position, Firma, Ort, Zeitraum, Note).

Im Lebenslauf steht unter dem Titel die Zeile `untertitel`. Ändert jemand Firma, Ort oder Note, zieht diese Zeile mit.
Zusätze darin, die nicht aus den Eckdaten stammen (z. B. „Betrieb des Onkels“), bleiben stehen.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from . import db, render

DATUM = re.compile(r"(19|20)\d\d(-(0[1-9]|1[0-2]))?")
NOTE_IN_ZEILE = re.compile(r"\s*[|,·]?\s*\b(?:Abschlussnote|Note|Grade|GPA)\b:?\s*([\d.,]+)", re.IGNORECASE)
MIT_ENDE = ("arbeit", "ausbildung")  # hier fehlt ohne Ende etwas, sonst genügt ein einzelnes Datum


class Eckdaten(BaseModel):
    kategorie: Literal["arbeit", "ausbildung", "projekt", "engagement", "auszeichnung"]
    titel_de: str = Field(max_length=200)
    titel_en: str = Field("", max_length=200)
    organisation: str = Field("", max_length=200)
    ort: str = Field("", max_length=100)
    note: str = Field("", max_length=20)
    start: str = ""
    ende: str = ""
    aktiv: bool = True

    @field_validator("titel_de", "titel_en", "organisation", "ort", "note", "start", "ende", mode="before")
    @classmethod
    def _saeubern(cls, v: Any) -> Any:
        return " ".join(v.split()) if isinstance(v, str) else v

    @field_validator("titel_de")
    @classmethod
    def _titel(cls, v: str) -> str:
        if not v:
            raise ValueError("Bitte einen Titel angeben.")
        return v

    @model_validator(mode="after")
    def _zeitraum(self) -> "Eckdaten":
        for name, wert in (("Beginn", self.start), ("Ende", "" if self.ende == "heute" else self.ende)):
            if wert and not DATUM.fullmatch(wert):
                raise ValueError(f"{name}: Bitte ein Jahr wählen.")
        if self.ende and not self.start:
            raise ValueError("Bitte auch den Beginn angeben.")
        n = min(len(self.start), len(self.ende))  # Jahr allein gegen Jahr mit Monat: nur das Jahr vergleichen
        if self.start and self.ende not in ("", "heute") and self.ende[:n] < self.start[:n]:
            raise ValueError("Das Ende liegt vor dem Beginn.")
        return self


def _zeile(s: Dict[str, Any], sprache: str) -> str:
    u = s.get("untertitel")
    return str(u.get(sprache) or "") if isinstance(u, dict) else str(u or "")


def lesen(s: Dict[str, Any]) -> Dict[str, Any]:
    titel = s.get("titel") or {}
    note = str(s.get("note") or "")
    if not note and s.get("kategorie") == "ausbildung":  # ältere Stationen haben die Note nur in der Zeile
        treffer = NOTE_IN_ZEILE.search(_zeile(s, "de"))
        note = treffer[1].rstrip(".,") if treffer else ""
    return {"kategorie": s.get("kategorie") or "arbeit", "titel_de": render._txt(titel, "de"),
            "titel_en": str(titel.get("en") or "") if isinstance(titel, dict) else "",
            "organisation": str(s.get("organisation") or ""), "ort": render._txt(s.get("ort"), "de"), "note": note,
            "start": str(s.get("start") or ""), "ende": str(s.get("ende") or ""), "aktiv": s.get("aktiv") is not False}


def fehlt(s: Dict[str, Any]) -> str:
    """„Zeitraum“, „Ende“ oder leer."""
    if not s.get("start"):
        return "Zeitraum"
    return "Ende" if s.get("kategorie") in MIT_ENDE and not s.get("ende") else ""


def _ersetzen(zeile: str, alt: str, neu: str) -> str:
    """Tauscht den alten Firmennamen. Steht er anders geschrieben in der Zeile, dann den Teil vor dem ersten Trenner."""
    if not zeile:
        return ""  # leer: Der Lebenslauf nimmt dann die Firma selbst
    if neu and neu in zeile:
        return zeile
    if alt and alt in zeile:
        return zeile.replace(alt, neu, 1).strip(" ,|")
    rest = re.search(r"\s*(,|\||\(|–).*$", zeile)
    return (neu + (rest[0] if rest else "")).strip(" ,|")


def anwenden(s: Dict[str, Any], e: Eckdaten) -> Dict[str, Any]:
    """Neue Station mit den Eckdaten, alles andere bleibt."""
    alt = lesen(s)
    zeilen = {sp: _zeile(s, sp) for sp in ("de", "en")}
    if e.organisation != alt["organisation"] and e.organisation:
        zeilen = {sp: _ersetzen(z, alt["organisation"], e.organisation) for sp, z in zeilen.items()}
    if e.ort != alt["ort"] and alt["ort"]:
        for sp in zeilen:  # der neue Ort kommt beim Erzeugen von selbst dazu
            zeilen[sp] = re.sub(rf"\s*,?\s*{re.escape(render._ort({'ort': alt['ort']}, sp))}(?!\w)", "", zeilen[sp]).strip(" ,|")
    if e.note != alt["note"] or s.get("note"):
        zeilen = {sp: NOTE_IN_ZEILE.sub("", z).strip(" ,|") for sp, z in zeilen.items()}
    neu = {**s, "kategorie": e.kategorie, "titel": {"de": e.titel_de, "en": e.titel_en or e.titel_de}, "untertitel": zeilen,
           "organisation": e.organisation, "start": e.start, "ende": e.ende, "aktiv": e.aktiv and bool(e.start)}
    if e.ort != alt["ort"]:
        neu["ort"] = e.ort
    if e.note != alt["note"] or s.get("note"):
        neu["note"] = e.note
    return neu


def speichern(sid: str, e: Eckdaten) -> None:
    db.station_speichern_obj(anwenden(db.station_obj(sid), e), sid)
