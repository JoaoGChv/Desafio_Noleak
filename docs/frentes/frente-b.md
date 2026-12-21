# Frente B — Ocupação do fosso (% de 0 a 100%)

> **Atualização pós-integração:** após correção de off-by-one em `occupancy.py`, a série final tem **1201 amostras** (t = 0..1199,933 s), médias **59,54%** (cobertura) e **85,02%** (altura), mantendo a mesma validação manual (25 julgamentos únicos — mesma grade de 25 pontos reaplicada a 6 quadros-chave = 150 observações; viés +0,04 p.p.; MAE 1,27 p.p.) e correlação 0,893 registrada na validação (0,892 recalculado sobre as 1201 amostras finais). Suíte final: **77 testes OK**. Ver `README.md`.

## 1. Arquivos entregues

- `src/fosso/occupancy.py` — `analyze_occupancy(video_path, rois, method="cobertura", config=None) -> dict` (schema `fosso.occupancy.v1` via `fosso.contracts.occupancy_payload`) e helpers `polygon_mask`, `segment_material`, `coverage_pct`, `height_pct`, `measure_frame`, `smooth_pct`.
- `tests/test_occupancy.py` — 19 testes com imagens/vídeos sintéticos.
- `resultados/intermediario/ocupacao_cobertura.json` — série real (1201 amostras, 1/s, t = 0..1199,933 s) + validação manual.
- `resultados/intermediario/ocupacao_altura.json` — série real (1201 amostras, 1/s, t = 0..1199,933 s) + validação/comparação.
- `resultados/intermediario/auditoria_b/` — 6 quadros-chave (`t = 0, 240, 480, 720, 960, 1160 s`) com overlay de máscara de cobertura (`cobertura_t*.jpg`), overlay de altura/linha de contato (`altura_t*.jpg`), grades de pontos numerados (`grade_t*.jpg`), folhas de contato (`*_contato.jpg`), `manifest_quadros.json`, `validacao_manual.json`, `comparacao_metodos.json`, `comparativo_series.png` e o script reprodutível `gerar_b.py`.
- Este relatório.

Os resultados reais usam `config/rois.json` (dono: Frente D) e `poligonos.fosso` (área = 123 524 px).

## 2. Método "cobertura" (principal)

1. **Amostragem**: lê o vídeo em ~1 s (passo = `round(fps * 1.0)` = 10 frames; `grab()` nos frames descartados), mede o quadro e devolve amostras em `t = 0, 1, 2, … s` — **1201 amostras** no vídeo de 1200 s (`t = 0..1199,933 s`), após a correção de off-by-one na integração.
2. **Segmentação material × estrutura** (dentro do ROI do fosso, recortado no bbox do polígono):
   - Textura local: desvio-padrão de luminância em janela 11×11 (`boxFilter`); material se `std ≥ 34.0` (lixo tem std ~50–60; concreto liso ~20–25).
   - Cor em Lab: croma `sqrt(a²+b²) ≥ 10.0` **e** `std ≥ 12.0` (captura plásticos coloridos pouco texturizados sem confundir com o painel azul liso do fundo, que tem std ~6).
   - Limpeza morfológica: abertura elipse 3×3, fechamento elipse 7×7, remoção de componentes conexos com área < 120 px (remove letreiros/textos e ruído).
   - Máscara final = pixels de material ∩ ROI.
3. **Medida**: `pct = 100 × pixels de material no ROI / pixels do ROI` (limitado a 0–100).
4. **Suavização temporal**: mediana centrada de 21 amostras (21 s, bordas replicadas) seguida de EMA `alpha = 0.1` (~10 s), com clamp em [0, 100].
5. **Limiares**: fixos, calibrados visualmente em quadros-chave (300/600/900/1180 s) sobre o ROI real; `std_thresh` testado em 30/34/38 (34 preservou o lixo escuro sem invadir a parede).

## 3. Método "altura" (alternativa)

Não há referência física de fosso vazio/cheio; a referência mensurável adotada é **a altura útil do próprio ROI em cada coluna vertical**:

1. Usa a mesma máscara de material do método cobertura.
2. Para cada coluna `x` do ROI (com altura ≥ 15 px), define `topo(x)` e `fundo(x)` como o primeiro e o último pixel do polígono na coluna.
3. Procura o primeiro trecho vertical contínuo de material: média móvel de 5 px na coluna (`≥ 0.6`) e primeiro índice verdadeiro = `contato(x)` (borda livre do material).
4. Altura preenchida na coluna = `(fundo - contato + 1) / (fundo - topo + 1)`; sem material → 0.
5. `pct = 100 × média das colunas` (0% = ROI sem material; 100% = material até o topo do ROI), com a mesma suavização temporal (mediana 21 s + EMA 0.1).

