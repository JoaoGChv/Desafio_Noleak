# Contrato congelado entre as frentes

Versão 1 — congelado em 21/12/2026 antes do disparo das frentes. Alterações só pelo integrador (sessão principal) com aviso às frentes. Não editar `src/fosso/contracts.py` nem este arquivo sem o integrador.

## Regras gerais (todas as frentes)

- Trabalhar somente dentro de `/Users/joao/Desafio_noleak`.
- Proibido ler `.env`, chaves ou `Desafio UFG 12-2026/INSTRUCOES.txt`; não expor segredos.
- Não apagar imagens/volumes/containers Docker nem bancos; não fazer `git push`; não commitar (o repositório ainda não é git).
- Não instalar novas dependências sem autorização: usar `.venv/bin/python` (opencv-python-headless, numpy, pillow, scipy) e `ffmpeg`.
- Não editar arquivos de outra frente. Se faltar algo no contrato, registrar suposição no relatório da frente e avisar o integrador na resposta final.
- Modelo: herdar o da sessão; não trocar modelo.
- Declarar sempre o que foi verificado e o que não foi; reportar bloqueios em vez de inventar resultados.
- Prazo de cada frente: **entregar até 15:50** (horário local). Priorizar funcionamento + testes + resultado parcial verificável sobre perfeição.

## Estrutura de pastas e donos

```
config/rois.json                         D
src/fosso/__init__.py                    integrador (congelado)
src/fosso/contracts.py                   integrador (congelado)
src/fosso/video_io.py                    D
src/fosso/rois.py                        D
src/fosso/overlay.py                     D
src/fosso/pipeline.py                    D
src/fosso/cli.py                         D
src/fosso/trucks.py                      A
src/fosso/occupancy.py                   B
src/fosso/conchadas.py                   C
tests/test_contracts.py                  integrador
tests/test_video_io.py                   D
tests/test_rois.py                       D
tests/test_overlay.py                    D
tests/test_cli.py                        D
tests/test_trucks.py                     A
tests/test_occupancy.py                  B
tests/test_conchadas.py                  C
docs/frentes/frente-a.md                 A
docs/frentes/frente-b.md                 B
docs/frentes/frente-c.md                 C
docs/frentes/frente-d.md                 D
docs/revisoes/                           revisor (depois)
resultados/intermediario/                artefatos JSON/preview de todas (cada uma só nos seus arquivos)
resultados/videos/                       render final
```

## Vídeo e saída

- Entrada: `Desafio UFG 12-2026/desafio_fosso.mp4` — 1280×720, 10 fps, ~1200,03 s, sem áudio. Frames em BGR (`uint8`), timestamps em segundos a partir do início do vídeo.
- Saída (vídeo final combinado): `resultados/videos/analise_fosso.mp4` — 1280×720, 10 fps, H.264 (`libx264`, `yuv420p`, `+faststart`), mesma duração e ordem de frames do original. Sem áudio.
- `--analysis trucks|occupancy|conchadas` gera respectivamente `analise_tempo_carretas.mp4`, `analise_ocupacao_fosso.mp4`, `analise_conchadas.mp4` em `resultados/videos/`.
- `OUT_*`, nomes e schemas também estão em `src/fosso/contracts.py`.

## Configuração de ROIs — `config/rois.json` (dono: D)

Coordenadas em pixels do frame 1280×720. Estrutura:

```json
{
  "video": {"width": 1280, "height": 720, "fps": 10.0},
  "poligonos": {
    "corredor": [[x, y], ...],
    "fosso": [[x, y], ...],
    "carregamento": [[x, y], ...]
  },
  "extras": {}
}
```

- `poligonos.corredor`: faixa do corredor à esquerda onde as carretas param.
- `poligonos.fosso`: interior do fosso (material + paredes internas visíveis), excluindo corredor/mureta externa.
- `poligonos.carregamento`: região da escavadeira que carrega o corredor + carroceria da carreta.
- `extras`: chaves opcionais definidas por D (ex.: `zona_coleta`, `zona_despejo`, `zona_cabine`) e `descricao` textual. A/B/C devem funcionar só com `poligonos` (usando `extras` se existir; senão derivam da própria região).
- D deve salvar `resultados/intermediario/rois_preview.jpg` com os polígonos desenhados sobre um frame real e conferir visualmente antes de encerrar.

## Assinaturas congeladas

