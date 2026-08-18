# Logs e aprendizado contínuo

O G3x Wifi Scanner registra a telemetria localmente e adapta o modelo de sala vazia
sem pedir rótulos ao usuário. O método é **não supervisionado e conservador**:
ele aprende o ruído normal, mas não possui uma fonte externa de verdade para
provar que uma alteração foi causada por uma pessoa.

## Arquivos locais

Em `%USERPROFILE%\.g3x-wifi-scanner\`:

| Arquivo | Conteúdo |
|---------|----------|
| `sensing.db` | Frames CSI, features, previsões e eventos (SQLite/WAL) |
| `baseline.json` | Perfil de amplitude da sala vazia |
| `learning.json` | Limiar aprendido e estatísticas de ausência confiável |

O banco guarda cada frame por 30 dias. Eventos compactos de chegada/saída não
são apagados por essa retenção.

## Decisão autônoma

1. Cada frame recebe um `anomaly_score`.
2. A ocupação bruta usa o limiar adaptativo (inicialmente `1.15`).
3. Uma **chegada** só é confirmada após 2 segundos contínuos de presença.
4. Uma **saída** só é confirmada após 45 segundos contínuos de ausência.
5. O baseline só começa a se adaptar após **5 minutos** muito próximos do vazio
   já conhecido, com baixo movimento e RSSI estável.
6. Estados estáveis porém anômalos nunca entram automaticamente no baseline.

Essa assimetria detecta entrada rapidamente e evita declarar saída por uma
falha breve do rádio.

## APIs de inspeção

- `GET /health` — estado atual, aprendizado e resumo das últimas 24 h.
- `GET /api/events?limit=50` — chegadas e saídas recentes.
- `GET /api/history/summary?hours=8` — resumo do período.
- `GET /api/latest` — frame processado mais recente.

Exemplo no PowerShell:

```powershell
Invoke-RestMethod http://127.0.0.1:8765/api/events?limit=20 |
  ConvertTo-Json -Depth 6

Invoke-RestMethod "http://127.0.0.1:8765/api/history/summary?hours=8" |
  ConvertTo-Json -Depth 6
```

## Teste de almoço

Deixe o servidor aberto. A sequência esperada é:

1. Movimento ao sair.
2. Depois de 45 s parecidos com o baseline: evento `departure`.
3. Após mais 5 min vazios: `learning_active=true`.
4. Ao voltar e perturbar o link Ligga ↔ ESP32 por 2 s: evento `arrival`.

Se não houver `arrival`, os logs ainda permitem comparar
`baseline_distance`, `motion_energy`, `anomaly_score` e RSSI antes/durante a
entrada. Isso diferencia limiar inadequado de geometria ruim.

## Limite físico

O aprendizado melhora presença/ausência **na geometria atual**. Ele não cria
localização 3D com um único link. O campo visual continua marcado como
`spatially_measured: false`.
