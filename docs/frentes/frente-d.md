# Frente D — Infraestrutura comum

> **Atualização pós-integração (21/12/2026):** o pipeline foi executado de ponta a ponta no vídeo bruto (`fosso.cli analyze` + render completo de 12.001 frames, ~6,5 min), a suíte final tem **77 testes OK** e os achados do revisor foram tratados (ver `README.md` e `docs/revisoes/`). O relatório abaixo registra o estado original da entrega da frente; os números finais e comandos atualizados estão no `README.md`.

## Entregáveis

- `config/rois.json` — ROIs em pixels do frame 1280×720 do vídeo bruto (câmera fixa).
- `src/fosso/video_io.py` — `probe`, `iter_frames`, `sample_frame`, `VideoEncoder`.
- `src/fosso/rois.py` — `load_rois`, `get_polygon`, `polygon_mask`.
- `src/fosso/overlay.py` — `draw_polygon`, `draw_truck_overlay`, `draw_occupancy_overlay`, `draw_conchadas_overlay`, `render_frame`.
- `src/fosso/pipeline.py` — `run_analyze`, `run_render`, `run_all`.
- `src/fosso/cli.py` — `python -m fosso.cli analyze|render|all`.
- `tests/test_video_io.py`, `tests/test_rois.py`, `tests/test_overlay.py`, `tests/test_cli.py`.
- `resultados/intermediario/rois_preview.jpg` — ROIs desenhados sobre frame real (t=60 s).
- `resultados/intermediario/overlay_preview.jpg` — `render_frame` sobre frame real (t=120 s) com payloads de exemplo. Gerado às 15:29, antes do ajuste final do destaque da carreta em conchadas; como em t=120 s a `CARRETA 01` está ativa, o preview não é afetado, mas não reflete o render final (os vídeos finais estão em `resultados/videos/`).

## ROIs (`config/rois.json`)

Coordenadas definidas olhando frames reais extraídos do vídeo bruto (t=0, 60, 120, 600, 1100 s), com grade de 50/100 px sobreposta. A câmera é fixa, então um único conjunto vale para todo o vídeo.

| Polígono | Área (px) | Conteúdo |
|---|---|---|
| `corredor` | ~69 400 | faixa à esquerda entre a parede e a borda do fosso; inclui a pista de terra onde a carreta branca/vermelha estaciona (carroceria em x≈185–270, y≈440–555) e o piso de manobra até a base do fosso. |
| `fosso` | ~123 500 | interior do fosso: pilha de material (x≈420–730, y≈360–650) mais a parede interna direita visível em sombra (x≈730–920). Exclui o piso superior iluminado e a rampa azul da base. |
| `carregamento` | ~74 800 | região da escavadeira Volvo amarela no topo do corredor (≈x 180–436, y 266–430, onde ficam cabine, lança e esteira) mais a área de carroceria da carreta no corredor (até y≈610). Sobrepõe intencionalmente `corredor` e a borda do `fosso`. |

`extras` (opcionais, não usados pelas outras frentes): `descricao`, `zona_coleta` (material do fosso ao alcance da caçamba, ~23 600 px), `zona_despejo` (caçamba da carreta no corredor, x≈186–286, y≈436–528), `zona_cabine` (cabine/lança da Volvo, x≈320–430, y≈292–360). `get_polygon` procura em `poligonos` e depois em `extras`.

## Decisões de implementação

- **video_io**: `probe` usa `cv2.VideoCapture` (`frame_count/fps` = duração). `iter_frames` usa `read` no passo e `grab` nos frames pulados, timestamps `idx/fps`. `sample_frame` posiciona por `CAP_PROP_POS_FRAMES` (`round(t*fps)`). `VideoEncoder` alimenta `ffmpeg` por pipe `rawvideo bgr24` → `libx264 -pix_fmt yuv420p -preset veryfast -crf 20 -movflags +faststart` (sem áudio); `write` valida shape/dtype; `close` é idempotente, lê stderr, fecha os pipes e levanta `RuntimeError` se o ffmpeg retornar código ≠ 0. Caminho do binário configurável por `FFMPEG_BIN`.
- **rois**: `load_rois` valida que o JSON é objeto com `poligonos` (objeto); `get_polygon` procura em `poligonos` e depois em `extras` (lista direta ou `{"poligono"|"pontos": [...]}`) e retorna `(N,2) int32`, levantando `KeyError`/`ValueError` se faltar ou for degenerado. `polygon_mask` usa `cv2.fillPoly` e retorna `bool (H,W)`.
- **overlay**: polígonos desenhados com OpenCV (preenchimento translúcido + contorno 3 px AA); textos com Pillow (`Arial Unicode.ttf` do sistema → Arial → DejaVu → default) em painéis arredondados translúcidos, com acentos e seta `→`, desenhados em tile RGBA pequeno e compostos só na região do painel (sem converter o frame inteiro). Cores BGR: carretas laranja `(0,170,255)`, ocupação verde `(70,220,90)`, conchadas azul `(255,110,60)`.
  - Carretas: painel no topo esquerdo com `CARRETA NO CORREDOR`, ID + tempo decorrido (`mm:ss`, ou `hh:mm:ss` se ≥ 1 h) da `TruckEvent` ativa (`start_s <= t <= end_s`); sem ativa → `CORREDOR VAZIO`. Payload `None`/vazio → `CORREDOR VAZIO`.
  - Ocupação: usa a última amostra com `sample.t <= t` (se não houver, a primeira; vazio/None → `--`), texto `OCUPAÇÃO DO FOSSO: XX%` (arredondado) + barra de progresso abaixo do painel.
  - Conchadas: agrega eventos com `event.t <= t` por escavadeira × carreta; destaca em amarelo as linhas da carreta "ativa" (último `truck_id` não nulo entre os eventos até `t`); sem eventos até `t` → `0 conchadas`; `truck_id` nulo aparece como `sem carreta`.
  - `render_frame` chama só as análises com payload não `None` (todos `None` → frame intacto) e adiciona um relógio `t = mm:ss` no canto superior direito quando há ao menos um payload.
  - Painéis fixos: carretas em (14, 80), ocupação em (14, 172) + barra, conchadas ancorado no canto inferior esquerdo (14, 706).
