#!/bin/bash
# Installation du vhost Nginx mailpilot.danielcraft.fr sur node12.lan
# À exécuter sur node12 en tant que root (ou copier config puis sudo ln + nginx -t && systemctl reload).
# Usage (depuis le repo sur node12 ou après copie du fichier):
#   sudo bash scripts/install-nginx-node12.sh
# Ou manuellement:
#   sudo cp config/nginx-mailpilot.danielcraft.fr.conf /etc/nginx/sites-available/
#   sudo ln -sf /etc/nginx/sites-available/mailpilot.danielcraft.fr.conf /etc/nginx/sites-enabled/
#   sudo nginx -t && sudo systemctl reload nginx

set -e
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
CONF_SRC="$REPO_ROOT/config/nginx-mailpilot.danielcraft.fr.conf"
CONF_DEST="/etc/nginx/sites-available/mailpilot.danielcraft.fr.conf"

if [ ! -f "$CONF_SRC" ]; then
  echo "Fichier non trouvé: $CONF_SRC"
  exit 1
fi

cp "$CONF_SRC" "$CONF_DEST"
ln -sf "$CONF_DEST" /etc/nginx/sites-enabled/mailpilot.danielcraft.fr.conf
nginx -t
systemctl reload nginx
echo "Nginx: mailpilot.danielcraft.fr activé (proxy vers node11.lan:5000)."
echo "Vérifier que le DNS mailpilot.danielcraft.fr pointe vers node12.lan."
