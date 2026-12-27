#!/bin/bash
# Lebenslauf-Pipeline starten (Doppelklick im Finder oder ./start.command im Terminal)
cd "$(dirname "$0")" || exit 1
# Login-Shell-PATH laden, damit 'claude' gefunden wird
[ -f "$HOME/.zprofile" ] && source "$HOME/.zprofile" >/dev/null 2>&1
[ -f "$HOME/.zshrc" ] && source "$HOME/.zshrc" >/dev/null 2>&1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ ! -x .venv/bin/python ]; then
  echo "Erster Start: Python-Umgebung wird eingerichtet …"
  python3 -m venv .venv || { echo "python3 fehlt – bitte 'xcode-select --install' ausführen."; read -r; exit 1; }
  .venv/bin/pip install -q --upgrade pip
fi
# Pakete (nach)installieren, wenn sich requirements.txt geändert hat
HASH=$(shasum requirements.txt | cut -d' ' -f1)
if [ "$(cat .venv/.req_hash 2>/dev/null)" != "$HASH" ]; then
  echo "Pakete werden installiert/aktualisiert (beim ersten Mal mit Spracherkennung einige Minuten) …"
  .venv/bin/pip install -q -r requirements.txt || { echo "Installation fehlgeschlagen."; read -r; exit 1; }
  .venv/bin/python -m playwright install chromium >/dev/null || echo "Hinweis: Chromium fürs Formular-Ausfüllen fehlt."
  echo "$HASH" > .venv/.req_hash
fi
if ! command -v claude >/dev/null 2>&1; then
  echo "Hinweis: Claude Code wurde nicht gefunden. Installieren mit:"
  echo "  curl -fsSL https://claude.ai/install.sh | bash   – danach einmal 'claude' starten und einloggen."
fi
exec .venv/bin/python -m cvpipe
