$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"

Write-Host "G3x Wifi Scanner - preparando ambiente" -ForegroundColor Cyan

if (-not (Test-Path $Python)) {
    python -m venv $Venv
}

& $Python -m pip install --upgrade pip
& $Python -m pip install -e "${Root}[dev]" platformio

Write-Host ""
Write-Host "Ambiente pronto." -ForegroundColor Green
Write-Host "Execute: .\scripts\run.ps1"
Write-Host "Firmware: .\scripts\flash-firmware.ps1"