Todas as funções abaixo são importáveis com `PYTHONPATH=src` (ou via `.venv`). Frames BGR `np.ndarray` `uint8` (H, W, 3).

```python
# fosso.video_io
probe(path: str) -> VideoInfo
iter_frames(path: str, step: int = 1) -> Iterator[tuple[float, np.ndarray]]  # (t_s, frame), step em frames
sample_frame(path: str, t_s: float) -> np.ndarray
class VideoEncoder:  # context manager: __init__(out_path, width, height, fps), write(frame_bgr), close()
    ...

# fosso.rois
load_rois(path: str = "config/rois.json") -> dict
get_polygon(rois: dict, nome: str) -> np.ndarray  # (N, 2) int32
polygon_mask(shape: tuple[int, int], pontos) -> np.ndarray  # (H, W) bool

# fosso.trucks (A)
analyze_trucks(video_path: str, rois: dict, config: dict | None = None) -> dict  # schema fosso.trucks.v1

# fosso.occupancy (B)
analyze_occupancy(video_path: str, rois: dict, method: str = "cobertura", config: dict | None = None) -> dict
# method: "cobertura" (principal) ou "altura" (alternativa). schema fosso.occupancy.v1

# fosso.conchadas (C)
analyze_conchadas(video_path: str, rois: dict, trucks: dict | None = None, config: dict | None = None) -> dict
# trucks: payload fosso.trucks.v1 ou None (truck_id fica None). schema fosso.conchadas.v1

# fosso.overlay (D) — podem desenhar no frame recebido e retorná-lo
draw_polygon(frame, pontos, color_bgr, label: str | None = None, alpha: float = 0.25) -> np.ndarray
draw_truck_overlay(frame, rois: dict, trucks_payload: dict | None, t: float) -> np.ndarray
draw_occupancy_overlay(frame, rois: dict, occupancy_payload: dict | None, t: float) -> np.ndarray
draw_conchadas_overlay(frame, rois: dict, conchadas_payload: dict | None, t: float) -> np.ndarray
render_frame(frame, t: float, rois: dict, trucks_payload=None, occupancy_payload=None, conchadas_payload=None) -> np.ndarray
```

Regras de overlay:
- `draw_truck_overlay`: desenha o polígono do corredor e mostra o ID da carreta ativa e o tempo decorrido `mm:ss` (ou `hh:mm:ss` se passar de 1 h) a partir de `start_s`; se não houver carreta ativa, indicar `CORREDOR VAZIO`. Considera ativa a `TruckEvent` com `start_s <= t <= end_s`.
- `draw_occupancy_overlay`: desenha o polígono do fosso e um medidor/percentual `OCUPAÇÃO DO FOSSO: XX%`, usando a última amostra com `sample.t <= t` (se não houver, a primeira; se vazio, `--`).
- `draw_conchadas_overlay`: desenha a região de `carregamento` e os contadores acumulados por escavadeira × carreta até `t` (eventos com `event.t <= t`), destacando a carreta ativa se houver; se não houver eventos, indicar `0 conchadas`.
- `render_frame`: compõe as três análises quando os payloads forem fornecidos; payload `None` não desenha aquela análise. Deve funcionar com frames sintéticos nos testes.
- Fonte com acentos (ex.: DejaVuSans ou fonte do sistema); texto legível em 1280×720.

## Formato dos dados intermediários (JSON UTF-8, tempos em segundos float)

### `resultados/intermediario/trucks.json` — A

```json
{
  "schema": "fosso.trucks.v1",
  "events": [
    {
      "id": "CARRETA 01",
      "start_s": 0.0,
      "end_s": 1180.3,
      "still_present_at_end": false,
      "confidence": 0.9,
      "visual_signature": "opcional: descrição/resumo visual"
    }
  ]
}
```

IDs no formato `CARRETA 01`, `CARRETA 02`…; eventos ordenados por `start_s`; sem sobreposição no corredor. Carreta presente no fim do vídeo tem `end_s = duração do vídeo` e `still_present_at_end = true`. `duration_s` não é obrigatório (consumidor calcula `end_s - start_s`). A primeira entrada da mesma carreta (mesma assinatura visual) mantém o mesmo ID.

### `resultados/intermediario/ocupacao_cobertura.json` e `ocupacao_altura.json` — B

