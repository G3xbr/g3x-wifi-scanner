param(
    [string]$SerialPort = "COM3",
    [switch]$BuildOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Python = Join-Path $Root ".venv\Scripts\python.exe"
$Firmware = Join-Path $Root "firmware"

if (-not (Test-Path $Python)) {
    & (Join-Path $Root "scripts\setup.ps1")
}

Write-Host "Compilando firmware ESP32 clássico..." -ForegroundColor Cyan
Push-Location $Firmware
try {
    & $Python -m platformio run
    if ($LASTEXITCODE -ne 0) { throw "Build do firmware falhou." }
    if (-not $BuildOnly) {
        Write-Host "Gravando em $SerialPort..." -ForegroundColor Yellow
        & $Python -m platformio run --target upload --upload-port $SerialPort
        if ($LASTEXITCODE -ne 0) { throw "Flash falhou." }
        Write-Host "Firmware gravado. Configure wifi_secrets.h antes do flash, se necessario." -ForegroundColor Green
    }
} finally {
    Pop-Location
}
