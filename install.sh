#!/usr/bin/env bash
# MONSTRONION HOST installer - by Monsif Hmouri
set -e

DEST="${PREFIX:-$HOME/.local/bin}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

mkdir -p "$DEST"

install -m 755 "$SCRIPT_DIR/src/monstronion.py" "$DEST/monstronion"

echo "[+] Installed to $DEST/monstronion"

case ":$PATH:" in
    *":$DEST:"*) ;;
    *) echo "[!] Add to PATH: export PATH=\"$DEST:\$PATH\"" ;;
esac

echo "[*] Run: monstronion"