Overlays `altura_t*.jpg` mostram a linha de contato (amarelo) sobre a máscara. É uma medição real e executada no vídeo, mas é um **proxy em espaço-imagem** (altura aparente por coluna), não uma altura métrica em metros.

## 4. Validação (obrigatória)

### 4.1 Grade de pontos manual (cobertura)

Em 6 quadros-chave (`t = 0, 240, 480, 720, 960, 1160 s`), gerei 25 pontos por amostragem estratificada em células iguais do bbox do ROI (aceitos apenas os centros dentro do ROI erodido 8 px → amostra ~uniforme em área), numerei e classifiquei manualmente cada ponto como material (1) ou estrutura (0) olhando os recortes ampliados. Total: **150 observações**, mas apenas **25 julgamentos efetivos**: a grade é fixa (os mesmos 25 pontos são reaplicados aos 6 quadros-chave, cena quase estática), então 150 = 25 × 6 repetições, não 150 pontos independentes. Os pontos 2 e 3 caem na parede de concreto ao fundo, 8/9/14/15/16/21/22 na parede interna direita, 23 na borda/mureta inferior do fosso; os demais (15/25 por quadro) em lixo.

| t (s) | pontos material | manual % | cobertura bruta % | erro (pp) | altura bruta % | altura − grade (pp) |
|---|---|---|---|---|---|---|
| 0 | 15/25 | 60.00 | 58.82 | −1.18 | 84.93 | +24.93 |
| 240 | 15/25 | 60.00 | 57.57 | −2.43 | 82.99 | +22.99 |
| 480 | 15/25 | 60.00 | 59.91 | −0.09 | 85.81 | +25.81 |
| 720 | 15/25 | 60.00 | 61.28 | +1.28 | 85.94 | +25.94 |
| 960 | 15/25 | 60.00 | 61.35 | +1.35 | 86.40 | +26.40 |
| 1160 | 15/25 | 60.00 | 61.28 | +1.28 | 85.41 | +25.41 |

- **Erro médio (viés) cobertura vs. manual: +0.04 pp; erro médio absoluto: 1.27 pp** (25 julgamentos efetivos reaplicados a 6 quadros = 150 observações). Mede o desvio da cobertura bruta (57,6–61,4%) em torno de um manual constante de 60%; não valida tendência temporal nem fornece erro-padrão independente. Registrado em `ocupacao_cobertura.json → validacao`.
- A grade é estática (mesmos pontos em todos os quadros) e a cena praticamente não muda de nível de enchimento no período, por isso o manual é 60% nos 6 quadros; a cobertura bruta variou 57,6–61,4%.
- Para altura, a grade de área não é ground truth de altura; a comparação é apenas indicativa (`altura − grade ≈ +25,3 pp`; `ocupacao_altura.json → validacao`). O que se verifica é que a linha de contato acompanha visualmente o topo do monte de lixo nos 6 overlays.

### 4.2 Inspeção visual

Overlays `cobertura_t*.jpg` (contato em `cobertura_contato.jpg`) e `altura_t*.jpg` (`altura_contato.jpg`) foram inspecionados: a máscara cobre o monte de lixo em todos os quadros, exclui a parede de concreto à direita (com pequenos falsos positivos verdes na aresta superior da parede, onde há lixo apoiado no topo) e exclui o painel azul inferior; a linha de contato amarela fica no topo do monte.

## 5. Comparação das abordagens (séries suavizadas finais, 1201 amostras)

| métrica | cobertura | altura |
|---|---|---|
| média | 59.54% | 85.02% |
| mediana (p50) | 59.94% | 85.57% |
| mínimo | 52.98% | 79.63% |
| máximo | 62.42% | 86.53% |
| desvio-padrão | 1.95 pp | 1.46 pp |
| maior \|Δ\| entre amostras consecutivas | 0.35 pp | 0.21 pp |
| média \|Δ\| entre amostras | 0.057 pp | 0.030 pp |

- `altura − cobertura`: média +25.48 pp (min +23.31, max +28.83).
- Correlação de Pearson entre as séries finais: **0,892** recalculado sobre as 1201 amostras (0,893 registrado em `validacao`/`comparacao_metodos.json`, medido antes da correção de off-by-one) — oscilações acompanham-se, mas a altura satura perto do topo do ROI e exagera o preenchimento.
- **Artefatos auxiliares defasados:** `auditoria_b/comparacao_metodos.json` e `auditoria_b/comparativo_series.png` (15:47) foram gerados com a série de 1200 amostras (mín. 53,05/79,76; máx. 62,40/86,54; Pearson 0,893) e não foram regenerados após a correção; as diferenças para a série final são ≤ 0,07 pp. A tabela acima usa os valores recalculados das séries finais de 1201 amostras.
- Ambas são estáveis após suavização; a altura é numericamente mais estável por ser um proxy acumulado (qualquer material no topo da coluna preenche a coluna inteira, mesmo com vãos abaixo).