```json
{
  "schema": "fosso.occupancy.v1",
  "method": "cobertura",
  "roi_area_px": 123456,
  "samples": [{"t": 0.0, "pct": 62.3}],
  "summary": {"min_pct": 61.0, "max_pct": 64.0, "mean_pct": 62.5, "p50_pct": 62.4, "n_samples": 1200},
  "validacao": {}
}
```

- `method`: `"cobertura"` ou `"altura"`; arquivos separados (`OCCUPANCY_COBERTURA_FILE` / `OCCUPANCY_ALTURA_FILE`).
- `samples`: ordenadas por `t`, pelo menos 1 amostra a cada 2 s (recomendado 1 s), `pct` float em `[0, 100]` já suavizado.
- `summary` calculado por `fosso.contracts.occupancy_payload`.
- `validacao`: objeto livre (ex.: erro médio vs. grade de pontos, nº de quadros auditados).
- B deve entregar as **duas** abordagens e comparar em `docs/frentes/frente-b.md`, com imagens de máscara/medição em `resultados/intermediario/auditoria_b/`.

### `resultados/intermediario/conchadas.json` — C

```json
{
  "schema": "fosso.conchadas.v1",
  "events": [
    {"t": 12.4, "excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "confidence": 0.8}
  ],
  "counters": [
    {"excavator_id": "ESCAVADEIRA 01", "truck_id": "CARRETA 01", "count": 3}
  ]
}
```

- `events` ordenados por `t`; `truck_id` deve ser um ID existente em `trucks.json` (ou `null` se não atribuído); escavadeiras nomeadas `ESCAVADEIRA 01` (Volvo amarela do corredor), `ESCAVADEIRA 02`… se houver outra que carregue carreta do corredor.
- `counters` é o agregado por escavadeira × carreta (pode vir de `fosso.contracts.conchadas_payload`).
- C deve salvar auditoria (folhas de contato/eventos candidatos) em `resultados/intermediario/auditoria_c/` e o relatório em `docs/frentes/frente-c.md`.

## CLI e pipeline — D

Comandos congelados (imports das frentes A/B/C devem ser preguiçosos, dentro da função do comando, para a CLI funcionar mesmo antes de todas terminarem):

```bash
PYTHONPATH=src .venv/bin/python -m fosso.cli analyze --video "Desafio UFG 12-2026/desafio_fosso.mp4" --out-dir resultados/intermediario
PYTHONPATH=src .venv/bin/python -m fosso.cli render --video "Desafio UFG 12-2026/desafio_fosso.mp4" --data-dir resultados/intermediario --out resultados/videos/analise_fosso.mp4 [--analysis all|trucks|occupancy|conchadas]
PYTHONPATH=src .venv/bin/python -m fosso.cli all --video "Desafio UFG 12-2026/desafio_fosso.mp4" --out-dir resultados
```

- `analyze`: roda A → grava `trucks.json`; roda B nos dois métodos → grava `ocupacao_cobertura.json` e `ocupacao_altura.json`; roda C passando o payload de A → grava `conchadas.json`. Se uma frente falhar, registrar erro claro e continuar as demais se possível (retornar código diferente de zero ao final).
- `render`: carrega `trucks.json`, `ocupacao_cobertura.json` (principal), `conchadas.json` do `--data-dir` e renderiza o vídeo. Aceita `--analysis` (default `all`).
- `all`: equivalente a `analyze` + `render` (intermediários em `<out-dir>/intermediario`, vídeo em `<out-dir>/videos/analise_fosso.mp4`).
- `pipeline.py` expõe `run_analyze(...)`, `run_render(...)`, `run_all(...)` usados pela CLI.

## Testes

Comando único por frente (a partir da raiz do projeto):

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v
```

Cada frente deve criar seus testes com `unittest` (sem dependências novas), usando dados sintéticos quando possível; testes não podem depender de arquivos de outra frente ainda não concluída. Resultado parcial verificável obrigatório por frente:

- **A:** `resultados/intermediario/trucks.json` real + auditoria visual + `docs/frentes/frente-a.md`.
- **B:** `ocupacao_cobertura.json` e `ocupacao_altura.json` reais + imagens de auditoria + `docs/frentes/frente-b.md`.
- **C:** `conchadas.json` real + auditoria + `docs/frentes/frente-c.md`.
- **D:** `config/rois.json`, `resultados/intermediario/rois_preview.jpg`, overlay de exemplo em `resultados/intermediario/overlay_preview.jpg` + `docs/frentes/frente-d.md`.
