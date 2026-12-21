# Frente C — Conchadas (escavadeira × carreta)

> **Atualização pós-integração:** `resultados/intermediario/conchadas.json` final mantém os **23 eventos** (6 de `CARRETA 01` + 17 de `CARRETA 02`; todo `truck_id` dentro do intervalo correspondente em `trucks.json`) e a suíte final tem **77 testes OK** (12 em `tests/test_conchadas.py`; 11 na entrega original desta frente). O vídeo por análise `resultados/videos/analise_conchadas.mp4` destaca a carreta ativa. Ver `README.md`.

## Arquivos entregues
- `src/fosso/conchadas.py` — `analyze_conchadas(video_path, rois, trucks=None, config=None)`, `detectar_eventos`, `atribuir_carreta`, `montar_payload`, `zonas_por_roi`.
- `tests/test_conchadas.py` — 12 testes unittest na versão final (11 na entrega original) (séries sintéticas de energia/estado do braço, histerese, atribuição por intervalo, schema/counters, vídeo sintético ponta a ponta).
- `resultados/intermediario/conchadas.json` — payload real `fosso.conchadas.v1` (gerado com `config/rois.json` e `trucks.json` de A, que já estava disponível às 15:37).
- `resultados/intermediario/auditoria_c/`:
  - `eventos_folha_1.jpg`, `eventos_folha_2.jpg`, `eventos_folha_3.jpg` — os 23 eventos, cada um com 4 quadros: `t-6s` (escavando no fosso), `t` (chegada do braço), `t+2.5s` (despejo sobre a carreta), `t+6s` (braço retido sobre a carreta).
  - `linha_tempo_energia.jpg` — energia suavizada da zona de despejo (azul) e da zona de coleta (laranja) nos 1200 s, com limiares e marcas dos 23 eventos.
  - `energia_esq.npy`, `energia_dir.npy` — séries de energia por frame (10 fps) para reprodutibilidade.
  - `correcoes.json` — declara que **nenhuma correção manual** foi aplicada.
  - `overlay_conchadas_t600.jpg` — teste de integração com `overlay.render_frame` de D usando o `trucks.json` final (em t=600 s: `CARRETA 02` ativa, `ESCAVADEIRA 01 -> CARRETA 01: 6` e `ESCAVADEIRA 01 -> CARRETA 02: 4`, coerente com 10 eventos até 600 s).
- `docs/frentes/frente-c.md` — este relatório.

## Método (detecção automática, sem correções manuais)
1. **Zonas derivadas do polígono `carregamento`** (funciona só com `poligonos`): caixa envolvente do polígono; zona de despejo = `x ∈ [x0+5%, x0+42%]`, `y ∈ [y0, y0+40%]` (onde o braço/caçamba passa ao despejar sobre a carroceria no corredor); zona de coleta = `x ∈ [x0+50%, x1]`, `y ∈ [y0, y0+55%]` (lado do fosso, onde a caçamba escava). Com `config/rois.json`: despejo `(180,266)-(286,404)`, coleta `(309,266)-(452,456)`.
   - Não usei `extras.zona_despejo`/`extras.zona_coleta` de D: visualmente elas cobrem a carroceria/cabine da carreta e o piso do fosso, não a varredura do braço; a zona derivada de `carregamento` mostrou o sinal mais limpo (braço à esquerda = despejo).
2. **Energia de movimento**: diferença absoluta em cinza entre frames consecutivos, média dentro de cada zona (10 fps, câmera fixa).
3. **Máquina de estados com histerese** sobre a energia suavizada (média móvel 0,7 s) da zona de despejo:
   - Armada: dispara quando a energia fica `> 4.5` por pelo menos 0,4 s (confirma que o braço chegou à zona de despejo).
   - O instante `t` do evento é o início da subida (primeiro frame em que a energia cruza para cima o limiar baixo `2.5` antes do gatilho) — representa a chegada do braço sobre a carreta, ~1–2 s antes do pico de despejo.
   - Desarma após o evento e só rearma quando a energia fica `< 2.5` por pelo menos 1,5 s (braço saiu da zona de despejo). Isso impede contar 2 vezes o mesmo despejo quando a caçamba oscila/solavanca durante a descarga (visto em 145,7 s e 183,6 s na calibração inicial, corretamente descartados).
   - Um ciclo só é um evento se houver chegada do braço à zona de despejo; o retorno à zona de coleta é exigido pelo rearme.
