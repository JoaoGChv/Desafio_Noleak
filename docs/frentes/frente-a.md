# Frente A — Tempo de permanência das carretas

> **Atualização pós-integração:** os eventos finais em `resultados/intermediario/trucks.json` são os mesmos deste relatório (`CARRETA 01` 0,00–212,24 s; `CARRETA 02` 383,73–1200,03 s). A suíte final tem **77 testes OK** (8 em `tests/test_trucks.py`; 72 na entrega original desta frente). O vídeo por análise foi renderizado em `resultados/videos/analise_tempo_carretas.mp4` (ver `README.md`).

Arquivos da frente: `src/fosso/trucks.py`, `tests/test_trucks.py`, `resultados/intermediario/trucks.json`, `resultados/intermediario/auditoria_a/*`, este relatório.

## Método (`analyze_trucks(video_path, rois, config=None)`)

1. **Amostragem**: lê o vídeo sequencialmente com OpenCV (`cap.grab()`/`retrieve`) e guarda o recorte do *bounding box* do polígono `rois["poligonos"]["corredor"]` a 2 fps (passo = `round(fps/sample_fps)`; 2401 amostras no vídeo real, ~21 s de leitura). O recorte é reduzido para no máximo 160 px no maior lado.
2. **Fundo automático (corredor vazio)**: agrupa as amostras normalizadas por brilho (20×24 px, k-means k=4) e escolhe como "vazio" o cluster mais distante dos demais centros; o fundo é a mediana temporal desse cluster. No vídeo real o cluster vazio ficou com 16,1% das amostras (~204–385 s, período sem carreta). Se o agrupamento falhar, usa a mediana global.
3. **Presença**: por amostra, diferença máxima por canal contra o fundo (> 30), restrita ao polígono do corredor, fechamento morfológico 7×7 e **maior componente conexa**; o score é a área dessa componente dividida pela área do polígono. Usar só a maior componente ignora carro vermelho pequeno, pessoas e braços da escavadeira.
4. **Limiares e histerese**: separação binária determinística 1D (menor variância intra-classe) nos scores → centros `c_lo=0,0717` e `c_hi=0,319`. `hi = c_lo + 0,65·Δ = 0,2324`, `lo = c_lo + 0,35·Δ = 0,1582`. Runs fortes com menos de `min_duration_s=2,0 s` são descartados; buracos fortes de até `gap_fill_s=1,5 s` são preenchidos; as bordas são estendidas enquanto o score ficar acima de `lo`. Fronteiras ficam no ponto médio entre amostras (±0,25 s). Se o intervalo chega à última amostra, `end_s = duração` e `still_present_at_end = true`; se começa na primeira, `start_s = 0`.
5. **Assinatura visual e ID**: para cada evento, em até 9 quadros estáveis do interior (margem de 5 s, score > `hi`, em resolução original) extrai a componente em primeiro plano contra um fundo em resolução original (mediana de até 25 quadros do cluster vazio). A máscara usada é a **interseção** das componentes dos quadros (remove resíduo móvel: lixo, braço da escavadeira). Sobre ela mede frações de cor: `blue_excess` (B − max(R,G) > 30), `blue`, `red`, `white`, `dark`, `yellow`; a assinatura é a mediana entre os quadros.
   Distância entre assinaturas = L1 ponderada (pesos 4,0 / 1,0 / 1,0 / 0,5 / 0,5 / 1,0 ÷ 8). Se a menor distância a uma carreta da galeria for ≤ `reid_threshold=0,010`, mantém o ID; senão cria o próximo `CARRETA NN`.
6. `confidence` = 0,5 + 0,5·(mediana do score no evento − `lo`)/(`c_hi` − `lo`) limitada a [0, 1]. O payload usa `fosso.contracts.trucks_payload` e acrescenta a chave `meta` (parâmetros, limiares, assinaturas e distâncias).

Configuráveis via `config` (dict plano, opcional): `sample_fps=2.0`, `diff_thresh=30`, `cluster_k=4`, `gap_fill_s=1.5`, `min_duration_s=2.0`, `hi_frac=0.65`, `lo_frac=0.35`, `reid_threshold=0.010`, `signature_frames=9`.

## Eventos encontrados no vídeo real (`resultados/intermediario/trucks.json`)

| ID | início (s) | fim (s) | duração (s) | presente no fim | confiança | assinatura visual |
|---|---|---|---|---|---|---|
| CARRETA 01 | 0,00 (já estava no corredor no 1º frame) | 212,24 | 212,24 | não | 0,906 | cabine clara; carroceria escura (azul=0,008; claro=0,233; escuro=0,479) |
| CARRETA 02 | 383,73 | 1200,03 | 816,30 | **sim** | 1,000 | cabine clara; carroceria azul com rolo/lona preta (azul=0,026; claro=0,301; escuro=0,345) |

