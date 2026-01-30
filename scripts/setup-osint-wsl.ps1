# Installation des outils OSINT dans WSL (Kali)
# Usage: .\scripts\setup-osint-wsl.ps1
# Encodage: UTF-8. Si mojibake: sauvegarder en UTF-8 sans BOM.

$ErrorActionPreference = "Stop"
if ($PSVersionTable.PSVersion.Major -ge 6) { $OutputEncoding = [System.Text.Encoding]::UTF8 }

Write-Host "=== OSINT tools in WSL (kali-linux) ===" -ForegroundColor Cyan
Write-Host ""

if (-not (Get-Command wsl -ErrorAction SilentlyContinue)) {
    Write-Host "[!] WSL not installed." -ForegroundColor Red
    exit 1
}

$distros = wsl -l -q 2>$null
if ($distros -notcontains "kali-linux") {
    Write-Host "[!] Distro kali-linux not found." -ForegroundColor Red
    exit 1
}

Write-Host "[+] WSL + kali-linux OK" -ForegroundColor Green

$inner = Join-Path $PSScriptRoot "setup-osint-wsl-inner.sh"
if (-not (Test-Path $inner)) {
    Write-Host "[!] setup-osint-wsl-inner.sh introuvable." -ForegroundColor Red
    exit 1
}

# Copie en LF pour WSL (evite $'\r': command not found sous Linux)
$content = [System.IO.File]::ReadAllText($inner, [System.Text.Encoding]::UTF8)
$content = $content.Replace("`r`n", "`n").Replace("`r", "`n")
$tempFile = Join-Path $env:TEMP "mailpilot-osint-inner.sh"
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[System.IO.File]::WriteAllText($tempFile, $content, $utf8NoBom)

$full = (Resolve-Path -LiteralPath $tempFile).Path
$drive = $full.Substring(0, 1).ToLower()
$rest = $full.Substring(2).Replace('\', '/')
$wslPath = "/mnt/$drive/$rest"

Write-Host "[*] Running install in kali-linux (can take several minutes)..." -ForegroundColor Blue
wsl -d kali-linux bash $wslPath

Write-Host ""
Write-Host "=== OSINT WSL setup done ===" -ForegroundColor Green
