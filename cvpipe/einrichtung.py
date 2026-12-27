"""Einrichten für neue Nutzer: was noch fehlt, bis der erste gute Lebenslauf entstehen kann.

Der Stand ergibt sich aus den Dateien (person.yaml, foto, Stationen, Suchprofil). Gemerkt wird nur, was jemand
übersprungen hat (daten/einrichtung.json). Pflicht sind Stammdaten und eine Station, sonst entsteht keine Bewerbung.
"""
from __future__ import annotations

import io
import json
import re
import shutil
import zipfile
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

from . import db, llm, llm_codex, pdf, render, suchprofil

PLATZHALTER = {"name": "Max Mustermann", "email": "max.mustermann@example.com", "telefon": "+49 170 0000000",
               "linkedin": "linkedin.com/in/maxmustermann"}  # standen früher in muster/daten/person.yaml
UEBERSPRINGBAR = ("pdf", "foto", "motivation", "suchprofil")
EMAIL = re.compile(r"[^@\s|]+@[^@\s|]+\.[^@\s|]{2,}")
FOTO_MAX_BYTES = 20 * 1024 * 1024
FOTO_MIN_KANTE, FOTO_MAX_KANTE = 300, 1600


class Sprache(BaseModel):
    de: str = Field(min_length=1, max_length=40)
    en: str = Field(min_length=1, max_length=40)
    niveau_de: str = Field(min_length=1, max_length=40)
    niveau_en: str = Field(min_length=1, max_length=40)


class Stammdaten(BaseModel):
    name: str = Field(max_length=100)
    email: str = Field("", max_length=120)
    telefon: str = Field("", max_length=40)
    linkedin: str = Field("", max_length=200)
    ort_de: str = Field("", max_length=100)
    ort_en: str = Field("", max_length=100)
    beruf_de: str = Field("", max_length=300)  # mehrere mit Komma getrennt
    beruf_en: str = Field("", max_length=300)
    sprachen: List[Sprache] = Field(default_factory=list, max_length=20)

    @field_validator("*", mode="before")
    @classmethod
    def _saeubern(cls, v: Any) -> Any:
        return " ".join(v.split()) if isinstance(v, str) else v

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        if len(v.split()) < 2:
            raise ValueError("Bitte Vor- und Nachnamen angeben.")
        return v

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if v and not EMAIL.fullmatch(v):
            raise ValueError("Die E-Mail-Adresse sieht nicht richtig aus.")
        return v

    @field_validator("linkedin")
    @classmethod
    def _linkedin(cls, v: str) -> str:
        return re.sub(r"^https?://(www\.)?", "", v).rstrip("/")


class Motiv(BaseModel):
    id: str = Field("", max_length=60)
    text: str = Field(max_length=600)


def _datei() -> Path:
    return db.DATEN / "einrichtung.json"


def _uebersprungen() -> List[str]:
    try:
        roh = json.loads(_datei().read_text(encoding="utf-8")).get("uebersprungen", [])
    except (FileNotFoundError, json.JSONDecodeError, AttributeError):
        return []
    return [x for x in roh if x in UEBERSPRINGBAR]


def ueberspringen(punkt: str, an: bool) -> None:
    if punkt not in UEBERSPRINGBAR:
        raise ValueError("Dieser Schritt lässt sich nicht überspringen.")
    rest = [x for x in _uebersprungen() if x != punkt]
    _datei().write_text(json.dumps({"uebersprungen": rest + [punkt] if an else rest}), encoding="utf-8")


@lru_cache(maxsize=4)
def _kontakt_fest(pfad: str, stand: int) -> bool:
    try:
        with zipfile.ZipFile(pfad) as z:
            return not any(b"{{KONTAKT}}" in z.read(n) for n in z.namelist() if n.startswith("word/") and n.endswith(".xml"))
    except (OSError, zipfile.BadZipFile):
        return False


def _eigene_vorlage() -> bool:
    """Eigene Vorlagen dürfen Kontakt und Foto fest enthalten, dann fehlt in den Daten nichts."""
    return db.VORLAGE.exists() and _kontakt_fest(str(db.VORLAGE), db.VORLAGE.stat().st_mtime_ns)


def _wert(p: Dict[str, Any], feld: str) -> str:
    v = str(p.get(feld) or "").strip()
    return "" if v == PLATZHALTER.get(feld) else v


def foto_pfad() -> Path:
    return db.DATEN / Path(str(db.person().get("foto") or "foto.jpg")).name


def stammdaten() -> Dict[str, Any]:
    p = db.person()
    ort, beruf = p.get("ort") or {}, p.get("headlines") or {}
    return {**{f: _wert(p, f) for f in PLATZHALTER},
            "ort_de": str(ort.get("de") or ""), "ort_en": str(ort.get("en") or ""),
            "beruf_de": ", ".join(beruf.get("de") or []), "beruf_en": ", ".join(beruf.get("en") or []),
            "sprachen": [{k: str(s.get(k) or "") for k in ("de", "en", "niveau_de", "niveau_en")} for s in p.get("sprachen") or []]}


