#!/bin/bash
# Crée l'utilisateur et la base PostgreSQL mailpilot sur node11 (à exécuter sur node11)
set -e
MPASS="${MAILPILOT_DB_PASSWORD:-$(openssl rand -hex 8)}"
echo "Création user mailpilot et base mailpilot (mot de passe dans /opt/mailpilot/.dbpass)..."
sudo -u postgres psql -c "CREATE USER mailpilot WITH PASSWORD '$MPASS';" 2>/dev/null || true
sudo -u postgres psql -c "CREATE DATABASE mailpilot OWNER mailpilot;" 2>/dev/null || true
echo "$MPASS" | sudo tee /opt/mailpilot/.dbpass >/dev/null
sudo chown pi:pi /opt/mailpilot/.dbpass
# Mettre à jour config.yaml (remplace password dans database.url)
sudo sed -i "s|password@localhost|$MPASS@localhost|" /opt/mailpilot/config/config.yaml
echo "OK. Redémarrer: sudo systemctl restart mailpilot mailpilot-celery"
