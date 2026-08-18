# G3x Wifi Scanner

Detecção de **presença e movimento** via WiFi CSI — dashboard 3D local, sem câmera.

O G3x Wifi Scanner usa um ESP32 como sensor de perturbação no canal WiFi entre o roteador e o receptor. O PC processa os frames CSI, estima ocupação e exibe um volume 3D honesto (blob RF, não esqueleto humano).

## O que é / o que não é

| É | Não é |
|---|--------|
| Presença e movimento no ambiente | Posição anatômica ou esqueleto |
| Processamento 100% local | Serviço em nuvem |
| Open-source / DIY | Produto comercial fechado |
| Visualização 3D de perturbação RF | Câmera ou radar mmWave |

## Hardware suportado

| Peça | Papel |
|------|--------|
| Roteador 2,4 GHz | Iluminador WiFi |
| ESP32 clássico (D0WD, 4 MB) | Sensor CSI via serial |
| Adaptador WiFi USB (opcional) | Scan RSSI auxiliar |
| PC Windows + Python 3.11+ | Backend + UI |

> Firmware RuView para ESP32-S3/C6 **não** é compatível com ESP32 clássico.

## Início rápido

```powershell
git clone <seu-repo> g3x-wifi-scanner
cd g3x-wifi-scanner

# Ambiente
.\scripts\setup.ps1

# Demo sem hardware
.\scripts\run.ps1 -Source simulated
```

Abra: http://127.0.0.1:8765

### Hardware real

```powershell
# 1. Copie firmware/src/wifi_secrets.h.example → wifi_secrets.h e configure sua rede
# 2. Grave o firmware
.\scripts\flash-firmware.ps1 -SerialPort COM3

# 3. Inicie o backend
.\scripts\run.ps1 -Source serial -SerialPort COM3
```

### Variáveis de ambiente (opcional)

| Variável | Descrição |
|----------|-----------|
| `G3X_SCANNER_RSSI_SSIDS` | SSIDs para scan RSSI (ex: `minha-rede-2g`) |
| `G3X_SCANNER_SERIAL_PORT` | Porta COM do ESP32 |
| `G3X_SCANNER_PORT` | Porta HTTP (padrão 8765) |

Dados locais: `%USERPROFILE%\.g3x-wifi-scanner\`

## Documentação

- [Guia de início](docs/getting-started.md)
- [Hardware](docs/hardware.md)
- [Calibração](docs/calibration.md)
- [Aprendizado contínuo](docs/continuous-learning.md)
- [Roadmap interno](docs/dev/ROADMAP.md)

## Estrutura

```
g3x-wifi-scanner/
├── firmware/           ESP32 PlatformIO
├── src/g3x_wifi_scanner/  Backend Python
├── ui/                 Dashboard Three.js
├── tests/
├── scripts/
└── docs/
```

## Licença

MIT — veja [LICENSE](LICENSE). Three.js: [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
