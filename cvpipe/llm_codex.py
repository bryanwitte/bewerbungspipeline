"""Codex-CLI als Ersatzanbieter mit ChatGPT-Anmeldung."""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, wait
from pathlib import Path
from typing import Any, Callable, Dict, Optional

from . import db
from .llm import LLMFehler, LimitErreicht


ANMELDUNG = "Codex nicht mit ChatGPT angemeldet: einmal lokal „codex login“ ausführen."
KONTINGENT = re.compile(r"usage[_ ]limit|limit reached|hit your (?:\w+ )?limit|out of (?:extra )?usage|increase your limits", re.I)
AUTH = re.compile(r"\b401\b|unauthori[sz]ed|refresh token|not logged in|authentication|failed to sign in", re.I)
VERBINDUNG = re.compile(r"stream disconnected|failed to connect|network is unreachable|bad gateway|service unavailable", re.I)


def _befehl(wahl: str) -> Optional[str]:
    if os.path.sep in wahl:
        pfad = Path(wahl).expanduser()
        return str(pfad.resolve()) if pfad.is_file() and os.access(pfad, os.X_OK) else None
    gefunden = shutil.which(wahl)
    if gefunden:
        return gefunden
    if wahl == "codex":
        for ordner in (Path.home() / ".local/bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin")):
            pfad = ordner / wahl
            if pfad.is_file() and os.access(pfad, os.X_OK):
                return str(pfad)
    return None


def _umgebung() -> Dict[str, str]:
    env = dict(os.environ)
    for name in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN"):
        env.pop(name, None)
    return env


