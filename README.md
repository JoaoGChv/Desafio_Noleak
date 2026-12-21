# Desafio Noleak — Análise de vídeo do fosso

Pipeline de visão computacional clássica (OpenCV + numpy + Pillow + SciPy + ffmpeg) para as 3 análises pedidas sobre o vídeo bruto `Desafio UFG 12-2026/desafio_fosso.mp4` (20 min, 1280×720, 10 fps, câmera fixa): tempo de permanência das carretas no corredor, ocupação do fosso e número de conchadas (escavadeira × carreta).

## Entregável principal — 3 vídeos separados por análise

Decisão do dono do projeto: os vídeos por análise são o entregável principal (cada um fica mais legível que o combinado); o vídeo combinado é um extra opcional.

| Arquivo em `resultados/videos/` | Análise exibida | Tamanho | Duração / frames |
|---|---|---|---|
| `analise_tempo_carretas.mp4` | corredor com ID da carreta ativa e cronômetro (`CORREDOR VAZIO` quando não há carreta) | 246.816.220 bytes (235,4 MiB) | 1200,1 s / 12.001 frames |
| `analise_ocupacao_fosso.mp4` | fosso com região marcada, percentual `OCUPAÇÃO DO FOSSO` e barra 0–100% | 243.674.558 bytes (232,4 MiB) | 1200,1 s / 12.001 frames |
| `analise_conchadas.mp4` | região de carregamento e contadores por escavadeira × carreta, com a carreta ativa destacada em amarelo quando presente | 242.836.121 bytes (231,6 MiB) | 1200,1 s / 12.001 frames |
| `analise_fosso.mp4` (extra opcional) | as 3 análises combinadas no mesmo quadro | 227.395.766 bytes (216,9 MiB) | 1200,1 s / 12.001 frames |

Todos os 4 vídeos foram conferidos por `ffprobe`: 1280×720, H.264 High `yuv420p`, 10/1 fps (`r_frame_rate=avg_frame_rate=10/1`), 12.001 pacotes, 1200,100 s, `moov` antes de `mdat` (`+faststart`), apenas stream de vídeo (sem áudio). O bruto tem 12.001 frames e 1200,033 s; a saída nominalmente a 10 fps fica 67 ms (~0,7 frame) mais longa. Verificação por pixels dos vídeos por análise (amostras em t = 10, 250, 600 e 1180 s): o painel de conchadas tem destaque amarelo em 10/600/1180 s e nenhum em 250 s (corredor vazio); os vídeos de tempo e de ocupação contêm apenas a sua própria análise (sem os polígonos/painéis das outras).

## Resultados finais

| Análise | Resultado | Validação |
|---|---|---|
| **Tempo de permanência** | `CARRETA 01` (carroceria escura): 0,00–212,24 s. `CARRETA 02` (carroceria azul/lona): 383,73–1200,03 s, ainda presente no fim. Corredor vazio entre ~212 e ~384 s. | Auditoria visual (`resultados/intermediario/auditoria_a/`): folhas de fronteiras, assinaturas e eventos. Incerteza das fronteiras ~3–10 s conforme incluída ou não a entrada/saída completa do veículo. |
| **Ocupação do fosso** | **Cobertura (principal):** média 59,54% (mín. 52,98%, máx. 62,42%). **Altura (alternativa):** média 85,02% (mín. 79,63%, máx. 86,53%). Séries finais com **1201 amostras** cada (t = 0,0–1199,933 s, Δt 0,999–1,0 s). | Grade fixa de 25 pontos classificada uma vez e reaplicada a 6 quadros-chave (150 observações = **25 julgamentos efetivos**, pois a cena é quase estática — a grade não valida tendência temporal): viés +0,04 p.p., erro médio absoluto **1,27 p.p.** contra 60% manual constante; overlays de máscara/linha de contato conferidos (`auditoria_b/`). Correlação de Pearson entre cobertura e altura: **0,892** recalculada nas 1201 amostras finais (0,893 registrada na validação antes da correção de off-by-one) — é concordância entre os dois métodos, não acurácia contra referência física. |
| **Conchadas** | **23** conchadas: `ESCAVADEIRA 01 × CARRETA 01 = 6` (t = 0,1–170,5 s) e `ESCAVADEIRA 01 × CARRETA 02 = 17` (t = 408,1–1026,6 s). | Auditoria visual dos 23 eventos e de janelas em 0–1200 s (`auditoria_c/`): 23/23, 0 FP, 0 FN; nenhuma correção manual. |

