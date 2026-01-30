#!/bin/bash
# Run inside WSL kali-linux. Uses a dedicated venv (PEP 668 / externally-managed-environment).

set -e
export DEBIAN_FRONTEND=noninteractive

echo "[*] Updating packages..."
sudo apt-get update -qq
sudo apt-get install -y -qq python3-pip python3-venv git

echo "[*] Installing theHarvester (apt)..."
sudo apt-get install -y -qq theharvester 2>/dev/null || true

VENV_DIR="${HOME}/.local/share/mailpilot-osint-venv"
echo "[*] Creating venv in ${VENV_DIR}..."
mkdir -p "$(dirname "$VENV_DIR")"
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install -q --upgrade pip

echo "[*] Installing sherlock..."
SHERLOCK_SRC="${HOME}/tools/sherlock"
mkdir -p "${HOME}/tools"
if [ ! -d "$SHERLOCK_SRC" ]; then
  git clone --depth 1 https://github.com/sherlock-project/sherlock.git "$SHERLOCK_SRC"
fi
"$VENV_DIR/bin/pip" install -q -e "$SHERLOCK_SRC"

echo "[*] Installing maigret, holehe, socialscan..."
"$VENV_DIR/bin/pip" install -q maigret holehe socialscan

echo "[*] Symlinking to /usr/local/bin..."
sudo ln -sf "$VENV_DIR/bin/sherlock" /usr/local/bin/sherlock
sudo ln -sf "$VENV_DIR/bin/maigret" /usr/local/bin/maigret 2>/dev/null || true
sudo ln -sf "$VENV_DIR/bin/holehe" /usr/local/bin/holehe 2>/dev/null || true
sudo ln -sf "$VENV_DIR/bin/socialscan" /usr/local/bin/socialscan 2>/dev/null || true

echo "[*] Checking binaries..."
for exe in theharvester sherlock maigret holehe socialscan; do
  if command -v "$exe" >/dev/null 2>&1; then echo "  [+] $exe"; else echo "  [-] $exe"; fi
done
echo "Done."
