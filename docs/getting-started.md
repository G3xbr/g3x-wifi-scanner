# Guia de início — G3x Wifi Scanner

## 1. Requisitos

- Windows 10/11
- Python 3.11+
- ESP32 clássico com cabo USB (modo real)
- Roteador WiFi 2,4 GHz na mesma sala

## 2. Instalação

```powershell
.\scripts\setup.ps1
```

Isso cria `.venv/`, instala o pacote `g3x-wifi-scanner` e o PlatformIO.

## 3. Modo simulado (sem hardware)

```powershell
.\scripts\run.ps1 -Source simulated
```

Abra http://127.0.0.1:8765 — badge **SIMULADO**.

## 4. Modo real

1. Copie `firmware/src/wifi_secrets.h.example` para `wifi_secrets.h`
2. Preencha SSID e senha da sua rede 2,4 GHz
3. `.\scripts\flash-firmware.ps1 -SerialPort COM3`
4. `.\scripts\run.ps1 -Source serial -SerialPort COM3`

## 5. Primeira calibração

1. Saia do cômodo ou fique imóvel longe do link roteador↔ESP32
2. Clique **Calibrar sala vazia** na UI (ou POST `/api/calibrate`)
3. Aguarde conclusão — baseline salvo em `~/.g3x-wifi-scanner/`

## 6. APIs úteis

| Endpoint | Descrição |
|----------|-----------|
| `GET /api/health` | Status do pipeline |
| `GET /api/events?limit=20` | Chegadas e saídas |
| `GET /api/history/summary` | Resumo SQLite |
| `WS /ws/sensing` | Frames em tempo real |

## 7. Limitações honestas

Com um único link AP→ESP32, o sistema detecta **perturbação no canal**, não coordenadas físicas. Mesa vs cama no mesmo quarto podem parecer iguais. Veja [calibration.md](calibration.md).