Distância entre as assinaturas: 0,023 (> 0,010) → carretas diferentes. Não houve retorno da mesma carreta no trecho analisado.

## Decisões e validação manual

- **CARRETA 01 × CARRETA 02**: são caminhões Volvo de cabine clara, mas a carroceria da CARRETA 01 é preta/escura e a da CARRETA 02 é azul (com rolo de lona preto atrás da cabine). Confirmado visualmente em `auditoria_a/folha_assinaturas.jpg` (recortes em alta resolução) e pelos números: `blue_excess` 0,008 vs 0,026 (3×) e `dark` 0,479 vs 0,345.
- **Fronteira de saída da CARRETA 01**: o caminhão começa a sair ~200 s (cabine cruza o limite inferior ~205–206 s) e a carroceria termina de deixar o corredor ~215–217 s. A detecção fecha em 212,24 s (em `folha_fronteiras.jpg`, t=212 ainda há carroceria dentro do polígono; t=214–216 o resíduo é pequeno). Erro de ~3–5 s para menos na saída "até o último pixel".
- **Fronteira de entrada da CARRETA 02**: o veículo surge no topo do corredor ~373–374 s e estaciona ~388 s; a detecção marca 383,73 s porque só quando a carroceria/cabine ocupa fração dominante do polígono o score supera o limiar fraco. Diferença de ~10 s (1,2% dos 816 s do evento) — a fronteira é conservadora (entrada "no ponto de carga").
- **Fim do vídeo**: em t=1200 a CARRETA 02 está saindo pelo limite inferior, mas ainda dentro do polígono do corredor → `end_s = 1200,03` e `still_present_at_end = true`, conforme o contrato.
- **Oclusão/ruído**: a escavadeira e o lixo na borda direita do polígono (ROI de D inclui parte da pilha de lixo) não geram falso positivo porque só a maior componente conexa conta e o fundo é modelado no período vazio; o carro vermelho pequeno também não dispara.

## Auditoria visual (`resultados/intermediario/auditoria_a/`)

- `folha_evento_01.jpg`, `folha_evento_02.jpg`: amostras ao longo de cada evento com o polígono do corredor desenhado.
- `folha_fronteiras.jpg`: quadros a cada 1–4 s em torno da saída (198–218 s) e da entrada (374–388 s).
- `folha_assinaturas.jpg`: recortes ampliados da CARRETA 01 (30–190 s) e da CARRETA 02 (420–1180 s) para comparar cor de carroceria/lona.
- `evento_01_inicio_t0000.00.jpg`, `evento_01_fim_t0212.24.jpg`, `evento_02_inicio_t0383.73.jpg`, `evento_02_fim_t1200.03.jpg`: frames completos dos limites com o polígono.

## Limitações

- As fronteiras dependem do polígono `corredor` e do limiar; precisão ~±0,5 s em regime, mas entrada/saída com o veículo parcialmente dentro do corredor podem divergir 3–10 s do primeiro/último contato visual (como acima).
- Re-identificação é baseada em cor (assinatura de 6 frações). Funciona para diferenças claras de carroceria/lona/cabine; duas carretas de aparência quase idêntica não seriam separadas (não houve esse caso no vídeo).
- O fundo automático pressupõe que o corredor fica vazio em parte do vídeo (aqui ~16% das amostras). Se nunca ficasse vazio, o cluster escolhido seria uma das carretas e a detecção falharia.
- A assinatura é calculada por *seek* no vídeo (9 quadros/evento + 25 do fundo); funciona em MP4/H.264 local, mas é lenta se o codec não suportar seek rápido.
- O payload traz a chave extra `meta` (não prevista no exemplo do contrato, permitida por `trucks_payload(**extra)`); consumidores que leem só `schema`/`events` não são afetados.

## O que foi verificado e o que não foi

- **Verificado**: `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → 77 testes OK na suíte final (8 de `tests/test_trucks.py`; 72 testes e 7 de A na entrega original:  intervalos sintéticos, buraco curto preenchido, blip curto descartado, presente no fim, re-identificação mesma/diferente, vídeo sintético ponta a ponta, ROI ausente). Execução real de `analyze_trucks` em `config/rois.json` + vídeo bruto (~30–38 s), JSON gravado e conferido visualmente nas folhas de contato.
- **Não verificado**: retorno da mesma carreta em outro trecho do vídeo (não ocorre nos eventos detectados); execução via CLI/pipeline de D ou overlay (arquivos de outra frente); desempenho em vídeos com corredor sempre ocupado; teste em GPU/outros codecs.
