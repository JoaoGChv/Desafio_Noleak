# Revisão pós-correções (R2) — integração do Desafio Noleak

Data: 21/12/2026
Repositório: `/Users/joao/Desafio_noleak`
Parecer anterior: `docs/revisoes/20261221-1555-revisor-integracao.md`

## O que foi verificado nesta rodada

- **Testes**: `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → **Ran 77 tests ... OK** (2,06 s). `py_compile` em todos os `src/fosso/*.py` e `tests/*.py` sem erros.
- **A1 — README/documentação**:
  - `README.md` (74 linhas) existe e cobre visão geral, resultados finais (2 carretas, ocupação 59,5%/85,0% com MAE 1,27 p.p., 23 conchadas 6/17), comandos de reprodução (testes/analyze/`gerar_b.py final`/render/all), decisões, limitações, validação/auditoria e estrutura; specs do vídeo batem com o ffprobe (1280×720, 10 fps exatos, H.264 yuv420p + faststart, 12.001 frames, 1200,1 s, 217 MiB, sem áudio).
  - `resultados_pelo_que_chegamos.txt` não está mais na raiz; nota preservada em `docs/revisoes/nota-regeneracao-conchadas.md` (703 bytes).
  - Notas de atualização pós-integração no topo de `docs/frentes/frente-b.md` (linha 3: 1201 amostras, 59,54%/85,02%, 150 pontos, MAE 1,27, r 0,893, 77 testes) e `docs/frentes/frente-d.md` (linha 3: pipeline executado ponta a ponta, 77 testes, achados tratados).
  - `.gitignore` criado (`.venv/`, `__pycache__/`, `*.pyc`, `.DS_Store`, `Desafio UFG 12-2026/`).
- **M1 — validação de B preservada**:
  - `src/fosso/pipeline.py:60-71` (`_validacao_existente`) lê a `validacao` do JSON anterior (ignora o placeholder `{"status": ...}`) e `run_analyze` a repassa em `config={"validacao": ...}` (linhas 123-130); aviso em stderr ajustado (linhas 90-95); `_remover` antes de recalcular evita deixar JSON antigo em caso de falha.
  - JSONs finais em `resultados/intermediario/`: `ocupacao_cobertura.json` e `ocupacao_altura.json` com **1201 amostras** (t = 0..1199,933 s, Δt 0,999–1,0 s), `pct` em [0,100] (cobertura 52,98–62,42; altura 79,63–86,53), `summary` recomputado bate com as amostras; `validacao` completa presente (cobertura: 150 pontos, viés +0,04 p.p., MAE 1,27 p.p.; altura: Pearson 0,893, erro vs grade 25,25 p.p.). `gerar_b.py final` continua documentado no README para partida do zero.
  - Teste novo `tests/test_cli.py:230` cobre preservação da validação e remoção do JSON em falha.
- **M2 — destaque da carreta ativa**:
  - `src/fosso/overlay.py:207-214` (`_active_truck_at`) e `draw_conchadas_overlay(..., active_truck=None)` (linha 216); `render_frame` passa `active_truck=_active_truck_at(trucks_payload, t)` (linhas 247-252). Sem `trucks_payload`, não destaca (heurística antiga removida).
  - Conferido nos frames do vídeo final: t=250 s → `CORREDOR VAZIO` e linha `ESCAVADEIRA 01 → CARRETA 01: 6` em branco (sem destaque); t=10 s → `CARRETA 01` em amarelo; t=600 s e t=1180 s → `CARRETA 02` em amarelo. Teste em `tests/test_overlay.py:113-114`.
- **M3 — nomes por `--analysis`**:
  - `src/fosso/pipeline.py:188-189`: se `--out` é diretório (ou termina em `/`), grava `<out>/_ANALYSIS_OUTPUT[analysis]`; teste `tests/test_cli.py:219` cobre `--analysis trucks` com diretório. `_fps_saida` (linhas 81-83) arredonda 10,00056 → 10; saída final com `r_frame_rate=avg_frame_rate=10/1`.
- **Vídeo final (`resultados/videos/analise_fosso.mp4`)**:
  - `ffprobe`: H.264 High, `yuv420p`, 1280×720, 12001 frames, 10/1 fps, 1200,1 s, 227.395.766 bytes, apenas vídeo (sem áudio); `moov` (offset 36) antes de `mdat` (146785) → +faststart.
  - Frames extraídos em pasta temporária (t=10, 250, 600, 1180) conferidos visualmente: `CARRETA 01 ativa 00:09` / `CARRETA 02 ativa 03:36` / `13:16`, `CORREDOR VAZIO` em t=250; `OCUPAÇÃO DO FOSSO: 59% / 58% / 61% / 62%`; conchadas `1 / 6 / (6+4) / (6+17)`. Valores arredondados conferem com os JSONs finais de 1201 amostras.
- **JSONs (consistência cruzada)**:
  - `trucks.json`: `CARRETA 01` 0,0–212,24 (`still_present_at_end=false`), `CARRETA 02` 383,73–1200,03 (`true`).
  - `conchadas.json`: 23 eventos ordenados; todo `truck_id` existe em `trucks.json` e `t` dentro de `[start_s, end_s]`; nenhum evento no corredor vazio (212,24–383,73); `counters` recomputados = 6 e 17, iguais aos entregues.
  - Schemas `fosso.trucks.v1`, `fosso.occupancy.v1` (x2), `fosso.conchadas.v1` corretos.
- **Segurança**: sem segredos/`.env`/`INSTRUCOES.txt` lidos ou expostos; nenhum comando destrutivo executado; artefatos finais não foram alterados por esta revisão.

## Itens remanescentes (não bloqueantes)

- **Baixo — nota antiga em `docs/frentes/frente-b.md:113-115`**: a seção 9 ainda descreve o comportamento antigo ("`cli analyze` ... sobrescrevendo a validação"). Já há a nota de atualização correta no topo do arquivo (linha 3); opcionalmente acrescentar "(resolvido na integração — ver nota no topo)" no item.
- **Baixo — `frente-d.md:74-76`**: a seção de limitações ainda diz que `draw_conchadas_overlay` usa heurística de último `truck_id` e que `render` grava exatamente em `--out`; superado pela nota do topo e pelo README, mas vale um "resolvido" para quem ler só o final do arquivo.
- **Baixo — duração do final vs. bruto**: o vídeo final tem 1200,1 s (12001 frames a 10/1 fps) contra 1200,03 s do bruto (10,00056 fps). São 67 ms de diferença (~0,7 frame), mesma contagem de frames e ordem; aceitável e documentado no README.
- **Baixo — `.DS_Store` na raiz e `__pycache__/` em `src/`/`tests/`**: já cobertos pelo `.gitignore`; não são versionados e não afetam a entrega.
- **Baixo — B3**: folhas de auditoria de C seguem como evidência estática (registrado no README, linha 59); sem script gerador versionado.

## Conclusão

Achados A1, M1, M2 e M3 resolvidos e verificados. Os 5 testes adicionados (72 → 77) passam; os JSONs finais são internamente consistentes e coerentes com o vídeo final re-renderizado; a documentação consolidada atende ao requisito do desafio; não há segredos nem artefatos bloqueantes. Restam apenas ajustes cosméticos de documentação histórica e limpeza já coberta pelo `.gitignore`.

**APROVADO**
