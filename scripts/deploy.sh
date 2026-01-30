#!/bin/bash
# Script de déploiement MailPilot - Bash
# Usage: ./scripts/deploy.sh [dev|prod] [node15.lan]

set -e

ENVIRONMENT="${1:-prod}"
SERVER="${2:-node15.lan}"
USER="${3:-pi}"
REMOTE_PATH="${4:-/opt/mailpilot}"

echo "=== Déploiement MailPilot ==="
echo "Environnement: $ENVIRONMENT"
echo "Serveur: $SERVER"
echo "Chemin distant: $REMOTE_PATH"
echo ""

# Vérifier que le projet est dans un état propre
echo "[*] Vérification de l'état du projet..."
if [ -d ".git" ]; then
    if [ -n "$(git status --porcelain)" ]; then
        echo "[!] Attention: Des modifications non commitées détectées"
        read -p "Continuer quand même? (o/N) " -n 1 -r
        echo
        if [[ ! $REPLY =~ ^[Oo]$ ]]; then
            echo "[*] Déploiement annulé"
            exit 1
        fi
    fi
fi

# Créer le répertoire de déploiement local
DEPLOY_DIR="deploy"
rm -rf "$DEPLOY_DIR"
mkdir -p "$DEPLOY_DIR"

echo "[*] Préparation des fichiers..."

# Copier les fichiers nécessaires
FILES_TO_COPY=(
    "app"
    "config"
    "celery_app.py"
    "app.py"
    "requirements.txt"
    "README.md"
)

for item in "${FILES_TO_COPY[@]}"; do
    if [ -e "$item" ]; then
        cp -r "$item" "$DEPLOY_DIR/"
        echo "  [+] $item"
    fi
done

# Copier la configuration appropriée
CONFIG_SOURCE="config/config.$ENVIRONMENT.yaml"
if [ -f "$CONFIG_SOURCE" ]; then
    cp "$CONFIG_SOURCE" "$DEPLOY_DIR/config/config.yaml"
    echo "  [+] Configuration $ENVIRONMENT"
else
    echo "  [!] Configuration $ENVIRONMENT non trouvée, utilisation de config.example.yaml"
    cp "config/config.example.yaml" "$DEPLOY_DIR/config/config.yaml"
fi

# Créer les répertoires nécessaires
mkdir -p "$DEPLOY_DIR/logs"
mkdir -p "$DEPLOY_DIR/app/email_templates"

# Nettoyer les fichiers inutiles
echo "[*] Nettoyage des fichiers inutiles..."
find "$DEPLOY_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$DEPLOY_DIR" -type f -name "*.pyc" -delete
find "$DEPLOY_DIR" -type f -name "*.pyo" -delete
find "$DEPLOY_DIR" -type d -name ".git" -exec rm -rf {} + 2>/dev/null || true
find "$DEPLOY_DIR" -type d -name "venv" -exec rm -rf {} + 2>/dev/null || true
find "$DEPLOY_DIR" -type d -name "env" -exec rm -rf {} + 2>/dev/null || true
find "$DEPLOY_DIR" -type f -name "*.db" -delete
find "$DEPLOY_DIR" -type f -name "*.log" -delete

# Créer l'archive
ARCHIVE_NAME="mailpilot-$ENVIRONMENT-$(date +%Y%m%d-%H%M%S).tar.gz"
echo "[*] Création de l'archive..."

pushd "$DEPLOY_DIR" > /dev/null
tar czf "../$ARCHIVE_NAME" .
popd > /dev/null

echo "  [+] Archive créée: $ARCHIVE_NAME"

# Déployer sur le serveur
echo "[*] Déploiement sur $SERVER..."

# Copier l'archive
scp "$ARCHIVE_NAME" "${USER}@${SERVER}:${REMOTE_PATH}/"

# Se connecter et déployer
ssh "${USER}@${SERVER}" << EOF
set -e

cd "$REMOTE_PATH"

# Créer le répertoire si nécessaire
if [ ! -d "$REMOTE_PATH" ]; then
    sudo mkdir -p "$REMOTE_PATH"
    sudo chown $USER:$USER "$REMOTE_PATH"
fi

# Sauvegarder l'ancienne version si elle existe
if [ -d "$REMOTE_PATH/app" ]; then
    echo "[*] Sauvegarde de l'ancienne version..."
    BACKUP_DIR="$REMOTE_PATH.backup.\$(date +%Y%m%d-%H%M%S)"
    sudo mv "$REMOTE_PATH" "\$BACKUP_DIR" || true
    sudo mkdir -p "$REMOTE_PATH"
    sudo chown $USER:$USER "$REMOTE_PATH"
fi

# Extraire la nouvelle version
echo "[*] Extraction de l'archive..."
tar xzf "$ARCHIVE_NAME" -C "$REMOTE_PATH"
rm "$ARCHIVE_NAME"

# Créer l'environnement virtuel si nécessaire
if [ ! -d "$REMOTE_PATH/venv" ]; then
    echo "[*] Création de l'environnement virtuel..."
    python3 -m venv "$REMOTE_PATH/venv"
fi

# Installer/mettre à jour les dépendances
echo "[*] Installation des dépendances..."
source "$REMOTE_PATH/venv/bin/activate"
pip install --upgrade pip
pip install -r "$REMOTE_PATH/requirements.txt"

# Initialiser la base de données si nécessaire
echo "[*] Vérification de la base de données..."
python3 << PYTHON_EOF
from pathlib import Path
import sys
sys.path.insert(0, '$REMOTE_PATH')
from app.models.email import Base
from app.models.response import Base as ResponseBase
from sqlalchemy import create_engine
import yaml

with open('$REMOTE_PATH/config/config.yaml', 'r') as f:
    config = yaml.safe_load(f)
db_url = config.get('database', {}).get('url', 'sqlite:///mailpilot.db')
engine = create_engine(db_url)
Base.metadata.create_all(engine)
ResponseBase.metadata.create_all(engine)
print('Base de données initialisée')
PYTHON_EOF

echo "[*] Déploiement terminé!"
echo ""
echo "Pour démarrer l'application:"
echo "  cd $REMOTE_PATH"
echo "  source venv/bin/activate"
echo "  celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4 &"
echo "  python app.py"
EOF

# Nettoyer
echo "[*] Nettoyage..."
rm -rf "$DEPLOY_DIR"
rm -f "$ARCHIVE_NAME"

echo ""
echo "=== Déploiement terminé ==="
echo ""
echo "Prochaines étapes sur $SERVER :"
echo "1. Configurer config/config.yaml avec les identifiants"
echo "2. Démarrer Redis: redis-server"
echo "3. Démarrer Celery: celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4"
echo "4. Démarrer l'app: python app.py"