A única escavadeira que carrega o corredor é a Volvo amarela (`ESCAVADEIRA 01`); a pá carregadeira e os caminhões ao fundo à direita não carregam o corredor e não entram na contagem.

## Como reproduzir

```bash
# Testes (77 testes)
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v

# Análise no vídeo bruto (~1,5–3 min) -> resultados/intermediario/*.json
PYTHONPATH=src .venv/bin/python -m fosso.cli analyze \
  --video "Desafio UFG 12-2026/desafio_fosso.mp4" --out-dir resultados/intermediario

# Se partir de JSONs sem validação manual, restaure-a (recalcula B com a grade manual, ~1 min)
PYTHONPATH=src .venv/bin/python resultados/intermediario/auditoria_b/gerar_b.py final

# Entregável principal: um render por análise (~4–5 min cada; --out diretório usa os nomes do contrato)
for a in trucks occupancy conchadas; do
  PYTHONPATH=src .venv/bin/python -m fosso.cli render \
    --video "Desafio UFG 12-2026/desafio_fosso.mp4" --data-dir resultados/intermediario \
    --out resultados/videos/ --analysis "$a"
done

# Extra opcional: vídeo combinado (~7 min)
PYTHONPATH=src .venv/bin/python -m fosso.cli render \
  --video "Desafio UFG 12-2026/desafio_fosso.mp4" --data-dir resultados/intermediario \
  --out resultados/videos/analise_fosso.mp4 --analysis all
```

- `--analysis` aceita `trucks`, `occupancy`, `conchadas` ou `all` (default). Se `--out` for um diretório existente (ou terminar em `/`), o arquivo é gravado com o nome do contrato (`analise_tempo_carretas.mp4`, `analise_ocupacao_fosso.mp4`, `analise_conchadas.mp4`).
- No render de `conchadas`, `trucks.json` é lido como contexto opcional para destacar a carreta ativa; sem ele o vídeo sai sem destaque.
- `PYTHONPATH=src .venv/bin/python -m fosso.cli all --video ... --out-dir resultados` faz `analyze` + `render` combinado.
- O `analyze` reaproveita a `validacao` manual já existente nos JSONs de ocupação; em um diretório novo ela não vem preenchida e precisa do passo `gerar_b.py final` (o comando avisa).
- Ambiente: `.venv` Python 3.11 com `opencv-python-headless 5.1.0`, `numpy 2.4.6`, `pillow 13.0.0`, `scipy 1.17.1`; `ffmpeg` do sistema. O vídeo bruto e o `INSTRUCOES.txt` não são alterados nem lidos pelo pipeline.
- A pasta `Desafio UFG 12-2026/` **não é versionada** (o `.gitignore` a exclui por conter instruções/chave), mas precisa permanecer no diretório local para reproduzir os comandos. Os vídeos de `resultados/videos/` também não são versionados (≈217–235 MiB cada; são regeneráveis pelos comandos acima) e ficam disponíveis no diretório de entrega. No pacote compartilhado de entrega, inclua `README.md`, `docs/`, `src/`, `tests/`, `config/`, `resultados/intermediario/` e `resultados/videos/` (não inclua `INSTRUCOES.txt`).

## Decisões tomadas

- **Entregável principal em 3 vídeos separados:** decisão do dono do projeto pela legibilidade; o combinado ficou como extra opcional.
- **Abordagem clássica, sem rede neural:** câmera fixa permite ROI manual (`config/rois.json`), segmentação por cor/textura/movimento, histerese e suavização temporal — rápido, determinístico, auditável e sem treinamento; trade-off é sensibilidade a limiares/iluminação.
- **Carretas:** fundo automático do corredor vazio (cluster k-means), maior componente conexa contra o fundo, histerese para entrada/saída e ID por assinatura visual de cor da carroceria/lona (a placa é ilegível). `CARRETA 01` tem carroceria escura; `CARRETA 02`, carroceria azul com lona/rolo preto.
- **Ocupação:** dois métodos independentes e comparados. *Cobertura* = pixels de material (textura local + croma Lab + limpeza morfológica) ÷ pixels do polígono do fosso. *Altura* = fração vertical preenchida por coluna até a borda livre do material. A cobertura é a exibida no vídeo; a altura é o segundo validador.
- **Conchadas:** energia de movimento nas zonas de coleta (fosso) e despejo (carroceria), derivadas do polígono `carregamento` (não de `extras`), com máquina de estados que conta 1 ciclo completo com despejo e só rearma após o braço sair da zona de despejo; atribuição ao `truck_id` ativo em `trucks.json` e destaque dessa carreta no overlay.
- **Dados e overlays:** JSONs intermediários versionados (`trucks.json`, `ocupacao_cobertura.json`, `ocupacao_altura.json`, `conchadas.json`), contrato congelado em `docs/CONTRATO_FRENTES.md`; vídeo renderizado em um único passe com encoder H.264.

