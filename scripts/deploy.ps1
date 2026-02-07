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
        Write-Host "[*] Continuation automatique..." -ForegroundColor Gray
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
$archiveName = "MailPilot-$Environment-$(Get-Date -Format 'yyyyMMdd-HHmmss').tar.gz"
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
    
    # Se connecter et déployer (commandes séparées pour éviter les problèmes CRLF)
    $archiveBasename = Split-Path $archiveName -Leaf
    $deployCommands = @"
cd ${RemotePath} || exit 1
if [ ! -d "${RemotePath}" ]; then sudo mkdir -p ${RemotePath} && sudo chown ${User}:${User} ${RemotePath}; fi
if [ -d "${RemotePath}/app" ]; then echo "[*] Sauvegarde..."; sudo mv ${RemotePath} ${RemotePath}.backup.`$(date +%Y%m%d-%H%M%S); fi
echo "[*] Extraction..."; tar xzf ${archiveBasename} -C ${RemotePath} && rm ${archiveBasename}
if [ ! -d "${RemotePath}/venv" ]; then echo "[*] Création venv..."; python3 -m venv ${RemotePath}/venv; fi
echo "[*] Installation dépendances..."; source ${RemotePath}/venv/bin/activate && pip install --upgrade pip && pip install -r ${RemotePath}/requirements.txt
echo "[*] Vérification BDD..."; python3 -c "import sys; sys.path.insert(0, '${RemotePath}'); from app.models.email import Base; from app.models.response import Base as ResponseBase; from sqlalchemy import create_engine; import yaml; f=open('${RemotePath}/config/config.yaml'); c=yaml.safe_load(f); f.close(); e=create_engine(c.get('database',{}).get('url','sqlite:///mailpilot.db')); Base.metadata.create_all(e); ResponseBase.metadata.create_all(e); print('BDD OK')"
echo "[*] Déploiement terminé!"
"@
    ssh "${User}@${Server}" $deployCommands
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
