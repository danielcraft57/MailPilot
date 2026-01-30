#!/bin/bash
# Installation des outils OSINT sur Raspbian Trixie (Debian 13)
# Usage: copier sur le Pi puis: chmod +x setup-osint-raspbian.sh && sudo ./setup-osint-raspbian.sh
# Ou en root: ./setup-osint-raspbian.sh

set -e
export DEBIAN_FRONTEND=noninteractive

echo "=== OSINT tools on Raspbian Trixie ==="

echo "[*] Updating packages..."
apt-get update -qq
apt-get install -y -qq python3-pip python3-venv git curl

echo "[*] Installing theHarvester..."
apt-get install -y -qq theharvester 2>/dev/null || {
  echo "    theharvester not in repos, trying pip..."
  pip3 install --break-system-packages theHarvester 2>/dev/null || pip3 install theHarvester
}

echo "[*] Installing sherlock..."
mkdir -p /usr/local/src
cd /usr/local/src

# Si le repo existe mais sans requirements.txt, on le recrée proprement
if [ -d sherlock ] && [ ! -f sherlock/requirements.txt ]; then
  rm -rf sherlock
fi

if [ ! -d sherlock ]; then
  git clone --depth 1 https://github.com/sherlock-project/sherlock.git
fi

cd sherlock
if [ -f requirements.txt ]; then
  pip3 install --break-system-packages -q -r requirements.txt 2>/dev/null || pip3 install --break-system-packages -q -r requirements.txt
else
  echo "    [!] requirements.txt introuvable pour sherlock, installation ignorée"
fi

if [ -f sherlock.py ]; then
  ln -sf "$(pwd)/sherlock.py" /usr/local/bin/sherlock
fi

echo "[*] Installing maigret, holehe, socialscan..."
pip3 install --break-system-packages -q maigret holehe socialscan 2>/dev/null || pip3 install -q maigret holehe socialscan

echo "[*] Checking binaries..."
for exe in theharvester sherlock maigret holehe socialscan; do
  if command -v "$exe" >/dev/null 2>&1; then echo "  [+] $exe"; else echo "  [-] $exe"; fi
done

echo ""
echo "=== OSINT setup on Raspbian done ==="
echo "On the Pi, in config use: use_wsl: false, tools_path: /usr/local/bin"