4. **Confiança**: `0.30 + 0.35·força + 0.30·escavação`, limitada a `[0.30, 0.98]`; `força = (pico − 4.5)/4.5` limitado a 1; `escavação` = máximo da energia suavizada na zona de coleta nos 60 s anteriores ao evento (limitado a 1 por `4.0`). Eventos típicos ficam em 0,95; o evento em `t=0.1` (despejo já em curso no início do vídeo, sem escavação observável) fica em 0,49.
5. **Atribuição à carreta**: `truck_id` = ID do evento de `trucks` com `start_s <= t <= end_s`; `None` se `trucks` for `None` ou não houver carreta ativa. Payload montado com `fosso.contracts.conchadas_payload` (schema/events/counters apenas).
6. **Escavadeiras**: apenas a Volvo amarela na borda do corredor carrega carretas do corredor (`ESCAVADEIRA 01`). A carregadeira amarela à direita e os caminhões/equipamentos ao fundo à direita não carregam o corredor; não há segunda escavadeira carregando o corredor no vídeo.

`config` aceita sobrescritas planas de `DEFAULTS` (`limiar_despejo`, `limiar_baixo`, `suavizacao_s`, `confirmacao_s`, `rearme_s`, `janela_coleta_s`, `limiar_coleta`, `excavator_id`).

## Resultado no vídeo real
- **23 conchadas**: 6 de `ESCAVADEIRA 01` × `CARRETA 01` e 17 de `ESCAVADEIRA 01` × `CARRETA 02`.
- `trucks.json` **final** (A) tem dois eventos: `CARRETA 01` em `0.00–212.24 s` (carroceria escura) e `CARRETA 02` em `383.73–1200.03 s` (carroceria azul/lona). Entre ~212 e ~384 s o corredor fica vazio e a escavadeira fica parada/em espera.
  - `CARRETA 01` (0–212,24 s): 6 conchadas em `t = 0.1, 30.6, 52.9, 89.1, 129.1, 170.5 s`.
  - `CARRETA 02` (383,73–1200,03 s): 17 conchadas em `t = 408.1, 435.7, 545.7, 592.0, 623.4, 664.0, 685.3, 712.0, 740.5, 770.6, 802.5, 829.9, 859.7, 901.8, 952.0, 991.1, 1026.6 s`.
- `counters`: `[{"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 6}, {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 02", "count": 17}]`.
- A atribuição de `truck_id` usa o `trucks.json` final (intervalo `start_s <= t <= end_s` no instante de chegada do braço). `conchadas.json` final foi regenerado pelo integrador via `cli analyze` com esse `trucks.json`; as folhas de auditoria em `auditoria_c/` foram regeradas a partir do `conchadas.json` final (rótulos `CARRETA 01` nos EV01–EV06 e `CARRETA 02` nos EV07–EV23), sem alterar o JSON.
- Duração da execução de `analyze_conchadas` no vídeo real: ~24–34 s (variação de carga da máquina).

## Validação manual independente
Feita por inspeção visual de folhas de contato do vídeo real (amostragem de 5 s no trecho ativo 445–1120 s, 1–1,5 s em 0–198 s e 126–198 s, 1 s em 1185–1200 s) e das folhas de auditoria por evento (`t-6s`, `t`, `t+2.5s`, `t+6s`).

| Janela | Contagem manual | Detector | Acertos | FP | FN |
|---|---|---|---|---|---|
| 0–200 s (1,5 s; 0–60 s em 1 s) — CARRETA 01 | 6 (inclui despejo em curso em t≈0) | 6 | 6 | 0 | 0 |
| 190–450 s (5 s; 380–450 conferido nas folhas) — CARRETA 02 | 2 (408, 436 s) | 2 | 2 | 0 | 0 |
| 445–1060 s (5 s) — CARRETA 02 | 15 | 15 | 15 | 0 | 0 |
| 1060–1200 s (5 s; 1185–1200 em 1 s) — CARRETA 02 | 0 | 0 | — | 0 | 0 |
| **Total auditado** | **23** | **23** | **23** | **0** | **0** |

