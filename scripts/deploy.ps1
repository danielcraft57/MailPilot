# Script de déploiement MailPilot - PowerShell
# Usage: .\scripts\deploy.ps1 [dev|prod] [node15.lan]

param(
    [Parameter(Mandatory=$false)]
    [ValidateSet('dev', 'prod')]
    [string]$Environment = 'prod',
    
    [Parameter(Mandatory=$false)]
    [string]$Server = 'node15.lan',
    
    [Parameter(Mandatory=$false)]
    [string]$User = 'pi',
    
    [Parameter(Mandatory=$false)]
    [string]$RemotePath = '/opt/mailpilot'
)

$ErrorActionPreference = 'Stop'

Write-Host "=== Déploiement MailPilot ===" -ForegroundColor Cyan
Write-Host "Environnement: $Environment" -ForegroundColor Yellow
Write-Host "Serveur: $Server" -ForegroundColor Yellow
Write-Host "Chemin distant: $RemotePath" -ForegroundColor Yellow
Write-Host ""

# Vérifier que le projet est dans un état propre
Write-Host "[*] Vérification de l'état du projet..." -ForegroundColor Blue
if (Test-Path ".git") {
    $status = git status --porcelain
    if ($status) {
        Write-Host "[!] Attention: Des modifications non commitées détectées" -ForegroundColor Yellow
        $continue = Read-Host "Continuer quand même? (o/N)"
        if ($continue -ne 'o' -and $continue -ne 'O') {
            Write-Host "[*] Déploiement annulé" -ForegroundColor Red
            exit 1
        }
    }
}

# Créer le répertoire de déploiement local
$deployDir = "deploy"
if (Test-Path $deployDir) {
    Remove-Item -Recurse -Force $deployDir
}
New-Item -ItemType Directory -Path $deployDir | Out-Null

Write-Host "[*] Préparation des fichiers..." -ForegroundColor Blue

# Copier les fichiers nécessaires
$filesToCopy = @(
    'app',
    'config',
    'celery_app.py',
    'app.py',
    'requirements.txt',
    'README.md'
)

foreach ($item in $filesToCopy) {
    if (Test-Path $item) {
        Copy-Item -Recurse -Path $item -Destination "$deployDir\$item"
        Write-Host "  [+] $item" -ForegroundColor Green
    }
}

# Copier la configuration appropriée
$configSource = "config\config.$Environment.yaml"
if (Test-Path $configSource) {
    Copy-Item -Path $configSource -Destination "$deployDir\config\config.yaml"
    Write-Host "  [+] Configuration $Environment" -ForegroundColor Green
} else {
    Write-Host "  [!] Configuration $Environment non trouvée, utilisation de config.example.yaml" -ForegroundColor Yellow
    Copy-Item -Path "config\config.example.yaml" -Destination "$deployDir\config\config.yaml"
}

# Créer les répertoires nécessaires
New-Item -ItemType Directory -Path "$deployDir\logs" -Force | Out-Null
New-Item -ItemType Directory -Path "$deployDir\app\email_templates" -Force | Out-Null

# Exclure les fichiers inutiles
$excludePatterns = @(
    '__pycache__',
    '*.pyc',
    '*.pyo',
    '.git',
    'venv',
    'env',
    '.env',
    '*.db',
    '*.log',
    'deploy'
)

Write-Host "[*] Nettoyage des fichiers inutiles..." -ForegroundColor Blue
Get-ChildItem -Path $deployDir -Recurse | Where-Object {
    $exclude = $false
    foreach ($pattern in $excludePatterns) {
        if ($_.FullName -like "*$pattern*") {
            $exclude = $true
            break
        }
    }
    return $exclude
} | Remove-Item -Recurse -Force

# Créer l'archive
$archiveName = "mailpilot-$Environment-$(Get-Date -Format 'yyyyMMdd-HHmmss').tar.gz"
Write-Host "[*] Création de l'archive..." -ForegroundColor Blue

