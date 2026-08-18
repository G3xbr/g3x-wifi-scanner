# G3X Sense — Documentação do sistema

**Scanner 3D via WiFi** próprio, inspirado no RuView, otimizado para os equipamentos e a rede da casa G3X.

| Campo | Valor |
|-------|--------|
| Pasta do projeto | `G3x Wifi/g3x-sense/` |
| Referência | `G3x Wifi/RuView/` (estudo / reaproveitamento seletivo) |
| Data deste doc | 2026-08-16 |
| Status | Fase 0 — planejamento |

---

## 1. Objetivo

Criar um sistema que:

1. Usa o **WiFi da Ligga** como iluminador de rádio.
2. Captura **CSI** (e/ou RSSI) com o **ESP32** e o **adaptador Realtek**.
3. Processa no **PC** presença e movimento.
4. Mostra no browser um **gráfico 3D** (ocupação / “fantasma” / heatmap) — sem câmera.

**Não é** o RuView completo (DensePose 17 keypoints, mesh ESP32-S3, Home Assistant).  
**É** um produto menor, honesto e afinado ao que temos hoje.

---

## 2. Inventário de hardware e rede

### 2.1 O que temos

| Equipamento | Detalhe | Papel no G3X Sense |
|-------------|---------|-------------------|
| **Ligga** Huawei EG8145X6-10 | `192.168.18.1`, GPON, WiFi dual-band (`ligga2` / `ligga5`) | **Iluminador principal** |
| **ESP32-D0WD-V3** rev 3.1 | COM3, flash 4 MB, MAC `b0:cb:d8:e9:a7:14`, softAP `ESP_E9A715` | **Sensor CSI** |
| **UGREEN CM493** | Realtek **8812BU** AC1300 USB | **Scan RSSI / descoberta de BSSID** |
| **PC Windows** | Ethernet `192.168.18.23`, Python 3.12, Node | Pipeline + UI 3D |
| **Twibis** | Existem fisicamente, **hoje fora da rede** | Ver §4 |

### 2.2 O que já validamos no terminal

- Login no painel Ligga (`Epuser`) — lista de clientes LAN.
- Driver CP210x instalado — ESP32 em **COM3**.
- `esptool flash-id`: chip **ESP32 clássico** (não S3) → firmware RuView **não** grava.
- Realtek 8812BU OK: `wlansvc` running, **51 redes**, `ligga2`/`ligga5` a ~100%.
- Sensing RuView UI rodou em modo **simulado** (`:3000` + `:8765`).

### 2.3 Limitações conhecidas

| Limite | Impacto |
|--------|---------|
| ESP32 clássico ≠ ESP32-S3 | Sem binário pronto RuView; usamos ESP-CSI / firmware próprio |
| Ligga sem API CSI | Só ilumina; não “vê” pessoas sozinho |
| Realtek sem CSI | Só RSSI (presença grosseira / calibração) |
| PC sem WiFi interno | Dependemos do UGREEN para scan no ar |

---

## 3. Arquitetura alvo

```
                    ┌─────────────────────┐
                    │  Ligga (AP WiFi)    │
                    │  iluminador RF      │
                    └─────────┬───────────┘
                              │ pacotes 2.4 / 5 GHz
          ┌───────────────────┼───────────────────┐
          ▼                   ▼                   ▼
   ┌─────────────┐    ┌──────────────┐    ┌──────────────┐
   │ ESP32 CSI   │    │ Realtek      │    │ (opcional)   │
   │ sensor      │    │ 8812BU RSSI  │    │ Twibi mesh   │
   │ COM3 / UDP  │    │ netsh scan   │    │ + iluminadores│
   └──────┬──────┘    └──────┬───────┘    └──────────────┘
          │                  │
          └────────┬─────────┘
                   ▼
          ┌────────────────┐
          │ PC — coletor   │
          │ features +     │
          │ presença       │
          └────────┬───────┘
                   ▼
          ┌────────────────┐
          │ UI Three.js    │
          │ sala 3D + blob │
          └────────────────┘
```

