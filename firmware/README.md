# Firmware G3x Wifi Scanner — ESP32 clássico

PlatformIO target `esp32dev`, CSI JSONL pela serial.

## Configuração WiFi

```powershell
copy src\wifi_secrets.h.example src\wifi_secrets.h
# Edite SSID e senha da sua rede 2,4 GHz
```

`wifi_secrets.h` está no `.gitignore` — nunca commite senhas.

## Build e flash

```powershell
cd firmware
..\..\.venv\Scripts\python.exe -m platformio run
..\..\.venv\Scripts\python.exe -m platformio run -t upload --upload-port COM3
```

Ou na raiz do projeto: `.\scripts\flash-firmware.ps1 -SerialPort COM3`

## Versão

Definida em `platformio.ini` → `G3X_FIRMWARE_VERSION` (atual: 0.2.0).

Boot serial emite JSON: `{"type":"boot","name":"G3x Wifi Scanner",...}`