def _anmeldung_pruefen(exe: str, env: Dict[str, str], ordner: Path) -> None:
    try:
        proc = subprocess.run([exe, "login", "status"], cwd=ordner, env=env, capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise LimitErreicht("Codex-Anmeldung konnte nicht geprüft werden.", grund="Codex nicht verfügbar") from e
    meldung = (proc.stdout + "\n" + proc.stderr).lower()
    if proc.returncode or "logged in using chatgpt" not in meldung:
        raise LimitErreicht(ANMELDUNG, grund="Codex nicht angemeldet")


def _striktes_schema(schema: Dict[str, Any]) -> Dict[str, Any]:
    """Optionale Felder im App-Schema werden zu Pflichtfeldern, die null annehmen dürfen."""
    ergebnis = dict(schema)
    if schema.get("type") == "object":
        eigenschaften = schema.get("properties", {})
        pflicht = set(schema.get("required", []))
        felder = {}
        for name, feld in eigenschaften.items():
            angepasst = _striktes_schema(feld)
            felder[name] = angepasst if name in pflicht else {"anyOf": [angepasst, {"type": "null"}]}
        ergebnis.update(properties=felder, required=list(felder), additionalProperties=False)
    if isinstance(schema.get("items"), dict):
        ergebnis["items"] = _striktes_schema(schema["items"])
    return ergebnis


def _optionale_nullwerte_entfernen(wert: Any, schema: Dict[str, Any]) -> Any:
    if isinstance(wert, dict) and schema.get("type") == "object":
        pflicht = set(schema.get("required", []))
        felder = schema.get("properties", {})
        return {k: _optionale_nullwerte_entfernen(v, felder.get(k, {}))
                for k, v in wert.items() if v is not None or k in pflicht}
    if isinstance(wert, list) and isinstance(schema.get("items"), dict):
        return [_optionale_nullwerte_entfernen(v, schema["items"]) for v in wert]
    return wert


def _bilder(lesen_in: Optional[os.PathLike[str]], ordner: Path) -> list[Path]:
    if lesen_in is None:
        return []
    dateien = [p for p in Path(lesen_in).glob("original.*") if p.is_file() and not p.is_symlink()]
    if len(dateien) != 1:
        raise LLMFehler("Codex konnte die Originaldatei für die Dokumentanalyse nicht eindeutig finden.")
    datei = dateien[0]
    try:
        if datei.suffix.lower() == ".pdf":
            from . import pdflesen

            seiten = pdflesen.seitenbilder(datei, ordner, max_zoom=2.5, max_pixel=2000)
            if not seiten:
                raise ValueError("Das PDF enthält keine Seiten.")
            return seiten

        from PIL import Image, ImageOps

        ziel = ordner / "dokument.png"
        with Image.open(datei) as original:
            bild = ImageOps.exif_transpose(original).convert("RGBA")
            hintergrund = Image.new("RGB", bild.size, "white")
            hintergrund.paste(bild, mask=bild.getchannel("A"))
            hintergrund.save(ziel)
        return [ziel]
    except Exception as e:  # Pillow und PDFium melden je nach Dateityp unterschiedliche Fehler
        raise LLMFehler(f"Dokument für Codex konnte nicht geöffnet werden: {e}") from e


def _antwort(proc: subprocess.CompletedProcess[str], schritt: str, modell: str, dauer: float, web: bool,
             max_turns: Optional[int] = None) -> Dict[str, Any]:
    nachricht = ""
    usage = None
    fehler = []
    web_aufrufe = 0
    for zeile in proc.stdout.splitlines():
        try:
            event = json.loads(zeile)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        art = event.get("type")
        if art == "item.completed":
            item = event.get("item", {})
            if item.get("type") == "agent_message":
                nachricht = item.get("text", "")
            elif item.get("type") == "web_search":
                web_aufrufe += 1
        elif art == "turn.completed":
            usage = event.get("usage", {})
        elif art == "turn.failed":
            fehler.append(str(event.get("error", {}).get("message", "")))
        elif art == "error":
            fehler.append(str(event.get("message", "")))

    if proc.returncode or usage is None:
        meldung = "\n".join([*fehler, proc.stderr])
        if KONTINGENT.search(meldung):
            raise LimitErreicht("Claude und Codex haben ihr Abo-Limit erreicht.", grund="Claude- und Codex-Limit erreicht")
        if AUTH.search(meldung):
            raise LimitErreicht(ANMELDUNG, grund="Codex nicht angemeldet")
        if VERBINDUNG.search(meldung):
            raise LimitErreicht("Codex ist derzeit nicht erreichbar. Starte die Warteschlange später erneut.",
                                grund="Codex nicht erreichbar")
        raise LLMFehler(f"Codex-Aufruf fehlgeschlagen: {next((e for e in reversed(fehler) if e), proc.stderr.strip())[:400]}")

    cache = int(usage.get("cached_input_tokens", 0))
    try:
        db.nutzung_loggen({
            "anbieter": "codex", "schritt": schritt or "?", "modell": modell,
            "neu": max(0, int(usage.get("input_tokens", 0)) - cache), "cache": cache,
            "aus": int(usage.get("output_tokens", 0)), "sek": round(dauer, 1),
            **({"web": web_aufrufe} if web_aufrufe else {}),
        })
    except OSError:
        pass  # Verbrauchsprotokoll darf das Ergebnis nicht verwerfen.
    if web and not web_aufrufe:
        raise LLMFehler("Codex hat keine Websuche ausgeführt. Bitte die Recherche erneut starten.")
    if web and max_turns and web_aufrufe > max_turns:
        raise LLMFehler(f"Codex hat die eingestellte Grenze von {max_turns} Websuchen überschritten. Bitte die Recherche erneut starten.")
    try:
        daten = json.loads(nachricht)
        if isinstance(daten, dict):
            return daten
    except json.JSONDecodeError:
        pass
    raise LLMFehler("Codex hat keine strukturierte Antwort geliefert.")


STUFEN = ("opus", "sonnet", "haiku")


def modell_fuer(codex: Dict[str, Any], claude_modell: str) -> Optional[str]:
    """Codex-Modell passend zur Aufgabe: Ein festes codex.modell gilt für alles, sonst entscheidet die Stufe des
    Claude-Modells der Aufgabe (opus, sonnet, haiku) über codex.modelle. Ohne Treffer: Standardmodell der CLI."""
    if codex.get("modell"):
        return str(codex["modell"])
    stufe = next((s for s in STUFEN if s in (claude_modell or "").lower()), None)
    gewaehlt = (codex.get("modelle") or {}).get(stufe) if stufe else None
    return str(gewaehlt) if gewaehlt else None


def effort_fuer(codex: Dict[str, Any], effort: Optional[str]) -> Optional[str]:
    """Denkaufwand der Aufgabe, sonst codex.effort (z. B. medium)."""
    wert = effort or codex.get("effort")
    return wert if wert in {"low", "medium", "high"} else None


def _automatisch(cmd: list[str], beim_start: Callable[[str], None], **kwargs: Any
                 ) -> tuple[subprocess.CompletedProcess[str], str]:
    """Die JSON-Ereignisse enthalten kein Modell. Das Startprotokoll nennt die CLI-Auswahl."""
    muster = re.compile(r'codex_exec: Codex initialized with event: SessionConfiguredEvent .*?\bmodel: "([^"]+)"')
    modell = "Auto"
    # Der Callback ordnet das Modell dem aufrufenden Worker zu und muss dort laufen.
    pfad = kwargs["cwd"] / "codex.log"
    with pfad.open("wb") as log, pfad.open("rb") as quelle, ThreadPoolExecutor(1) as pool:
        lauf = pool.submit(subprocess.run, cmd, stdout=subprocess.PIPE, stderr=log, **kwargs)
        rest = b""
        fehler = []
        while True:
            wait([lauf], timeout=0.25)
            fertig = lauf.done()
            zeilen = (rest + quelle.read()).split(b"\n")
            rest = b"" if fertig else zeilen.pop()
            for roh in zeilen:
                zeile = roh.decode("utf-8", errors="replace")
                treffer = muster.search(zeile)
                if treffer and modell == "Auto":
                    modell = treffer[1]
                    beim_start(modell)
                if " INFO " not in zeile and "SessionConfiguredEvent" not in zeile:
                    fehler.append(zeile)
            if fertig:
                proc = lauf.result()
                proc.stderr = "\n".join(fehler)
                return proc, modell


def aufrufen(prompt: str, schema: Dict[str, Any], system: str, lesen_in: Optional[os.PathLike[str]],
             schritt: str, effort: Optional[str], web: bool, max_turns: Optional[int], seiten_abrufen: bool,
             beim_start: Callable[[str], None], claude_modell: str = "") -> Dict[str, Any]:
    cfg = db.config()
    codex = cfg.get("codex") or {}
    exe = _befehl(codex.get("befehl") or "codex")
    if not exe:
        raise LimitErreicht("Codex CLI fehlt. Nach der Installation einmal „codex login“ ausführen.",
                            grund="Codex nicht verfügbar")
    modell = modell_fuer(codex, claude_modell)
    effort = effort_fuer(codex, effort)
    modellname = modell or "Auto"
    env = _umgebung()
    mit_web = "live" if seiten_abrufen else "cached"
    with tempfile.TemporaryDirectory(prefix="cvpipe_codex_") as tmp:
        ordner = Path(tmp).resolve()
        _anmeldung_pruefen(exe, env, ordner)
        bilder = _bilder(lesen_in, ordner)
        vorgaben = ordner / "aufgabe.md"
        rollenhinweis = "Du bist Teil einer Bewerbungspipeline. Erledige die übergebene Aufgabe und liefere das geforderte JSON."
        if bilder:
            rollenhinweis += " Auch wenn die Aufgabe ein Read-Tool erwähnt, sind die angehängten Bilder in Reihenfolge das Originaldokument."
        if web:
            rollenhinweis += " Benutze die Websuche für die Recherche und belege die Ergebnisse mit gefundenen URLs."
            if not seiten_abrufen:
                rollenhinweis += " Verwende Suchergebnisse und öffne keine Seiten."
            if max_turns:
                rollenhinweis += f" Verwende höchstens {max_turns} Websuchen."
        vorgaben.write_text(rollenhinweis + "\n\n" + system, encoding="utf-8")
        schema_pfad = ordner / "schema.json"
        schema_pfad.write_text(json.dumps(_striktes_schema(schema), ensure_ascii=False), encoding="utf-8")
        cmd = [exe, "exec", "--ignore-user-config", "--ephemeral", "--skip-git-repo-check",
               "--sandbox", "read-only", "--json", "--output-schema", str(schema_pfad),
               "-c", 'approval_policy="never"', "-c", 'forced_login_method="chatgpt"',
               "-c", f"model_instructions_file={json.dumps(str(vorgaben))}",
               "-c", f'web_search="{mit_web if web else "disabled"}"', "-c", "project_doc_max_bytes=0",
               "--disable", "shell_tool", "--disable", "multi_agent", "--disable", "apps", "--disable", "plugins",
               "--disable", "view_image", "--disable", "browser_use", "--disable", "hooks"]
        if modell:
            cmd += ["--model", modell]
        if effort in {"low", "medium", "high"}:
            cmd += ["-c", f'model_reasoning_effort="{effort}"']
        for bild in bilder:
            cmd += ["--image", str(bild)]
        beim_start(modellname)
        beginn = time.monotonic()
        try:
            optionen = dict(input=prompt, text=True, cwd=ordner, env=env,
                            timeout=int(cfg.get("zeitlimit_sekunden", 600)))
            if modell:
                proc = subprocess.run([*cmd, "-"], capture_output=True, **optionen)
            else:
                env["RUST_LOG"] = "warn,codex_exec=info"
                proc, modellname = _automatisch([*cmd, "-"], beim_start, **optionen)
        except subprocess.TimeoutExpired as e:
            raise LLMFehler("Zeitüberschreitung beim Codex-Aufruf.") from e
        except OSError as e:
            raise LimitErreicht("Codex konnte nicht gestartet werden.", grund="Codex nicht verfügbar") from e
        ergebnis = _antwort(proc, schritt, modellname, time.monotonic() - beginn, web, max_turns)
        return _optionale_nullwerte_entfernen(ergebnis, schema)
