#!/bin/bash
# Installation MailPilot sur node11.lan (Raspberry Pi - Raspbian Bullseye)
# À exécuter sur node11 en tant que root ou avec sudo.
# Usage: copier le repo sur node11, puis: sudo ./scripts/install-node11.sh

set -e
export DEBIAN_FRONTEND=noninteractive

REMOTE_PATH="${REMOTE_PATH:-/opt/mailpilot}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"

echo "=== Installation MailPilot sur node11 ==="
echo "Répertoire app: $REMOTE_PATH"
echo ""

# --- Redis ---
echo "[*] Redis..."
if ! command -v redis-server >/dev/null 2>&1; then
  apt-get update -qq
  apt-get install -y -qq redis-server
fi
systemctl enable redis-server 2>/dev/null || true
systemctl start redis-server 2>/dev/null || true
echo "  [+] Redis actif"

# --- PostgreSQL : user + base + tuning ---
# Pour éviter l'interaction : créer user/base une fois à la main puis SKIP_PG_USER=1
echo "[*] PostgreSQL..."
if [ "${SKIP_PG_USER:-0}" != "1" ]; then
  if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='mailpilot'" 2>/dev/null | grep -q 1; then
    echo "  Création de l'utilisateur mailpilot (mot de passe demandé)..."
    sudo -u postgres createuser -P mailpilot
  fi
  if ! sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='mailpilot'" 2>/dev/null | grep -q 1; then
    sudo -u postgres createdb -O mailpilot mailpilot
    echo "  [+] Base mailpilot créée"
  fi
else
  echo "  [skip] Création user/base PostgreSQL (SKIP_PG_USER=1)"
fi

# Optimisation PostgreSQL pour Raspberry 1GB RAM (fichier conf.d)
PG_VERSION=$(ls /etc/postgresql 2>/dev/null | head -1)
PG_CONF_D="/etc/postgresql/$PG_VERSION/main/conf.d"
if [ -n "$PG_VERSION" ] && [ -d "/etc/postgresql/$PG_VERSION/main" ]; then
  mkdir -p "$PG_CONF_D"
  TUNING_FILE="$PG_CONF_D/99-mailpilot-tuning.conf"
  if [ ! -f "$TUNING_FILE" ]; then
    cat > "$TUNING_FILE" << 'PGTUNE'
# MailPilot - tuning Raspberry 1GB
shared_buffers = '128MB'
effective_cache_size = '384MB'
work_mem = '4MB'
maintenance_work_mem = '64MB'
PGTUNE
    chown postgres:postgres "$TUNING_FILE" 2>/dev/null || true
    systemctl restart postgresql 2>/dev/null || true
    echo "  [+] PostgreSQL tuning appliqué ($TUNING_FILE)"
  fi
fi

# --- Répertoires ---
echo "[*] Répertoires..."
mkdir -p "$REMOTE_PATH"
mkdir -p /var/log/mailpilot
chown pi:pi /var/log/mailpilot 2>/dev/null || true
chown -R pi:pi "$REMOTE_PATH" 2>/dev/null || true
echo "  [+] $REMOTE_PATH et /var/log/mailpilot"

# --- OSINT (script Bullseye) ---
echo "[*] Outils OSINT..."
if [ -f "$REPO_ROOT/scripts/setup-osint-raspbian-bullseye.sh" ]; then
  bash "$REPO_ROOT/scripts/setup-osint-raspbian-bullseye.sh"
else
  echo "  [!] setup-osint-raspbian-bullseye.sh introuvable, à exécuter manuellement"
fi

# --- Déploiement de l'app (si on est dans le repo) ---
echo "[*] Déploiement des fichiers applicatifs..."
if [ -f "$REPO_ROOT/app.py" ]; then
  rsync -a --exclude='venv' --exclude='__pycache__' --exclude='*.pyc' --exclude='.git' \
    "$REPO_ROOT/app" "$REPO_ROOT/config" "$REPO_ROOT/celery_app.py" "$REPO_ROOT/app.py" \
    "$REPO_ROOT/requirements.txt" "$REMOTE_PATH/" 2>/dev/null || cp -r "$REPO_ROOT"/{app,config,celery_app.py,app.py,requirements.txt} "$REMOTE_PATH/" 2>/dev/null || true
  if [ ! -f "$REMOTE_PATH/config/config.yaml" ]; then
    cp "$REMOTE_PATH/config/config.prod.yaml" "$REMOTE_PATH/config/config.yaml" 2>/dev/null || true
  fi
  chown -R pi:pi "$REMOTE_PATH"
  echo "  [+] Fichiers copiés vers $REMOTE_PATH"
else
  echo "  [!] Repo non trouvé, déployer manuellement avec: ./scripts/deploy.sh prod node11.lan"
fi

# --- Venv + dépendances ---
if [ -d "$REMOTE_PATH" ] && [ -f "$REMOTE_PATH/requirements.txt" ]; then
  echo "[*] Environnement virtuel Python..."
  sudo -u pi bash -c "cd $REMOTE_PATH && python3 -m venv venv && ./venv/bin/pip install -q --upgrade pip && ./venv/bin/pip install -q -r requirements.txt"
  echo "  [+] venv et dépendances installés"
fi

# --- Systemd ---
echo "[*] Services systemd..."
if [ -d "$REPO_ROOT/scripts/systemd" ]; then
  sed -e "s|/opt/mailpilot|$REMOTE_PATH|g" "$REPO_ROOT/scripts/systemd/mailpilot.service" > /etc/systemd/system/mailpilot.service
  sed -e "s|/opt/mailpilot|$REMOTE_PATH|g" "$REPO_ROOT/scripts/systemd/mailpilot-celery.service" > /etc/systemd/system/mailpilot-celery.service
  systemctl daemon-reload
  systemctl enable mailpilot mailpilot-celery 2>/dev/null || true
  echo "  [+] Unités mailpilot et mailpilot-celery installées (démarrer avec: sudo systemctl start mailpilot mailpilot-celery)"
fi

echo ""
echo "=== Installation node11 terminée ==="
echo ""
echo "À faire:"
echo "1. Sur node11: éditer $REMOTE_PATH/config/config.yaml (database.url avec le mot de passe mailpilot, app.secret_key, mail.password)"
echo "2. Démarrer les services: sudo systemctl start mailpilot mailpilot-celery"
echo "3. Sur node12: installer la config Nginx (config/nginx-mailpilot.danielcraft.fr.conf) et configurer le DNS mailpilot.danielcraft.fr -> node12.lan"
echo "4. Tester: https://mailpilot.danielcraft.fr (ou http si pas encore de SSL)"
echo ""
