# Hardware — G3x Wifi Scanner

## Arquitetura RF

```text
Roteador 2,4 GHz ──RF──> ESP32 CSI ──USB serial──┐
                                                  ├─> PC (Python) ──> Browser
Redes vizinhas ──RSSI──> Adaptador USB (opcional) ┘
```

## ESP32

- **Suportado:** ESP32 clássico (ex.: ESP32-D0WD-V3, 4 MB flash, CP2102)
- **Não suportado:** ESP32-S3/C6 com binários RuView prontos
- Firmware: [`firmware/`](../firmware/) — PlatformIO, Arduino + CSI callback
- Baud serial: 115200
- Filtro BSSID: apenas frames do AP associado (reduz ruído)

## Posicionamento recomendado

- ESP32 **longe** do roteador, pessoas **entre** os dois
- Evitar ESP32 colado no roteador
- Porta aberta/fechada altera o baseline — calibração deve ser com porta na posição habitual

## Adaptador WiFi USB (opcional)

Scan RSSI via `netsh` no Windows. Configure SSIDs alvo:

```powershell
$env:G3X_SCANNER_RSSI_SSIDS = "minha-rede-2g,outra-rede"
.\scripts\run.ps1
```

## Checklist

```powershell
.\scripts\check-hardware.ps1
```

Verifica Python, venv, PlatformIO e portas COM.
