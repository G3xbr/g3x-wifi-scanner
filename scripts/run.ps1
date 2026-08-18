param(
    [ValidateSet("auto", "serial", "simulated")]
    [string]$Source = "auto",
    [string]$SerialPort = "COM3",
    [int]$Port = 8765
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Python = Join-Path $Root ".venv\Scripts\python.exe"

if (-not (Test-Path $Python)) {
    Write-Host "Ambiente ausente; executando setup..." -ForegroundColor Yellow
    & (Join-Path $Root "scripts\setup.ps1")
}

Write-Host "G3x Wifi Scanner: http://127.0.0.1:$Port" -ForegroundColor Cyan
Write-Host "Fonte solicitada: $Source | Serial: $SerialPort"
& $Python -m g3x_wifi_scanner --source $Source --serial-port $SerialPort --port $Port
