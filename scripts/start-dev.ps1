# Script pour démarrer l'environnement de développement MailPilot
# Usage: .\scripts\start-dev.ps1

$ErrorActionPreference = 'Stop'

Write-Host "=== Démarrage MailPilot - Environnement de développement ===" -ForegroundColor Cyan
Write-Host ""

$script:cleanupDone = $false
$script:celeryShellPid = $null

# Vérifier que l'environnement virtuel existe
if (-not (Test-Path "venv")) {
    Write-Host "[!] Environnement virtuel non trouvé" -ForegroundColor Red
    Write-Host "    Exécutez d'abord: .\scripts\setup-dev.ps1" -ForegroundColor Yellow
    exit 1
}

# Activer l'environnement virtuel
Write-Host "[*] Activation de l'environnement virtuel..." -ForegroundColor Blue
& "venv\Scripts\activate.ps1"

# Vérifier Redis (local ou distant selon la config)
Write-Host "[*] Vérification de Redis..." -ForegroundColor Blue

# Charger la configuration pour vérifier l'URL Redis
$redisUrl = "redis://localhost:6379/0"
if (Test-Path "config\config.yaml") {
    try {
        $configContent = Get-Content "config\config.yaml" -Raw
        if ($configContent -match "broker_url:\s*(redis://[^\s]+)") {
            $redisUrl = $matches[1]
            Write-Host "  [*] Configuration Redis: $redisUrl" -ForegroundColor Gray
        }
    } catch {
        # Ignorer les erreurs de parsing
    }
}

$redisRunning = $false
$redisHost = "localhost"
$redisPort = 6379

# Extraire host et port de l'URL Redis
if ($redisUrl -match "redis://([^:]+):(\d+)/(\d+)") {
    $redisHost = $matches[1]
    $redisPort = $matches[2]
    $redisDb = $matches[3]
}

# Tester la connexion Redis
try {
    # Essayer avec redis-cli si disponible
    if ($redisHost -eq "localhost" -or $redisHost -eq "127.0.0.1") {
        $redisTest = redis-cli ping 2>&1
        if ($LASTEXITCODE -eq 0 -and $redisTest -eq "PONG") {
            Write-Host "  [+] Redis local est actif" -ForegroundColor Green
            $redisRunning = $true
        } else {
            # Essayer via WSL
            try {
                $wslTest = wsl redis-cli ping 2>&1
                if ($wslTest -like "*PONG*") {
                    Write-Host "  [+] Redis est actif (via WSL)" -ForegroundColor Green
                    $redisRunning = $true
                }
            } catch {
                # WSL non disponible
            }
        }
    } else {
        # Redis distant - tester la connexion réseau
        Write-Host "  [*] Test de connexion à Redis distant (${redisHost}:${redisPort})..." -ForegroundColor Gray
        try {
            $tcpClient = New-Object System.Net.Sockets.TcpClient
            $connect = $tcpClient.BeginConnect($redisHost, $redisPort, $null, $null)
            $wait = $connect.AsyncWaitHandle.WaitOne(2000, $false)
            if ($wait) {
                $tcpClient.EndConnect($connect)
                Write-Host "  [+] Connexion à Redis distant réussie" -ForegroundColor Green
                $redisRunning = $true
            } else {
                throw "Timeout"
            }
            $tcpClient.Close()
        } catch {
            Write-Host "  [!] Impossible de se connecter à Redis distant" -ForegroundColor Yellow
        }
    }
} catch {
    # redis-cli non disponible
}

if (-not $redisRunning) {
    Write-Host "  [!] Redis ne répond pas" -ForegroundColor Yellow
    if ($redisHost -ne "localhost" -and $redisHost -ne "127.0.0.1") {
        Write-Host "     Redis configuré: $redisUrl" -ForegroundColor Cyan
        Write-Host "     Vérifie que node13.lan est accessible et que Redis y tourne" -ForegroundColor Gray
    } else {
        Write-Host "     Options pour démarrer Redis:" -ForegroundColor Cyan
        Write-Host "       1. WSL: wsl redis-server" -ForegroundColor Gray
        Write-Host "       2. Docker: docker run -d -p 6379:6379 redis" -ForegroundColor Gray
        Write-Host "       3. Windows natif: Installer Redis pour Windows" -ForegroundColor Gray
    }
    Write-Host ""
    $continue = Read-Host "Continuer quand même? (o/N)"
    if ($continue -ne 'o' -and $continue -ne 'O') {
        Write-Host "[*] Démarrage annulé" -ForegroundColor Red
        exit 1
    }
}

