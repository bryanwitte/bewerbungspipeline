"""Diktieren mit Whisper – lokal auf dem Mac (Apple Silicon, über MLX), kostenlos und offline.

Der Browser nimmt nur das Audio auf und schickt es hierher; die Erkennung macht whisper-large-v3-turbo.
Das Modell (~1,6 GB) wird beim ersten Start einmalig heruntergeladen und danach im Speicher gehalten.
Ohne Apple Silicon / ohne mlx-whisper fällt die Oberfläche auf die Spracherkennung des Browsers zurück.
"""
from __future__ import annotations

import os
import platform
import re
import threading
import time
from typing import Any, Dict

import numpy as np

from . import db

ZIEL_RATE = 16000
_LOCK = threading.Lock()
STATUS: Dict[str, Any] = {"motor": None, "bereit": False, "laedt": False, "fehler": None}

# typische Whisper-Halluzinationen bei Stille / Rauschen
_HALLUZINATIONEN = [
    r"untertitel(ung)? (im auftrag )?(des|der|von).*", r"untertitel von .*", r"copyright .*",
    r"vielen dank für(s)? (ihre|deine )?(aufmerksamkeit|zuschauen)\.?", r"thank you for watching\.?",
    r"amara\.org.*", r"swr \d+", r"zdf.*20\d\d",
]


def _cfg() -> Dict[str, Any]:
    return db.config().get("diktat", {}) or {}


def motor() -> str:
    """'whisper' oder 'browser'."""
    if STATUS["motor"]:
        return STATUS["motor"]
    wahl = str(_cfg().get("motor", "auto")).lower()
    if os.environ.get("CVPIPE_DIKTAT_TEST"):
        STATUS["motor"] = "whisper"
        return "whisper"
    if wahl == "browser":
        m = "browser"
    else:
        apple_silicon = platform.system() == "Darwin" and platform.machine() == "arm64"
        try:
            import mlx_whisper  # noqa: F401
            vorhanden = True
        except Exception as e:  # noqa: BLE001
            vorhanden = False
            if apple_silicon:
                STATUS["fehler"] = f"mlx-whisper nicht installiert: {e}"
        m = "whisper" if (apple_silicon and vorhanden) else "browser"
    STATUS["motor"] = m
    return m


def _modell() -> str:
    return str(_cfg().get("modell", "mlx-community/whisper-large-v3-turbo"))


def vorladen() -> None:
    """Lädt (und beim ersten Mal: lädt herunter) das Modell im Hintergrund."""
    if motor() != "whisper" or STATUS["bereit"] or STATUS["laedt"] or os.environ.get("CVPIPE_DIKTAT_TEST"):
        if os.environ.get("CVPIPE_DIKTAT_TEST"):
            STATUS["bereit"] = True
        return

    def lauf() -> None:
        STATUS["laedt"] = True
        try:
            import mlx_whisper
            with _LOCK:
                mlx_whisper.transcribe(np.zeros(ZIEL_RATE, dtype=np.float32), path_or_hf_repo=_modell(), language="de")
            STATUS["bereit"] = True
            STATUS["fehler"] = None
        except Exception as e:  # noqa: BLE001
            STATUS["fehler"] = f"Whisper-Modell konnte nicht geladen werden: {e}"
        finally:
            STATUS["laedt"] = False

    threading.Thread(target=lauf, daemon=True).start()


def _resample(audio: np.ndarray, rate: int) -> np.ndarray:
    if rate == ZIEL_RATE or len(audio) == 0:
        return audio
    verhaeltnis = rate / ZIEL_RATE
    if abs(verhaeltnis - round(verhaeltnis)) < 1e-6:  # z. B. 48 kHz → 16 kHz: Blockmittel als einfacher Tiefpass
        k = int(round(verhaeltnis))
        n = len(audio) // k * k
        return audio[:n].reshape(-1, k).mean(axis=1).astype(np.float32)
    ziel_len = int(len(audio) / verhaeltnis)
    x_alt = np.linspace(0, 1, len(audio), endpoint=False)
    x_neu = np.linspace(0, 1, ziel_len, endpoint=False)
    return np.interp(x_neu, x_alt, audio).astype(np.float32)


def vokabular() -> str:
    """Eigennamen und Fachbegriffe als Hinweis für Whisper (verbessert die Schreibweise deutlich)."""
    name = str(db.person().get("name") or "").strip()
    begriffe = [name] + [str(b) for b in _cfg().get("zusatzbegriffe", []) or []]
    st = db.stationen().values()
    begriffe += [str(s["organisation"]) for s in st if s.get("organisation")]
    begriffe += [str(k.get("name", "")) for k in db.person().get("kenntnisse", [])]
    begriffe += [str(s["ort"]) for s in st if s.get("ort")]
    begriffe += [str(s["titel"]["de"]) for s in st if isinstance(s.get("titel"), dict) and s["titel"].get("de")]
    eindeutig = list(dict.fromkeys(b.strip() for b in begriffe if b and b.strip()))
    vorname = name.split()[0] if name else "Ich"
    text = f"{vorname} erzählt vom eigenen Werdegang. Begriffe: " + ", ".join(eindeutig)
    return text[:700]


def _bereinigen(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    for muster in _HALLUZINATIONEN:
        text = re.sub(muster, "", text, flags=re.IGNORECASE).strip()
    return text


def transkribieren(roh: bytes, rate: int, sprache: str = "de") -> Dict[str, Any]:
    audio = np.frombuffer(roh, dtype=np.float32).copy()
    audio = _resample(audio, rate)
    dauer = len(audio) / ZIEL_RATE
    if dauer < 0.3:
        return {"text": "", "dauer": dauer, "info": "Aufnahme zu kurz"}
    pegel = float(np.sqrt(np.mean(audio ** 2)))
    if pegel < 0.002:
        return {"text": "", "dauer": dauer, "info": "Nichts zu hören – ist das richtige Mikrofon ausgewählt?"}
    # leise Aufnahmen anheben (Whisper mag ca. -20 dBFS)
    spitze = float(np.max(np.abs(audio)))
    if 0 < spitze < 0.3:
        audio = audio * (0.5 / spitze)

    if os.environ.get("CVPIPE_DIKTAT_TEST"):  # nur für Tests ohne Modell
        return {"text": f"[Test: {dauer:.1f}s Audio, Pegel {pegel:.3f}, Sprache {sprache}]", "dauer": dauer}

    import mlx_whisper
    t = time.time()
    with _LOCK:
        STATUS["laedt"] = not STATUS["bereit"]
        try:
            r = mlx_whisper.transcribe(
                audio, path_or_hf_repo=_modell(), language=sprache if sprache in ("de", "en") else None,
                initial_prompt=vokabular(), condition_on_previous_text=False,
                temperature=(0.0, 0.2, 0.4), no_speech_threshold=0.6,
            )
            STATUS["bereit"] = True
        finally:
            STATUS["laedt"] = False
    return {"text": _bereinigen(r.get("text", "")), "dauer": dauer, "sekunden": round(time.time() - t, 1)}
