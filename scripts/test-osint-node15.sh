#!/bin/bash
# Script de test OSINT sur node15.lan avec email et display_name
# Usage: chmod +x test-osint-node15.sh && ./test-osint-node15.sh

echo "=== Tests OSINT sur node15.lan ==="
echo ""

# Test 1: loic5488@gmail.com / Loïc Daniel
echo "--- Test 1: loic5488@gmail.com / Loïc Daniel ---"
echo ""

echo "[*] Sherlock (username: loic5488)..."
sherlock loic5488 --no-color 2>&1 | grep -E '^\[\+\]' || echo "Aucun résultat"

echo ""
echo "[*] Maigret (username: loic5488)..."
maigret loic5488 --no-progressbar 2>&1 | grep -E 'http' | head -10 || echo "Aucun résultat"

echo ""
echo "[*] Maigret (display_name: Loïc Daniel)..."
maigret "Loïc Daniel" --no-progressbar 2>&1 | grep -E 'http' | head -10 || echo "Aucun résultat"

echo ""
echo "[*] Holehe (email: loic5488@gmail.com)..."
holehe loic5488@gmail.com 2>&1 | grep -E '\[[+\-x]\]' | head -20 || echo "Aucun résultat"

echo ""
echo "[*] Socialscan (username: loic5488, email: loic5488@gmail.com)..."
socialscan loic5488 loic5488@gmail.com --show-urls 2>&1 | tail -20 || echo "Aucun résultat"

echo ""
echo "[*] theHarvester (domain: gmail.com)..."
theHarvester -d gmail.com -b all -l 20 2>&1 | grep -i 'loic5488' || echo "Aucun résultat"

echo ""
echo "--- Test 2: danielmhb88@gmail.com / Daniel Marie-helene ---"
echo ""

echo "[*] Sherlock (username: danielmhb88)..."
sherlock danielmhb88 --no-color 2>&1 | grep -E '^\[\+\]' || echo "Aucun résultat"

echo ""
echo "[*] Maigret (username: danielmhb88)..."
maigret danielmhb88 --no-progressbar 2>&1 | grep -E 'http' | head -10 || echo "Aucun résultat"

echo ""
echo "[*] Maigret (display_name: Daniel Marie-helene)..."
maigret "Daniel Marie-helene" --no-progressbar 2>&1 | grep -E 'http' | head -10 || echo "Aucun résultat"

echo ""
echo "[*] Holehe (email: danielmhb88@gmail.com)..."
holehe danielmhb88@gmail.com 2>&1 | grep -E '\[[+\-x]\]' | head -20 || echo "Aucun résultat"

echo ""
echo "[*] Socialscan (username: danielmhb88, email: danielmhb88@gmail.com)..."
socialscan danielmhb88 danielmhb88@gmail.com --show-urls 2>&1 | tail -20 || echo "Aucun résultat"

echo ""
echo "[*] theHarvester (domain: gmail.com)..."
theHarvester -d gmail.com -b all -l 20 2>&1 | grep -i 'danielmhb88' || echo "Aucun résultat"

echo ""
echo "=== Tests terminés ==="