**Prós/contras**
- Cobertura: mede diretamente fração de área (validável por grade, erro ~1,3 pp); sensível a textura/limiares e a oclusões (escavadeira, carreta, braço) e a lixo apoiado no topo da parede dentro do ROI.
- Altura: simples, estável, interpretável como "nível" preenchido; por definição superestima a ocupação em área (~+25 pp) porque ignora vãos internos e a geometria inclinada, e depende de o topo do ROI coincidir com o topo visual do fosso.

## 6. Limitações

- Perspectiva 2D oblíqua: o % é fração de área no plano da imagem, não volume nem massa; a parte de trás do fosso pesa menos em pixels que a frente.
- Oclusão: escavadeira/braço/carreta e o letreiro "Fosso Coletora" podem entrar no ROI; o letreiro é majoritariamente removido pela limpeza, mas oclusões grandes do maquinário não são modeladas (não há detecção de oclusão).
- Contraluz forte à direita e sombras no fundo do fosso: lixo muito escuro pode cair abaixo do limiar de textura (subestimativa pontual) e manchas/texturas na parede podem gerar falsos positivos (superestimativa pontual).
- Sem referência vazia/cheia: 0% e 100% são relativos ao ROI e à definição do método altura; não há calibração métrica.
- Suavização de ~21 s (mediana) + EMA ~10 s impõe atraso e achata variações rápidas (ex.: uma caçamba despejando).
- A validação manual tem 25 pontos únicos reaplicados a 6 quadros-chave (150 observações; 25 julgamentos efetivos) de uma cena quase estática, feita por um único observador; pontos na fronteira lixo/parede são ambíguos; a grade não valida tendência temporal.

## 7. Testes

Comando: `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` (frente B: `tests/test_occupancy.py`, 19 testes; resultado completo na resposta ao integrador).

Cobertura dos testes: ROI sintético 50% texturizado → ~50%; parede lisa → ~0%; ruído total → ~100%; remoção de componente pequeno; pixels fora do polígono ignorados; região colorida com textura moderada conta como material; altura 50% (metade de baixo) e ~100% com vão abaixo do topo; clamp 0–100; mediana remove spike; EMA responde a degrau sem overshoot; payload `fosso.occupancy.v1` com summary coerente e amostras a ≤1 s em vídeo sintético de 48 s; método inválido/ROI ausente/vídeo inexistente levantam `ValueError`; passthrough de `config["validacao"]`.

## 8. O que foi verificado e o que não foi

**Verificado**
- `tests/test_occupancy.py`: 19/19 OK (incluindo execução do pipeline de análise em vídeo sintético).
- Execução real em `Desafio UFG 12-2026/desafio_fosso.mp4` com `config/rois.json` de D (1200 amostras na execução original; **1201 amostras** nos JSONs finais após a correção de off-by-one, intervalo 0,999–1,0 s, valores em [0,100]); JSONs gravados e relidos com schema/summary conferidos.
- Inspeção visual dos 6 overlays de cobertura, dos 6 de altura e das grades; classificação manual dos 25 pontos (reaplicados aos 6 quadros-chave; 150 observações) e cálculo do erro.
- Reprodutibilidade: `resultados/intermediario/auditoria_b/gerar_b.py audit` e `... final` regeneram auditoria e JSONs (o `final` usa `validacao_manual.json`).

**Não verificado**
- Integração dentro de `fosso.cli`/`pipeline.py` de ponta a ponta (fora do meu escopo; a assinatura foi conferida por leitura: `analyze_occupancy(video_path, rois, method=method)`).
- Render final com `draw_occupancy_overlay` (Frente D).
- Validação com um segundo observador ou ground truth físico (volume/toneladas) — inexistente no vídeo.
- Comportamento sob oclusão total do fosso pela escavadeira/carreta (não ocorre nos quadros auditados).

## 9. Observações para integração

- **(Resolvido na integração — ver nota no topo e `README.md`.)** Se o `cli analyze` (Frente D) rodar de novo, ele chama `analyze_occupancy` sem `config` e grava `validacao = {"status": "nao_incluida_no_config"}`, sobrescrevendo a validação manual embutida nos JSONs atuais. Para preservar, o pipeline pode ou reutilizar os JSONs já gerados, ou aceitar um `validacao` opcional (ex.: ler de `auditoria_b/`) — não alterei `pipeline.py`/`cli.py`.
- Tempo medido: ~37 s por método (~74 s para os dois) no vídeo completo, decodificando o vídeo do início em cada chamada.
- Nenhuma dependência nova; nenhum arquivo de outra frente alterado.
