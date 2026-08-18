# Changelog

## 0.2.0 — 2026-08-17

### Rebrand
- Projeto renomeado para **G3x Wifi Scanner**
- Pacote Python: `g3x_wifi_scanner`, CLI: `g3x-wifi-scanner`
- State dir migrado automaticamente de `~/.g3x-sense` para `~/.g3x-wifi-scanner`
- Firmware v0.2.0 com novo nome no boot JSON

### UI
- Nova identidade visual (Inter + JetBrains Mono, favicon, hero card por estado)
- Timeline de eventos recentes
- Labels genéricos (roteador/adaptador WiFi)

### Organização
- Scripts de análise movidos para `scripts/dev/`
- ROADMAP e arquitetura em `docs/dev/`
- Exemplo de relatório em `examples/`
- LICENSE MIT, CI pytest, README público

## 0.1.0

- MVP inicial (G3X Sense): firmware ESP32, pipeline CSI, UI Three.js, aprendizado contínuo