- **pipeline**: imports de `fosso.trucks`, `fosso.occupancy`, `fosso.conchadas` são preguiçosos, dentro de `run_analyze`. Cada etapa (A; B cobertura; B altura; C) é isolada em `try/except`: falha registra mensagem clara em stderr e continua as demais; retorno ≠ 0 se houve qualquer falha. C recebe o payload de A (ou `None` se A falhou). `render` lê os JSONs de `--data-dir` tolerando arquivo ausente/ilegível (aviso em stderr e segue); `ocupacao_cobertura.json` é o principal; `--analysis` específico exige o payload correspondente (erro se ausente) e nomeia a saída conforme o contrato (`_ANALYSIS_OUTPUT`: all→`analise_fosso.mp4`, trucks→`analise_tempo_carretas.mp4`, occupancy→`analise_ocupacao_fosso.mp4`, conchadas→`analise_conchadas.mp4`). `all` grava intermediários em `<out-dir>/intermediario` e vídeo em `<out-dir>/videos/analise_fosso.mp4`; mesmo com falha no analyze, tenta renderizar o que existir.
- **cli**: `argparse` com subcomandos `analyze` (`--video`, `--out-dir`, `--rois`), `render` (`--video`, `--data-dir`, `--out`, `--analysis`, `--rois`) e `all` (`--video`, `--out-dir`, `--rois`). Defaults do contrato (`INTERMEDIATE_REL`, `ROIS_REL`, `--analysis all`). Código de saída 0/1.