# Vérifier la configuration
Write-Host "[*] Vérification de la configuration..." -ForegroundColor Blue
if (-not (Test-Path "config\config.yaml")) {
    Write-Host "  [!] config.yaml non trouvé" -ForegroundColor Yellow
    if (Test-Path "config\config.dev.yaml") {
        Write-Host "  [*] Copie de config.dev.yaml vers config.yaml..." -ForegroundColor Blue
        Copy-Item "config\config.dev.yaml" "config\config.yaml"
        Write-Host "  [+] Configuration copiée" -ForegroundColor Green
        Write-Host "  [!] N'oublie pas d'éditer config.yaml avec tes identifiants!" -ForegroundColor Yellow
    } else {
        Write-Host "  [!] config.dev.yaml non trouvé non plus" -ForegroundColor Red
        exit 1
    }
}

# Créer les répertoires nécessaires
Write-Host "[*] Vérification des répertoires..." -ForegroundColor Blue
New-Item -ItemType Directory -Path "logs" -Force | Out-Null
Write-Host "  [+] logs/" -ForegroundColor Green

# Définir la variable d'environnement
$env:MAILPILOT_ENV = "dev"

# Fonction pour nettoyer les processus à l'arrêt
function Cleanup {
    if ($script:cleanupDone) {
        return
    }
    $script:cleanupDone = $true

    Write-Host ""
    Write-Host "[*] Arrêt des processus..." -ForegroundColor Yellow

    # Arrêter le PowerShell Celery (le plus fiable)
    if ($script:celeryShellPid) {
        try {
            Write-Host "  [*] Arrêt du terminal Celery (PID: $script:celeryShellPid)..." -ForegroundColor Gray
            Stop-Process -Id $script:celeryShellPid -Force -ErrorAction SilentlyContinue
        } catch {
            # Ignorer
        }
    }
    
    # Arrêter Celery si en cours
    $celeryProcess = Get-Process -Name "python" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -like "*celery*" -or $_.MainWindowTitle -like "*celery*"
    }
    if ($celeryProcess) {
        Write-Host "  [*] Arrêt de Celery..." -ForegroundColor Gray
        Stop-Process -Id $celeryProcess.Id -Force -ErrorAction SilentlyContinue
    }
    
    # Arrêter Flask si en cours
    $flaskProcess = Get-Process -Name "python" -ErrorAction SilentlyContinue | Where-Object {
        $_.CommandLine -like "*app.py*"
    }
    if ($flaskProcess) {
        Write-Host "  [*] Arrêt de Flask..." -ForegroundColor Gray
        Stop-Process -Id $flaskProcess.Id -Force -ErrorAction SilentlyContinue
    }
    
    Write-Host "  [+] Processus arrêtés" -ForegroundColor Green
}

# Enregistrer le handler pour Ctrl+C
[Console]::TreatControlCAsInput = $false
$null = Register-EngineEvent PowerShell.Exiting -Action { Cleanup }
$null = Register-ObjectEvent -InputObject ([Console]) -EventName CancelKeyPress -Action {
    try { $eventArgs.Cancel = $true } catch {}
    try { Cleanup } catch {}
    try { exit } catch {}
}

# Démarrer Celery Worker dans un nouveau terminal
Write-Host "[*] Démarrage de Celery Worker..." -ForegroundColor Blue
Write-Host "    (Dans un nouveau terminal PowerShell)" -ForegroundColor Gray

$celeryScript = Join-Path $PSScriptRoot "start-celery.ps1"
$celeryJob = Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$PWD'; .\venv\Scripts\activate.ps1; `$env:MAILPILOT_ENV='dev'; celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4" -PassThru

if ($celeryJob) {
    $script:celeryShellPid = $celeryJob.Id
    Write-Host "  [+] Celery Worker démarré (PID: $($celeryJob.Id))" -ForegroundColor Green
    Start-Sleep -Seconds 2  # Attendre un peu que Celery démarre
} else {
    Write-Host "  [!] Impossible de démarrer Celery" -ForegroundColor Yellow
    Write-Host "     Tu peux le démarrer manuellement dans un autre terminal:" -ForegroundColor Gray
    Write-Host "     .\scripts\start-celery.ps1" -ForegroundColor Gray
}

# Démarrer l'application Flask
Write-Host ""
Write-Host "[*] Démarrage de l'application Flask..." -ForegroundColor Blue
Write-Host "    Application accessible sur: http://localhost:5000" -ForegroundColor Cyan
Write-Host "    (Appuyez sur Ctrl+C pour arrêter)" -ForegroundColor Gray
Write-Host ""

try {
    # Lancer l'application
    python app.py
} catch {
    Write-Host ""
    Write-Host "[!] Erreur lors du démarrage: $_" -ForegroundColor Red
    Cleanup
    exit 1
} finally {
    Cleanup
}
