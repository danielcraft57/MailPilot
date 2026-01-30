# Script de configuration pour l'environnement de développement
# Usage: .\scripts\setup-dev.ps1

$ErrorActionPreference = 'Stop'

Write-Host "=== Configuration MailPilot - Développement ===" -ForegroundColor Cyan
Write-Host ""

# Vérifier Python
Write-Host "[*] Vérification de Python..." -ForegroundColor Blue
$pythonVersion = python --version 2>&1
if ($LASTEXITCODE -ne 0) {
    Write-Host "[!] Python n'est pas installé ou pas dans le PATH" -ForegroundColor Red
    exit 1
}
Write-Host "  [+] $pythonVersion" -ForegroundColor Green

# Créer l'environnement virtuel
Write-Host "[*] Création de l'environnement virtuel..." -ForegroundColor Blue
if (Test-Path "venv") {
    Write-Host "  [!] L'environnement virtuel existe déjà" -ForegroundColor Yellow
    $recreate = Read-Host "Le recréer? (o/N)"
    if ($recreate -eq 'o' -or $recreate -eq 'O') {
        Remove-Item -Recurse -Force venv
        python -m venv venv
        Write-Host "  [+] Environnement virtuel recréé" -ForegroundColor Green
    }
} else {
    python -m venv venv
    Write-Host "  [+] Environnement virtuel créé" -ForegroundColor Green
}

# Activer et installer les dépendances
Write-Host "[*] Installation des dépendances..." -ForegroundColor Blue
& "venv\Scripts\activate.ps1"
pip install --upgrade pip

# Utiliser requirements-windows.txt si disponible, sinon requirements.txt
if (Test-Path "requirements-windows.txt") {
    pip install -r requirements-windows.txt
    Write-Host "  [+] Dépendances Windows installées" -ForegroundColor Green
} else {
    pip install -r requirements.txt
    Write-Host "  [+] Dépendances installées" -ForegroundColor Green
}

# Copier la configuration dev
Write-Host "[*] Configuration de l'environnement..." -ForegroundColor Blue
if (Test-Path "config\config.dev.yaml") {
    if (-not (Test-Path "config\config.yaml")) {
        Copy-Item "config\config.dev.yaml" "config\config.yaml"
        Write-Host "  [+] Configuration dev copiée" -ForegroundColor Green
    } else {
        Write-Host "  [!] config.yaml existe déjà, non écrasé" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [!] config.dev.yaml non trouvé" -ForegroundColor Yellow
}

# Vérifier WSL
Write-Host "[*] Vérification de WSL..." -ForegroundColor Blue
if (Get-Command wsl -ErrorAction SilentlyContinue) {
    $wslDistros = wsl -l -q
    if ($wslDistros) {
        Write-Host "  [+] WSL disponible" -ForegroundColor Green
        Write-Host "  Distributions disponibles:" -ForegroundColor Cyan
        foreach ($distro in $wslDistros) {
            Write-Host "    - $distro" -ForegroundColor Gray
        }
    } else {
        Write-Host "  [!] WSL installé mais aucune distribution trouvée" -ForegroundColor Yellow
    }
} else {
    Write-Host "  [!] WSL non installé (optionnel pour OSINT)" -ForegroundColor Yellow
}

# Vérifier Redis
Write-Host "[*] Vérification de Redis..." -ForegroundColor Blue
if (Get-Command redis-server -ErrorAction SilentlyContinue) {
    Write-Host "  [+] Redis disponible" -ForegroundColor Green
} else {
    Write-Host "  [!] Redis non trouvé dans le PATH" -ForegroundColor Yellow
    Write-Host "     Options:" -ForegroundColor Cyan
    Write-Host "     1. Installer Redis via WSL" -ForegroundColor Gray
    Write-Host "     2. Utiliser Docker: docker run -d -p 6379:6379 redis" -ForegroundColor Gray
    Write-Host "     3. Installer Redis pour Windows" -ForegroundColor Gray
}

# Créer les répertoires nécessaires
Write-Host "[*] Création des répertoires..." -ForegroundColor Blue
New-Item -ItemType Directory -Path "logs" -Force | Out-Null
Write-Host "  [+] logs/" -ForegroundColor Green

# Générer une clé secrète si nécessaire
Write-Host "[*] Génération de la clé secrète..." -ForegroundColor Blue
$secretKey = python -c "import secrets; print(secrets.token_hex(16))"
Write-Host "  Clé générée: $secretKey" -ForegroundColor Gray
Write-Host "  (À ajouter dans config/config.yaml)" -ForegroundColor Yellow

# Initialiser la base de données
Write-Host "[*] Initialisation de la base de données..." -ForegroundColor Blue
python -c @"
from pathlib import Path
import sys
sys.path.insert(0, str(Path.cwd()))
from app.models.email import Base
from app.models.response import Base as ResponseBase
from sqlalchemy import create_engine
import yaml

config_path = Path('config/config.yaml')
if config_path.exists():
    with open(config_path, 'r') as f:
        config = yaml.safe_load(f)
    db_url = config.get('database', {}).get('url', 'sqlite:///mailpilot-dev.db')
else:
    db_url = 'sqlite:///mailpilot-dev.db'

engine = create_engine(db_url)
Base.metadata.create_all(engine)
ResponseBase.metadata.create_all(engine)
print('Base de données initialisée')
"@

Write-Host "  [+] Base de données initialisée" -ForegroundColor Green

Write-Host ""
Write-Host "=== Configuration terminée ===" -ForegroundColor Green
Write-Host ""
Write-Host "Prochaines étapes:" -ForegroundColor Cyan
Write-Host "1. Éditer config/config.yaml avec tes identifiants" -ForegroundColor Yellow
Write-Host "2. Configurer WSL si nécessaire (pour OSINT)" -ForegroundColor Yellow
Write-Host "3. Démarrer Redis" -ForegroundColor Yellow
Write-Host "4. Démarrer Celery: .\scripts\start-celery.ps1" -ForegroundColor Yellow
Write-Host "5. Démarrer l'app: python app.py" -ForegroundColor Yellow