def _person_aendern(werte: Dict[str, Any]) -> None:
    """Schreibt nur die genannten Felder, Kommentare und alles Übrige in person.yaml bleiben stehen."""
    db.person()  # legt die Datei bei Bedarf an
    data = db._rt.load(db.PERSON.read_text(encoding="utf-8"))
    for feld, wert in werte.items():
        data[feld] = wert
    puffer = io.StringIO()
    db._rt.dump(data, puffer)
    db.PERSON.write_text(puffer.getvalue(), encoding="utf-8")


def _ort_englisch(ort: str) -> str:
    """„Köln, Deutschland“ → „Cologne, Germany“. Unbekanntes bleibt stehen."""
    return ", ".join(render.ORT_EN.get(t.strip(), t.strip()) for t in ort.split(",") if t.strip())


def stammdaten_speichern(s: Stammdaten) -> None:
    def teile(v: str) -> List[str]:
        return [x.strip() for x in v.split(",") if x.strip()]

    _person_aendern({"name": s.name, "email": s.email, "telefon": s.telefon, "linkedin": s.linkedin,
                     "ort": {"de": s.ort_de, "en": s.ort_en or _ort_englisch(s.ort_de)},
                     "headlines": {"de": teile(s.beruf_de), "en": teile(s.beruf_en) or teile(s.beruf_de)},
                     "sprachen": [x.model_dump() for x in s.sprachen]})


def motivation() -> List[Dict[str, str]]:
    return [{"id": str(m.get("id") or ""), "text": str(m.get("text") or "")} for m in db.person().get("motivation") or []]


def motivation_speichern(motive: List[Motiv]) -> None:
    fertig: List[Dict[str, str]] = []
    for m in motive:
        text = " ".join(m.text.split())
        if not text:
            continue
        belegt = {x["id"] for x in fertig} | {x.id for x in motive}
        frei = next(f"punkt-{n}" for n in range(1, 100) if f"punkt-{n}" not in belegt)
        fertig.append({"id": m.id or frei, "text": text})
    _person_aendern({"motivation": fertig})


def foto_speichern(inhalt: bytes) -> None:
    """Prüft und verkleinert das Bild. Ein vorhandenes Foto bleibt als foto.vorher.jpg liegen."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(inhalt) > FOTO_MAX_BYTES:
        raise ValueError("Das Foto ist größer als 20 MB.")
    try:
        with Image.open(io.BytesIO(inhalt)) as original:
            bild = ImageOps.exif_transpose(original).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
        raise ValueError("Das Bild lässt sich nicht lesen. Bitte JPG oder PNG nehmen.") from e
    if min(bild.size) < FOTO_MIN_KANTE:
        raise ValueError(f"Das Foto ist zu klein, es braucht mindestens {FOTO_MIN_KANTE} Pixel je Seite.")
    bild.thumbnail((FOTO_MAX_KANTE, FOTO_MAX_KANTE))
    ziel = db.DATEN / "foto.jpg"
    if ziel.exists():
        shutil.copy(ziel, db.DATEN / "foto.vorher.jpg")
    neu = db.DATEN / "foto.neu.jpg"
    bild.save(neu, "JPEG", quality=92)  # ohne EXIF, also auch ohne Aufnahmeort
    neu.replace(ziel)
    if db.person().get("foto") != ziel.name:
        _person_aendern({"foto": ziel.name})


def _ki() -> bool:
    return bool(llm.claude_pfad() or llm_codex._befehl(str((db.config().get("codex") or {}).get("befehl") or "codex")))


def stand() -> Dict[str, Any]:
    p, eigen = db.person(), _eigene_vorlage()
    stationen = sum(1 for s in db.stationen(nur_aktiv=True).values() if s["fakten"])
    erledigt = {"ki": _ki(), "pdf": bool(pdf.motor()),
                "person": bool(_wert(p, "name")) and (eigen or bool(_wert(p, "email"))),
                "foto": eigen or foto_pfad().is_file(), "stationen": stationen > 0,
                "motivation": any(m["text"] for m in motivation()), "suchprofil": _suchprofil_da()}
    weg = _uebersprungen()
    punkte = [{"id": k, "erledigt": v, "uebersprungen": not v and k in weg, "pflicht": k in ("person", "stationen")}
              for k, v in erledigt.items()]
    return {"punkte": punkte, "bereit": erledigt["person"] and erledigt["stationen"], "stationen": stationen,
            "fertig": all(x["erledigt"] or x["uebersprungen"] for x in punkte), "pdf": pdf.motor()}


def _suchprofil_da() -> bool:
    try:
        return suchprofil.profil() is not None
    except ValueError:  # kaputtes YAML: Es gibt eins, die Profilseite zeigt den Fehler
        return True


def fehlt() -> Optional[str]:
    """Was vor der ersten Bewerbung fehlt, als Satz für die Oberfläche. None, wenn alles da ist."""
    offen = {x["id"] for x in stand()["punkte"] if x["pflicht"] and not x["erledigt"]}
    namen = [n for k, n in (("person", "deine Stammdaten"), ("stationen", "mindestens eine Station")) if k in offen]
    return f"Für die erste Bewerbung brauchst du noch {' und '.join(namen)}. Beides findest du unter „Einrichten“." if len(namen) > 1 else \
        f"Für die erste Bewerbung brauchst du noch {namen[0]}, siehe „Einrichten“." if namen else None


def bereit() -> None:
    """Abhängigkeit für Endpunkte, die eine Bewerbung erstellen."""
    grund = fehlt()
    if grund:
        raise HTTPException(409, grund)
