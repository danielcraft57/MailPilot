# Script pour démarrer Celery Worker - PowerShell
# Usage: .\scripts\start-celery.ps1

$ErrorActionPreference = 'Stop'

Write-Host "=== Démarrage Celery Worker ===" -ForegroundColor Cyan
Write-Host ""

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
}

# Tester la connexion Redis
try {
    if ($redisHost -eq "localhost" -or $redisHost -eq "127.0.0.1") {
        # Redis local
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
        Write-Host "     Vérifie que $redisHost est accessible et que Redis y tourne" -ForegroundColor Gray
    } else {
        Write-Host "     Démarrez Redis avant de continuer" -ForegroundColor Yellow
        Write-Host "     Options:" -ForegroundColor Cyan
        Write-Host "       - WSL: wsl redis-server" -ForegroundColor Gray
        Write-Host "       - Docker: docker run -d -p 6379:6379 redis" -ForegroundColor Gray
    }
    Write-Host ""
    $continue = Read-Host "Continuer quand même? (o/N)"
    if ($continue -ne 'o' -and $continue -ne 'O') {
        exit 1
    }
}

# Démarrer Celery
Write-Host "[*] Démarrage de Celery Worker..." -ForegroundColor Blue
Write-Host "    (Appuyez sur Ctrl+C pour arrêter)" -ForegroundColor Gray
Write-Host ""

celery -A celery_app worker --loglevel=info --pool=threads --concurrency=4