### 3.1 Papéis (não confundir)

| Componente | Iluminador? | Sensor? |
|------------|-------------|---------|
| Ligga | **Sim (principal)** | Não |
| Twibi (se ligados **na mesh**) | Sim (extra) | Não |
| Twibi só na tomada, **sem rede** | **Não** | Não |
| Realtek 8812BU | Só se gerar tráfego (secundário) | RSSI sim / CSI não |
| ESP32 | SoftAP opcional | **CSI sim** |

---

## 4. Respostas às dúvidas atuais

### 4.1 Twibi só na tomada, sem estar na rede — ajuda?

**Não (de forma útil).**

- Desligados da mesh/Ligga, em geral **não retransmitem** a rede `ligga2`/`ligga5`.
- Podem ficar mudos ou subir um SSID próprio de fábrica — canal/SSID **diferentes**, sem sincronia com o modem.
- O ESP32 alinhado à Ligga **não aproveita** esse RF como iluminador da mesma BSS.

**Para ajudar:** Twibis precisam estar **pareados/conectados** à rede Ligga (mesh ativo). Aí viram iluminadores extras (vários BSSIDs / melhor cobertura).

### 4.2 Modem Ligga a ~2 m do ESP32 — vai rodar bem?

**Roda, mas a geometria não é a ideal.**

| Distância AP ↔ ESP32 | Efeito típico |
|----------------------|---------------|
| Muito perto (~0–1 m) | LOS forte; pouca “sala” no caminho; movimento longe do cabo some |
| **~2 m (hoje)** | **Funciona** para presença perto do link; ainda limitado |
| Ideal (casa) | AP num canto, ESP32 **do outro lado** do cômodo; pessoas **no meio** |
| Longe demais (>8–10 m / muitas paredes) | CSI fraco / instável |

**Recomendação:**

1. Fase 1: testar como está (2 m) — provar pipeline.
2. Fase 2: afastar ESP32 (ex.: 4–8 m, linha com a sala no meio) **sem** mudar o software.
3. Manter PC no cabo; só o ESP32 muda de lugar (USB longo / fonte).

### 4.3 Ligga como iluminador vs Realtek

- **Iluminador principal = Ligga.**
- **Realtek** = mapa de redes + RSSI + opcionalmente gerar tráfego (ping) para **aumentar taxa de pacotes** que o ESP32 amostra — não substitui o modem.

### 4.4 Outros WiFi de vizinhos

- **Sim, como bônus**, se estiverem no **mesmo canal** que o ESP32 escuta.
- Canal diferente → invisíveis para o CSI daquele momento.
- Realtek ajuda a escolher canal/BSSID fortes (`ligga2`/`ligga5`).

---

## 5. O que reaproveitar do RuView

Análise da pasta `RuView/` — o que é útil para o G3X Sense **sem** copiar o monólito Rust/S3.

### 5.1 Alta utilidade (estudar / adaptar)

| Área RuView | Caminho | Uso no G3X Sense |
|-------------|---------|------------------|
| Pipeline RSSI + WS | `archive/v1/src/sensing/` (`ws_server.py`, `feature_extractor.py`, `classifier.py`, `rssi_collector.py`) | Base do coletor PC + JSON para UI |
| Campo de sinal → grid | `generate_signal_field()` em `ws_server.py` | Entrada do heatmap 3D |
| UI Sensing / Three.js | `ui/components/gaussian-splats.js`, `scene.js`, `signal-viz.js`, `SensingTab.js` | Referência visual 3D |
| Serviço sensing | `ui/services/sensing.service.js` | Contrato WS (presence, features, signal_field) |
| Conceito multi-AP | `v2/crates/wifi-densepose-wifiscan` | Quando houver Twibis na mesh / vários BSSIDs |
| Docs CSI / geometria | `docs/adr/` (ex. sensing, mesh, ESP32 audit) | Vocabulário e armadilhas |
| Provisionamento NVS | `firmware/esp32-csi-node/provision.py` | Ideia de config WiFi sem reflash (adaptar p/ nosso firmware) |
| UI simulado | `ui/` + mock | Prototipar 3D antes do CSI real |

