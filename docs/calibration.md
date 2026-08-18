# Calibração — G3x Wifi Scanner

## O que a calibração faz

Durante a calibração, o sistema coleta dezenas de frames CSI com o ambiente **vazio** e calcula:

- **Baseline:** mediana das amplitudes por subportadora
- **Scale:** dispersão típica do ruído vazio (percentil 95)

Frames posteriores são comparados a essa referência para estimar presença.

## Quando calibrar

- Primeira instalação
- Mudança de posição do ESP32 ou roteador
- Porta do quarto passou a ficar aberta/fechada de forma permanente
- Detecção claramente errada após horas de uso

## Regras importantes

1. **Ninguém** no caminho roteador↔ESP32 durante a calibração
2. Não calibrar enquanto você está saindo — espere o ambiente estabilizar
3. Calibrações longas (5–60 min) melhoram o baseline, mas exigem sala realmente vazia o tempo todo

## Após a calibração

O sistema pode passar 10 minutos ajustando o limiar de presença com base no ruído vazio observado. Veja [continuous-learning.md](continuous-learning.md).

## O que não esperar

- Não distingue “na mesa” vs “na cama” automaticamente
- Não mede distância em metros
- Degraus estáticos (porta, móvel) podem exigir nova calibração