## Limitações

- **Ocupação:** é fração de área aparente 2D na imagem, não volume/massa; não há referência física de fosso vazio/cheio. O método de altura superestima (~+25 p.p.) porque considera a coluna preenchida a partir do primeiro material, ignorando vãos e geometria inclinada. Oclusão por escavadeira/braço, contraluz, sombras e suavização (~21 s de mediana + EMA ~10 s) afetam o valor; a grade manual é de um único observador e tem 25 julgamentos efetivos (reaplicados a 6 quadros).
- **Carretas:** fronteiras de entrada/saída variam conforme o critério (primeiro/último contato visual vs. ponto de carga); re-ID por cor não distingue carretas visualmente idênticas; o método pressupõe que o corredor fica vazio em algum momento (aqui ~16% do vídeo).
- **Conchadas:** assume uma escavadeira e uma zona de despejo; o evento em t=0,1 s é um despejo já em curso no primeiro frame (confiança 0,49, ciclo iniciado antes do vídeo); no fim do vídeo um giro começa mas não chega a despejar e não é contado; o instante `t` marca a chegada do braço à zona de despejo (±0,5 s).
- **Geral:** sem reconstrução 3D ou calibração métrica (descartadas pelo prazo); modelo 3D e segmentação por rede neural ficaram fora do escopo por trade-off de tempo.

## Validação, auditoria e revisão

- Relatórios por frente com método, decisões, auditoria e limitações: `docs/frentes/frente-a.md` a `frente-d.md` (trazem nota de atualização pós-integração; o corpo descreve a entrega original de cada frente).
- Processo, decisões, uso de IA e como os números foram validados: `docs/processo-e-verificacao.md`.
- Evidências: `resultados/intermediario/auditoria_a/` (carretas), `auditoria_b/` (máscaras, grades, `validacao_manual.json`, `comparacao_metodos.json`, `gerar_b.py`), `auditoria_c/` (23 eventos, linha do tempo de energia, `correcoes.json`). As folhas de auditoria de C são evidência estática gerada durante a análise; os eventos são reproduzíveis por `cli analyze` (detecção automática, sem correções manuais).
- Pareceres em `docs/revisoes/`: revisor de código v1 (DEVOLVIDO) `20261221-1555-revisor-integracao.md`; revisor R2 (APROVADO) `20261221-1613-revisor-integracao-r2.md`; segunda opinião `20261221-1614-segunda-opiniao-integracao.md` e segunda opinião pós-R2 `20261221-1618-segunda-opiniao-integracao.md`; nota operacional preservada em `nota-regeneracao-conchadas.md`.
- **Ressalvas conhecidas (não bloqueantes; sem alteração de código/dados na entrega final):** `auditoria_b/comparacao_metodos.json` e `comparativo_series.png` foram gerados às 15:47 com a série anterior de 1200 amostras (diferenças ≤0,07 p.p. para a série final de 1201; não regenerados); `resultados/intermediario/overlay_preview.jpg` (15:29) antecede o ajuste final do overlay e é apenas preview histórico; em `pipeline.py` o reuso da `validacao` anterior é cego (não confere valores brutos) e `_write_json`/`_remover` não são atômicos (apaga o JSON antes de recalcular) — registrado pela segunda opinião de 16:18 e mantido sem refatoração.

## Estrutura do repositório

```
config/rois.json                 polígonos de corredor, fosso e carregamento (+ extras)
src/fosso/                       contracts, video_io, rois, overlay, trucks, occupancy, conchadas, pipeline, cli
tests/                           suíte unittest (77 testes)
docs/CONTRATO_FRENTES.md         contrato congelado entre as frentes
docs/frentes/                    relatórios das frentes A–D
docs/revisoes/                   pareceres e notas de revisão
docs/processo-e-verificacao.md   decisões, processo, uso de IA e validação dos números
resultados/intermediario/        JSONs finais + auditorias (A/B/C) + previews
resultados/videos/               vídeos finais (não versionados; regeneráveis pelo render)
```