### 5.2 Baixa utilidade agora (adiar)

| Área | Motivo |
|------|--------|
| Firmware `esp32-csi-node` release_bins (S3/C6) | Chip incompatível com D0WD-V3 |
| `wifi-densepose-sensing-server` (Rust completo) | Precisa toolchain Rust; overkill na Fase 1 |
| DensePose / pose 17 keypoints / RVF models | Precisa S3 mesh + modelos; fora do escopo v1 |
| Home Assistant / Matter / Cognitum Seed | Integração futura, não MVP |
| Desktop Tauri | UI browser basta |

### 5.3 Ideias a “roubar” (conceitos)

1. **Iluminador + sensor separados** (AP Ligga + ESP32).
2. **Fallback simulado** enquanto não há CSI.
3. **Banner de fonte de dados** (LIVE / RECONNECTING / SIMULATED).
4. **Calibration** (~30 s sala vazia) antes de detectar.
5. **Multi-BSSID** quando Twibis voltarem à rede.

### 5.4 Caminhos externos alinhados ao nosso chip

Como o RuView S3 não serve no D0WD-V3, o firmware G3X Sense deve basear-se em:

- [espressif/esp-csi](https://github.com/espressif/esp-csi) — exemplo
  [`csi_recv_router`](https://github.com/espressif/esp-csi/tree/master/examples/get-started/csi_recv_router)
  (STA + tráfego ao AP → CSI no clássico)
- ESP-IDF v5.3/v5.4, `idf.py set-target esp32`, `CONFIG_ESP_WIFI_CSI_ENABLED`
- Conceitos RuView reutilizáveis: `WIFI_PS_NONE`, self-ping, rate-limit, filtro BSSID
- **Não** usar: bins S3/C6, ADR-018 UDP, ramo `CONFIG_SOC_WIFI_HE_SUPPORT`

MVP atual: PlatformIO/Arduino já flashado. Gen-2 preferida: ESP-IDF puro +
JSONL G3X (ver `firmware/README.md`).

RuView continua como **escola de produto e UI**, não como firmware drop-in.

---

## 6. Escopo por fases

### Fase 0 — Documentação (atual)

- [x] Pasta `g3x-sense/`
- [x] Este documento
- [x] Inventário e respostas Twibi / distância / RuView

### Fase 1 — MVP “sala viva” (1–2 semanas)

- [ ] Firmware ESP32 clássico: CSI via ESP-CSI (STA na Ligga ou ping→router)
- [ ] PC: leitor serial/UDP → features (variância, presença, movimento)
- [ ] UI: sala 3D simples (chão + blob que cresce com movimento)
- [ ] Realtek: script de monitor RSSI `ligga2`/`ligga5` (calibração)
- [ ] Modo simulado se ESP32 desligado

**Sucesso:** andar na sala → blob reage em &lt;2 s; sala vazia → quieto após calibração.

### Fase 2 — Geometria e estabilidade

- [ ] Reposicionar ESP32 (mais longe da Ligga)
- [ ] Calibração guiada na UI
- [ ] Histórico / sparkline RSSI+CSI
- [ ] Opcional: Twibis **na mesh** → multi-AP RSSI

### Fase 3 — Upgrade opcional

- [ ] 1× ESP32-S3 (caminho RuView oficial, se quiser)
- [ ] Melhor localização / zonas
- [ ] Não prometer esqueleto DensePose até haver hardware+modelo adequados

---

## 7. Estrutura de pastas (planejada)

```
g3x-sense/
├── README.md
├── docs/
│   └── DOCUMENTACAO.md          ← este arquivo
├── firmware/                    ← ESP-IDF / PlatformIO (ESP32 D0WD)
│   └── README.md                ← TBD
├── pc/
│   ├── collector/               ← serial/UDP → features
│   └── server/                  ← WebSocket/HTTP para UI
├── ui/
│   └── (Three.js — sala 3D)
└── scripts/
    ├── scan-ligga-rssi.ps1      ← Realtek / netsh
    └── check-esp32.ps1          ← COM3 / flash-id
```

---

## 8. Stack técnico proposto

| Camada | Tecnologia |
|--------|------------|
| Firmware | ESP-IDF + ESP-CSI (target `esp32`) |
| Serial | COM3, 115200+ (pyserial / esptool já no `.venv` do RuView ou venv próprio) |
| PC | Python 3.12 (numpy, websockets, fastapi opcional) |
| UI | HTML + Three.js (sem React no MVP) |
| RSSI auxiliar | `netsh wlan` via Realtek 8812BU |
| Rede | SSID Ligga (`ligga2` / `ligga5`), ESP32 em 2.4 GHz de preferência no início |

---

## 9. Contratos de dados (rascunho)

### 9.1 Frame CSI → PC (exemplo)

```json
{
  "type": "csi_frame",
  "ts": 1710000000.12,
  "rssi": -42,
  "channel": 6,
  "n_subcarriers": 52,
  "amplitude": [/* floats */],
  "source": "esp32"
}
```

### 9.2 PC → UI (inspirado no RuView sensing)

```json
{
  "type": "sensing",
  "source": "esp32",
  "timestamp": 1710000000.5,
  "classification": {
    "presence": true,
    "motion_level": "moving",
    "confidence": 0.72
  },
  "features": {
    "mean_rssi": -45.2,
    "variance": 3.1
  },
  "signal_field": {
    "grid": 20,
    "values": [/* 400 floats 0..1 */]
  }
}
```

UI mapeia `signal_field` / `confidence` → posição/escala/opacidade do blob 3D.

---

## 10. Segurança e privacidade

- Credenciais Ligga **não** vão commitadas neste repo.
- CSI fica **local** (LAN); sem cloud no MVP.
- Sensing por WiFi não grava imagem — alinhado ao discurso “sem câmera”.

---

## 11. Decisões tomadas

| # | Decisão | Motivo |
|---|--------|--------|
| D1 | Projeto separado `g3x-sense`, não fork do RuView | Escopo menor; chip diferente |
| D2 | Iluminador = Ligga | Já cobre a casa; sem CSI no modem |
| D3 | Sensor = ESP32 clássico + ESP-CSI | Hardware que temos |
| D4 | Realtek = auxiliar RSSI | Sem CSI no dongle |
| D5 | Twibi só na tomada = ignorar até mesh | Não iluminam a BSS Ligga |
| D6 | 3D = ocupação/blob, não DensePose | Honestidade técnica no MVP |
| D7 | Reaproveitar ideias/UI/sensing v1 do RuView | Acelera; evita reinventar WS+features |

---

## 12. Próxima ação concreta

1. Confirmar SSID/senha Ligga (2.4 GHz preferencial) para o ESP32 associar.
2. Prototipar firmware ESP-CSI mínimo → serial.
3. Adaptar coletor estilo `archive/v1/src/sensing` → WS.
4. UI Three.js com um blob ligado ao `confidence` / `variance`.

Quando a Fase 1 começar, atualizar este documento com links de commits, portas e comandos reais de flash/provision.

---

## 13. Glossário rápido

| Termo | Significado |
|-------|-------------|
| **CSI** | Channel State Information — amplitude/fase por subportadora |
| **Iluminador** | Quem transmite WiFi (Ligga) |
| **Sensor** | Quem mede CSI (ESP32) |
| **RSSI** | Só força do sinal — grosso |
| **BSS / BSSID** | Rede / MAC do AP |
| **LOS** | Linha de visada rádio direta |
| **SoftAP** | ESP32 como AP (`ESP_E9A715`) |

---

*G3X Sense — documento vivo. Atualizar a cada fase.*