# Utiliser tar si disponible (WSL ou Git Bash)
$tarCmd = $null
if (Get-Command wsl -ErrorAction SilentlyContinue) {
    $tarCmd = "wsl"
} elseif (Get-Command tar -ErrorAction SilentlyContinue) {
    $tarCmd = "tar"
}

if ($tarCmd) {
    Push-Location $deployDir
    if ($tarCmd -eq "wsl") {
        wsl tar czf "../$archiveName" .
    } else {
        tar czf "../$archiveName" .
    }
    Pop-Location
    Write-Host "  [+] Archive créée: $archiveName" -ForegroundColor Green
} else {
    Write-Host "  [!] tar non disponible, déploiement direct..." -ForegroundColor Yellow
    $archiveName = $null
}

# Déployer sur le serveur
Write-Host "[*] Déploiement sur $Server..." -ForegroundColor Blue

if ($archiveName) {
    # Copier l'archive
    scp $archiveName "${User}@${Server}:${RemotePath}/"
    
    # Se connecter et déployer
    ssh "${User}@${Server}" @"
cd $RemotePath
if [ ! -d "$RemotePath" ]; then
    sudo mkdir -p $RemotePath
    sudo chown $User:$User $RemotePath
fi

# Sauvegarder l'ancienne version si elle existe
if [ -d "$RemotePath/app" ]; then
    echo "[*] Sauvegarde de l'ancienne version..."
    sudo mv $RemotePath $RemotePath.backup.\$(date +%Y%m%d-%H%M%S)
fi

# Extraire la nouvelle version
echo "[*] Extraction de l'archive..."
tar xzf $archiveName -C $RemotePath
rm $archiveName

# Créer l'environnement virtuel si nécessaire
if [ ! -d "$RemotePath/venv" ]; then
    echo "[*] Création de l'environnement virtuel..."
    python3 -m venv $RemotePath/venv
fi

# Installer/mettre à jour les dépendances
echo "[*] Installation des dépendances..."
source $RemotePath/venv/bin/activate
pip install --upgrade pip
pip install -r $RemotePath/requirements.txt

# Initialiser la base de données si nécessaire
echo "[*] Vérification de la base de données..."
python3 -c "
from pathlib import Path
import sys
sys.path.insert(0, '$RemotePath')
from app.models.email import Base
from app.models.response import Base as ResponseBase
from sqlalchemy import create_engine
import yaml

with open('$RemotePath/config/config.yaml', 'r') as f:
    config = yaml.safe_load(f)
db_url = config.get('database', {}).get('url', 'sqlite:///mailpilot.db')
engine = create_engine(db_url)
Base.metadata.create_all(engine)
ResponseBase.metadata.create_all(engine)
print('Base de données initialisée')
"

echo "[*] Déploiement terminé!"
echo ""
echo "Pour démarrer l'application:"
echo "  cd $RemotePath"
echo "  source venv/bin/activate"
echo "  celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4 &"
echo "  python app.py"
"@
} else {
    # Déploiement direct sans archive
    Write-Host "  [!] Déploiement direct (sans archive)..." -ForegroundColor Yellow
    rsync -avz --exclude '__pycache__' --exclude '*.pyc' --exclude '.git' --exclude 'venv' --exclude '*.db' --exclude '*.log' "$deployDir/" "${User}@${Server}:${RemotePath}/"
}

# Nettoyer
Write-Host "[*] Nettoyage..." -ForegroundColor Blue
Remove-Item -Recurse -Force $deployDir
if ($archiveName) {
    Remove-Item -Force $archiveName
}

Write-Host ""
Write-Host "=== Déploiement terminé ===" -ForegroundColor Green
Write-Host ""
Write-Host "Prochaines étapes sur $Server :" -ForegroundColor Cyan
Write-Host "1. Configurer config/config.yaml avec les identifiants" -ForegroundColor Yellow
Write-Host "2. Démarrer Redis: redis-server" -ForegroundColor Yellow
Write-Host "3. Démarrer Celery: celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4" -ForegroundColor Yellow
Write-Host "4. Démarrer l'app: python app.py" -ForegroundColor Yellow
