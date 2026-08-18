# G3x Wifi Scanner — ROADMAP

Documento operacional do desenvolvimento. Toda decisão, avanço, teste, bloqueio e próxima ação deve ser registrado aqui.

## Objetivo

Entregar um scanner WiFi local que use:

- Huawei/Ligga como iluminador 2,4 GHz;
- ESP32-D0WD-V3 (4 MB, COM3) para capturar CSI;
- Realtek 8812BU para telemetria RSSI auxiliar;
- PC Windows para processamento;
- browser para visualização 3D de presença e movimento.

O MVP representa ocupação como campo volumétrico/“blob” 3D. Não promete anatomia ou esqueleto humano com um único receptor.

## Critérios de aceite

- [x] Um comando prepara o ambiente Python.
- [x] Um comando inicia backend e UI.
- [x] UI abre localmente e informa LIVE, SIMULATED ou DISCONNECTED.
- [x] Backend aceita CSI serial real e possui simulador determinístico.
- [x] RSSI da Realtek pode ser coletado sem interromper a Ethernet.
- [x] Calibração de sala vazia produz baseline persistente.
- [x] Movimento altera presença/confiança e visual 3D em menos de 2 s (simulador).
- [x] Testes unitários cobrem parser, features, classificação e protocolo.
- [x] Teste de integração valida servidor, WebSocket e UI.
- [x] Hardware real é testado; limitações são registradas honestamente.

## Arquitetura

```text
Ligga 2,4 GHz ──RF──> ESP32 CSI ──serial COM3──┐
                                               ├─> Python backend ──WS/HTTP──> Three.js
Ligga/Twibi/vizinhos ──RSSI──> Realtek/netsh ──┘
```

## Marcos

### M0 — Base e arquitetura

- [x] Criar pasta `g3x-sense`.
- [x] Inventariar hardware.
- [x] Criar documentação inicial.
- [x] Criar este ROADMAP.
- [x] Fixar contratos de mensagens e layout final.

### M1 — Firmware ESP32 clássico

- [x] Projeto PlatformIO/Arduino-IDF target `esp32`.
- [ ] Conectar ao SSID 2,4 GHz.
- [x] Habilitar callback CSI no firmware compilado.
- [x] Gerar tráfego HTTP para o gateway.
- [x] Emitir frames JSONL compactos pela serial.
- [x] Comandos seriais para status/configuração.
- [x] Build reproduzível.
- [x] Flash e boot smoke test na COM3.
- [ ] Confirmar frames CSI reais após provisionar `ligga2`.

### M2 — Backend

- [x] Configuração por ambiente/CLI sem credenciais commitadas.
- [x] Leitor serial resiliente.
- [x] Scanner RSSI Windows.
- [x] Ring buffer e pipeline de features.
- [x] Calibração robusta e baseline persistente.
- [x] Classificação idle/presence/moving.
- [x] Geração de campo 3D.
- [x] HTTP + WebSocket.
- [x] Simulador determinístico.
- [x] Health/status endpoints.

### M3 — UI 3D

- [x] Cena Three.js: chão, paredes, AP e sensor.
- [x] Volume de presença animado.
- [x] Campo de sinal alimentando volume (sem alegar posição física).
- [x] Indicadores de fonte, frames, RSSI, variância e confiança.
- [x] Ações calibrar/reconectar.
- [x] Histórico de telemetria.
- [x] Layout responsivo.
- [x] Three.js vendorizado para operação offline.

### M4 — Operação Windows

- [x] `setup.ps1`.
- [x] `run.ps1`.
- [x] `check-hardware.ps1`.
- [x] `flash-firmware.ps1`.
- [x] Mensagens acionáveis no console/status.

### M5 — Qualidade e validação

- [x] Testes unitários.
- [x] Teste WebSocket.
- [x] Teste UI/HTTP e asset Three.js offline.
- [x] Simulação ponta a ponta.
- [x] Build, flash e boot ESP32 real.
- [ ] CSI real ponta a ponta (aguarda credencial `ligga2` no portal).
- [x] Relatório final: parcialmente aprovado.