- As folhas `eventos_folha_1..3.jpg` confirmam os 23 eventos: em todos, `t-6s` mostra o braço no fosso (escavando), `t` mostra o braço girando/chegando à esquerda e `t+2.5s` mostra o braço sobre a carroceria da carreta no corredor.
- **Incerteza**: o instante `t` é a chegada do braço à zona de despejo (início do despejo na carreta), com resolução de 0,1 s e incerteza prática de ±0,5 s; o pico de movimento ocorre ~1–2 s depois.
- **Extremos**: `EV01 (t=0.1 s)` é um despejo já em curso no primeiro frame (o ciclo começou antes do início do vídeo; a caçamba já está sobre a carreta e o braço permanece lá até ~3,9 s) — contado com confiança 0,49. No fim do vídeo (1196–1199 s) o braço inicia um giro para a esquerda, mas o vídeo termina antes de chegar à carreta/despejar — não contado (a energia na zona de despejo não passa de 2,5).
- **Estabilidade de limiares**: na calibração sobre as séries reais, o mesmo conjunto de 23 eventos é obtido variando `limiar_despejo` entre 4,0 e 5,5 e a janela de suavização entre 0,5 e 1,3 s; o pico de energia dos eventos confirmados fica entre 7,9 e 15,8 (exceto EV01, 6,4); o maior falso candidato fora de despejo fica em ~2,4–3,4 (movimento de caminhão/outros equipamentos).

## Limitações
- Assume câmera fixa e que a escavadeira despeja sempre dentro da metade esquerda/superior do polígono `carregamento`. Se outra escavadeira passar a carregar o corredor, ou a carreta parar fora do padrão, é necessário ajustar ROIs/lógica (o módulo tem uma única zona de despejo para `ESCAVADEIRA 01`).
- O evento é atribuído à carreta ativa no instante de chegada do braço (`t`), não dividido entre carretas se houver troca durante os ~5–15 s de despejo (não se observou troca de carreta entre a chegada do braço e o fim do despejo no vídeo).
- O módulo não verifica se há carreta presente: se a escavadeira despejasse no corredor vazio, o ciclo ainda seria contado (com `trucks` fornecido, ficaria `truck_id=null`). No vídeo isso não ocorre: não há chegada do braço à zona de despejo entre 190 e 408 s, quando o corredor está vazio.
- A atribuição depende do `trucks.json` de A (no final: `CARRETA 01` 0–212,24 s e `CARRETA 02` 383,73–1200,03 s). Se A revisar os IDs ou intervalos, basta reexecutar `analyze_conchadas` (os 23 eventos não mudam; só a atribuição).
- A máquina de estados depende de movimento do braço; se a escavadeira chegar à carreta e permanecer totalmente imóvel antes de despejar, o evento é marcado na chegada.

## O que foi verificado e o que não foi
- **Verificado**: `analyze_conchadas` executado no vídeo real com `config/rois.json` e `trucks.json` (23 eventos); pipeline completo (`fosso.cli analyze`) executado pelo integrador com o `trucks.json` final gerou `conchadas.json` com 6 `CARRETA 01` + 17 `CARRETA 02`; auditoria visual de todos os 23 eventos e de janelas em todo o vídeo (0–1200 s); folhas de auditoria regeradas com os rótulos finais e conferidas (EV01–EV06 = `CARRETA 01`, EV07–EV23 = `CARRETA 02`); integração do payload com `overlay.render_frame` de D (frame 600 s, `CARRETA 02` ativa); testes unitários sintéticos.
- **Comandos**:
  - `PYTHONPATH=src .venv/bin/python -m unittest tests.test_conchadas -v` → 11 testes, OK.
  - `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → suíte completa OK (77 testes na versão final; 72 testes em 15:40 na entrega original; reconfirmada em 15:49).
- **Não verificado**: renderização do vídeo final (`fosso.cli render/all`) — responsabilidade do integrador/D. Se `trucks.json` for atualizado depois, reexecutar `analyze_conchadas` para reatribuir (os 23 eventos não mudam, só `truck_id`/counters).
