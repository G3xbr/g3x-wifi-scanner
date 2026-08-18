$ErrorActionPreference = "Continue"

Write-Host "=== G3x Wifi Scanner — Hardware Check ===" -ForegroundColor Cyan

Write-Host "`n[ESP32 / COM]"
Get-PnpDevice -PresentOnly |
    Where-Object { $_.FriendlyName -match "CP210|CH340|USB.*Serial|Espressif" } |
    Format-Table Status, Class, FriendlyName -AutoSize

Write-Host "`n[WiFi USB]"
Get-NetAdapter |
    Where-Object { $_.InterfaceDescription -match "8812BU|Wireless|Wi-Fi" } |
    Format-Table Name, InterfaceDescription, Status, MacAddress -AutoSize

Write-Host "`n[Ligga]"
$raw = netsh wlan show networks mode=bssid
$raw | Select-String -Pattern "SSID \d+ : ligga|BSSID|Sinal|Signal|Canal|Channel" |
    Select-Object -First 40

Write-Host "`n[Serviço WLAN]"
Get-Service wlansvc | Format-Table Status, StartType, Name -AutoSize

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (Test-Path $Python) {
    Write-Host "`n[Serial probe]"
    $Probe = Join-Path $env:TEMP "g3x-serial-probe.py"
    @'
import serial
try:
    port = serial.Serial("COM3", 115200, timeout=.2)
    print("COM3: OK")
    port.close()
except Exception as exc:
    print("COM3: FALHA:", exc)
'@ | Set-Content -Path $Probe -Encoding UTF8
    & $Python $Probe
}
