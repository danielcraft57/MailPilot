#!/bin/bash
# Installation des outils OSINT sur Raspbian Bullseye (Debian 11) - node11.lan
# Usage: chmod +x setup-osint-raspbian-bullseye.sh && sudo ./setup-osint-raspbian-bullseye.sh

set -e
export DEBIAN_FRONTEND=noninteractive

echo "=== OSINT tools sur Raspbian Bullseye (node11) ==="

echo "[*] Mise à jour des paquets..."
apt-get update -qq
apt-get install -y -qq python3-pip python3-venv git curl

echo "[*] Installation theHarvester..."
apt-get install -y -qq theharvester 2>/dev/null || {
  echo "    theharvester non disponible en apt, installation via pip..."
  pip3 install --user theHarvester 2>/dev/null || pip3 install theHarvester
}

echo "[*] Installation Sherlock..."
mkdir -p /usr/local/src
cd /usr/local/src
if [ -d sherlock ] && [ ! -f sherlock/requirements.txt ]; then
  rm -rf sherlock
fi
if [ ! -d sherlock ]; then
  git clone --depth 1 https://github.com/sherlock-project/sherlock.git
fi
cd sherlock
if [ -f requirements.txt ]; then
  pip3 install --user -q -r requirements.txt 2>/dev/null || pip3 install -q -r requirements.txt
fi
if [ -f sherlock.py ]; then
  ln -sf "$(pwd)/sherlock.py" /usr/local/bin/sherlock
fi

echo "[*] Installation maigret, holehe, socialscan..."
pip3 install --user -q maigret holehe socialscan 2>/dev/null || pip3 install -q maigret holehe socialscan

echo "[*] Vérification des binaires..."
for exe in theharvester sherlock maigret holehe socialscan; do
  if command -v "$exe" >/dev/null 2>&1; then echo "  [+] $exe"; else echo "  [-] $exe"; fi
done

echo ""
echo "=== OSINT Bullseye terminé ==="
echo "Dans config: use_wsl: false, tools_path: /usr/local/bin"