## Decisões técnicas

| ID | Decisão | Razão |
|----|---------|-------|
| D-001 | Projeto independente do RuView | Firmware alvo e escopo são diferentes |
| D-002 | Backend Python | Já disponível no PC e iteração rápida |
| D-003 | UI vanilla + Three.js | MVP leve, sem toolchain frontend obrigatória |
| D-004 | JSONL serial | Diagnóstico simples e tolerância a logs do ESP |
| D-005 | WebSocket para UI | Baixa latência e compatível com referências RuView |
| D-006 | Simulador como primeira classe | Permite testar tudo sem contaminar resultado real |
| D-007 | Blob 3D, não esqueleto | Um link CSI não resolve pose anatômica |
| D-008 | MVP Arduino/PIO; gen-2 ESP-IDF | Flash já funciona; CSI clássico mais estável via `csi_recv_router` + ping |
| D-009 | Aprendizado autônomo conservador | Sem rótulo externo, aprender só o vazio já conhecido; nunca absorver anomalia estável |

## Riscos

| Risco | Mitigação |
|-------|-----------|
| ESP-IDF ainda não instalado | MVP usa PlatformIO; gen-2 = instalar IDF 5.3/5.4 |
| Firmware oficial RuView incompatível | Target `esp32` próprio; nunca gravar bins S3/C6 |
| CSI ruidoso/baixa taxa | `WIFI_PS_NONE` + ping/HTTP ao gateway + calibrar |
| Arduino CSI frágil no clássico | Migrar para ESP-IDF + LLTF-only + fila FreeRTOS |
| 2 m com geometria ruim | Validar e depois afastar ESP32 com pessoas no caminho |
| Realtek não fornece CSI | Usar apenas como RSSI auxiliar |
| “Pessoa 3D” ser interpretada como pose | Rotular UI como ocupação estimada |

## Diário de execução

### 2026-08-16

- Hardware confirmado:
  - ESP32-D0WD-V3 rev 3.1, 4 MB, COM3;
  - UGREEN CM493 / Realtek 8812BU funcional;
  - Ligga `ligga2`/`ligga5` visível;
  - PC em Ethernet.
- Confirmado que binário RuView S3/C6 não pode ser gravado no ESP32 clássico.
- Definido desenvolvimento próprio com ESP-CSI e reaproveitamento conceitual do RuView.
- Iniciada implementação integral do MVP.
- Implementado backend Python: serial JSONL, simulador, RSSI/netsh, baseline,
  features, classificação, campo 20×20, HTTP e WebSocket.
- Implementada UI Three.js offline com sala, Ligga, ESP32, volume animado,
  telemetria, calibração e histórico.
- Implementado firmware PlatformIO para `esp32dev` usando callback CSI oficial,
  modo promíscuo, 16 bins, portal WiFi e comandos seriais.
- Build firmware aprovado:
  - RAM: 46.100 / 327.680 bytes (14,1%);
  - flash app: 868.333 / 1.310.720 bytes (66,2%);
  - artefato: 874.912 bytes.
- Flash real aprovado no ESP32-D0WD-V3/COM3; hash verificado pelo esptool.
- Boot real aprovado: firmware `0.1.0`, chip correto e portal
  `G3X-Sense-Setup` iniciado.
- Realtek conectado ao portal em 2,4 GHz, canal 1, sinal 100%.
- RSSI Ligga validado: `ligga2` e `ligga5` a 100%; corrigido parser para não
  confundir canal com “utilização do canal”.
- Testes: **10 passed**; HTTP, WebSocket, parser, pipeline, calibração e UI.
- Smoke de execução: `health=True`, `source=simulated`, campo com 400 células,
  Three.js local servido com HTTP 200.
- Bloqueio final de hardware: o portal precisa receber a senha WiFi `ligga2`.
  O CP210 ficou `phantom` depois de reset do driver e requer reconectar o cabo.