## Comandos

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
PYTHONPATH=src .venv/bin/python -m fosso.cli analyze --video "Desafio UFG 12-2026/desafio_fosso.mp4" --out-dir resultados/intermediario
PYTHONPATH=src .venv/bin/python -m fosso.cli render --video "Desafio UFG 12-2026/desafio_fosso.mp4" --data-dir resultados/intermediario --out resultados/videos/analise_fosso.mp4 [--analysis all|trucks|occupancy|conchadas]
PYTHONPATH=src .venv/bin/python -m fosso.cli all --video "Desafio UFG 12-2026/desafio_fosso.mp4" --out-dir resultados
```

## Testes

- `tests/test_video_io.py` (6 testes): `probe` (dimensões/fps/frame_count/duração) e arquivo ausente; `iter_frames` simples e `step=2` (cores dos frames e timestamps); `sample_frame` em t=0 e t=0,2 e t fora do vídeo; `VideoEncoder` gera MP4 H.264 legível (frame_count, fps, cor decodificada) e `close` idempotente; frame inválido → `ValueError`.
- `tests/test_rois.py` (5 testes): `config/rois.json` real (3 polígonos + extras dentro de 1280×720, máscaras > 10 000 px), `load_rois()` no caminho default, JSON inválido/ausente, `get_polygon` com nome errado/polígono degenerado, `polygon_mask` (quadrado, triângulo, fora do frame).
- `tests/test_overlay.py` (7 testes): `draw_polygon` (altera frame, retorna o mesmo objeto, < 3 pontos), `draw_truck_overlay` (ativa, vazia, `None`, `events: []`, > 1 h, `end_s` inclusivo), `draw_occupancy_overlay` (amostras, `None`/vazios, antes da primeira), escolha da última amostra ≤ t (t=25 usa 62,3%, não 80%), `draw_conchadas_overlay` (acumulado até t, vazios, antes do 1º evento), `render_frame` combinado/isolado/sem payloads, acentos e frame pequeno (40×60) sem quebrar.
- `tests/test_cli.py` (14 testes, com stubs em `sys.modules` para `fosso.trucks`, `fosso.occupancy` e `fosso.conchadas` — não dependem das frentes A/B/C): `--help` de todos os subcomandos; nomes de saída por `--analysis`; `analyze` grava os 4 JSONs e passa payload de A para C; falha só em `altura` → rc ≠ 0 mas grava os demais; módulos ausentes → rc ≠ 0 com erro claro; ROIs ausente → rc ≠ 0; `render all` (MP4 64×48, 6 frames, 10 fps), `render` por análise específica, `occupancy` usa `ocupacao_cobertura.json` (saída idêntica com ou sem `ocupacao_altura.json`), ausência parcial de JSON em `all` gera vídeo sem erro, análise específica sem payload → rc ≠ 0 sem arquivo, `--analysis` inválido → `ValueError`; `all` gera intermediários + vídeo; `all` com falha em C ainda renderiza e retorna rc ≠ 0.

Resultado na entrega original desta frente: `Ran 54 tests ... OK` (incluindo `test_contracts.py` e testes das frentes B/C já presentes). Suíte final da integração: **77 testes OK** (`Ran 77 tests ... OK`) — ver nota no topo. Somente os 4 arquivos de teste desta frente: 6 + 5 + 7 + 14 = 32 testes, todos OK.

## O que foi verificado

- Frames reais extraídos do vídeo bruto com ffmpeg (t=0, 60, 120, 600, 1100 s) e conferência visual dos ROIs em `resultados/intermediario/rois_preview.jpg` (grade + polígonos desenhados via `draw_polygon`). `frame` real = 1280×720 conforme contrato.
- `overlay_preview.jpg` gerado chamando `render_frame` em frame real (t=120 s) com payloads de exemplo: carreta ativa `CARRETA 02` com tempo `00:25`, ocupação 62% com barra, conchadas por escavadeira × carreta (linha da carreta ativa em amarelo). Acentos e seta conferidos visualmente.
- Teste ponta a ponta de `pipeline.run_render(..., analysis="all")` sobre clipe real de 4 s extraído com ffmpeg (`-ss 90 -t 4`): 42 frames de entrada → 42 frames de saída, 1280×720 a 10 fps, `codec_name=h264`, `pix_fmt=yuv420p`, ~0,97 s de render + encode (≈ 23 ms/frame, projeção ≈ 4,6 min para os 12 000 frames). Frame de saída inspecionado visualmente: cores/overlay corretos após encode.
- `ffprobe` do bruto: 1280×720, 10 fps, 12 001 frames, 1200,03 s.

## O que NÃO foi verificado

- `analyze` real com as frentes A/B/C concluídas: no momento da entrega `src/fosso/trucks.py` e `src/fosso/conchadas.py` ainda não existiam (somente `occupancy.py`); `analyze`/pipeline foram validados com stubs em teste e com o `render` real acima. O integrador deve rodar `analyze`/`all` quando A, B e C estiverem prontas.
- Render completo dos 12 001 frames do vídeo bruto (só o clipe de 4 s); tempo e tamanho finais não medidos.
- As 3 saídas específicas (`--analysis trucks|occupancy|conchadas`) foram testadas em vídeo sintético 64×48 e com o mapa de nomes do contrato; não geradas em vídeo real (a CLI recebe `--out` explícito — o nome por análise está em `pipeline._ANALYSIS_OUTPUT` e depende de quem chama `render`).
- Robustez visual dos ROIs durante todo o vídeo: conferido visualmente em 5 timestamps (0, 60, 120, 600, 1100 s). Se a frente B/C precisar de ajuste fino de borda em `fosso`/`corredor`, avisar o integrador (não editar `config/rois.json` por conta própria).

## Limitações e sugestões para integração

- **(Superado na integração — ver nota no topo e `README.md`.)** `draw_occupancy_overlay` e `draw_conchadas_overlay` recebem só o próprio payload; a "carreta ativa" no painel de conchadas é heurística (último `truck_id` não nulo em eventos ≤ t), não consulta `trucks.json`. Na versão integrada, `render_frame` recebe a carreta ativa de `trucks.json` (inclusive em `--analysis conchadas`).
- `render` sem nenhum JSON em `all` gera vídeo sem overlay com aviso em stderr (rc 0); análise específica sem o JSON exigido falha com rc 1.
- `run_analyze(video_path, out_dir, rois_path=ROIS_REL) -> int`, `run_render(video_path, data_dir, out_path, analysis="all", rois_path=ROIS_REL) -> str`, `run_all(video_path, out_dir, rois_path=ROIS_REL) -> int`. O `--analysis` da CLI grava em `--out` exatamente o caminho informado; para os nomes por análise do contrato, usar `pipeline._ANALYSIS_OUTPUT[analysis]` em `resultados/videos/`.
- `extras` de `config/rois.json` (`zona_coleta`, `zona_despejo`, `zona_cabine`) estão disponíveis via `get_polygon(rois, nome)` caso B/C queiram refinar.