- 2026-08-16 (tarde): cabo USB trocado → COM3 OK; firmware **0.1.1** com
  `wifi_secrets.h` gravado; ESP32 conectou em **ligga2** (`192.168.18.14`,
  canal 3, RSSI ~-46) e emitiu dezenas de frames `CSI:` na serial.
- Bug UI "DESCONECTADO": faltava `ui/vendor/three.core.min.js` (three r180 é
  dividido em dois arquivos). O catch-all servia `index.html` com HTTP 200 para
  o asset ausente, quebrando o módulo ES em silêncio. Corrigido: arquivo baixado
  e rota agora responde **404** para asset com extensão inexistente.
- Pesquisa firmware ([Pesquisar firmware ESP32](5b248ef7-7e11-453e-b681-2e9bd62299ff)):
  confirmar que RuView S3/C6 não serve; caminho gen-2 = ESP-IDF target `esp32`
  espelhando `esp-csi/csi_recv_router` (STA + ping gateway + JSONL), não UDP RuView.
  Documentado em `firmware/README.md` (D-008).
- Contrato WS alinhado ao RuView: `type=sensing_update`, `/ws/sensing`,
  `motion_level` ∈ `absent|present_still|active`.
- Logging contínuo implementado em SQLite/WAL: amplitudes, features, score,
  previsão e estado estabilizado por frame; retenção de 30 dias.
- Eventos autônomos: chegada após 2 s de presença; saída após 45 s de ausência.
- Aprendizado contínuo sem botões: após 5 min de vazio confiável, baseline e
  limiar adaptam lentamente. Estados anômalos não são absorvidos.
- APIs `/api/events` e `/api/history/summary`; UI mostra aprendizado, frames
  gravados e último evento.
- Calibração alterada de contagem estimada de frames para **duração real**;
  calibração vazia de 3.600 s iniciada às 13:55 para teste durante ausência.
  Testes: **14 passed**.
- Backtest da volta das 15:38: chegada elevou `motion_energy`, variância e RSSI,
  mas o score ficou majoritariamente abaixo de 1,15; baixar só o limiar causaria
  falsos positivos no período vazio.
- Causa física corrigida no firmware **0.1.2**: callback CSI agora filtra apenas
  o BSSID associado da `ligga2` (`C2:84:E0:86:CB:84`), em vez de misturar todo
  transmissor ouvido no canal 3.
- Nova calibração filtrada de 20 min iniciada às 15:48, seguida de 10 min de
  ajuste automático do limiar pelo P99,5 do ruído vazio. Testes: **15 passed**.

## Resultado final

**APROVADO PARA COLETA CSI E TESTE LONGO; DETECÇÃO AINDA EM VALIDAÇÃO.**

| Área | Resultado |
|------|-----------|
| Arquitetura/código | Aprovado |
| Testes automatizados | Aprovado (13/13) |
| UI/backend simulado | Aprovado ponta a ponta |
| Firmware build | Aprovado |
| Flash e boot real | Aprovado |
| RSSI Realtek/Ligga | Aprovado |
| CSI real → UI | Aprovado (`ligga2`, COM3, frames ao vivo) |
| Logging/aprendizado | Aprovado para teste prolongado |

O transporte CSI real está aprovado. A acurácia de chegada/saída precisa do
teste prolongado iniciado em 2026-08-16; aprendizado não supervisionado não
substitui uma fonte externa de verdade.

## Próximas ações

1. Deixar servidor e ESP32 ligados durante várias horas.
2. Conferir saída/chegada em `/api/events` e resumo em
   `/api/history/summary?hours=8`.
3. Fazer ciclos de entrar/sair no caminho Ligga ↔ ESP32 e medir latência.
4. Comparar falsos positivos e falhas usando `sensing.db`.
5. (Opcional) Instalar ESP-IDF 5.3/5.4 e scaffold `firmware/g3x-csi-node/`
   com ping ICMP + LLTF-only + fila serial (substituir Arduino MVP).
