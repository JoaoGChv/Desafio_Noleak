# Parecer de revisão — integração do Desafio Noleak

Data: 21/12/2026 (parecer salvo em `docs/revisoes/20261221-1555-revisor-integracao.md`)
Repositório: `/Users/joao/Desafio_noleak` (ainda não é git; inspeção direta dos arquivos)
Etapa: revisão final da integração (frentes A–D + pipeline + artefatos)

## Resumo executivo

A integração está funcional e os números centrais são coerentes entre código, JSONs, documentação das frentes e vídeo final. Rodei a suíte completa (72 testes OK), validei os JSONs com script próprio, verifiquei o vídeo final por `ffprobe` e por extração/conferência visual de 4 frames (t = 10, 250, 600 e 1180 s), e rodei `fosso.cli all` de ponta a ponta em um clipe real de 4 s em pasta temporária (sem tocar nos artefatos finais).

O que impede o aceite imediato: (1) falta a documentação final curta e consolidada pedida no desafio (decisões/limitações/validação/resultados) e há um arquivo-sucata na raiz; (2) o comando principal `cli analyze` (e `cli all`) sobrescreve a `validacao` manual de B com placeholder, de modo que os JSONs entregues não são reproduzidos só pelos comandos do contrato sem lembrar do `gerar_b.py final`. Ambos são corrigíveis rapidamente até o prazo.

## O que foi verificado

- **Testes**: `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -v` → **Ran 72 tests ... OK** (2,1 s).
- **JSONs (script de consistência próprio)**:
  - `trucks.json`: schema `fosso.trucks.v1`; 2 eventos ordenados sem sobreposição (`CARRETA 01` 0,0–212,24 s, `still_present_at_end=false`; `CARRETA 02` 383,73–1200,03 s, `still_present_at_end=true`); `meta.duration_s=1200.033`.
  - `ocupacao_cobertura.json` / `ocupacao_altura.json`: schema `fosso.occupancy.v1`, métodos corretos, 1200 amostras cada, timestamps ordenados com Δt em 0,999–1,0 s (0–1198,933 s), `pct` em [0,100] (cobertura 53,05–62,40; altura 79,76–86,54); `summary` bate com a recomputação (médias 59,534% e 85,022%, p50 59,934% e 85,566%, n=1200); `roi_area_px=123524` igual nos dois; `validacao` com 150 pontos/6 quadros, MAE 1,27 pp, viés +0,04 pp, Pearson 0,893; detalhes dos 6 quadros coerentes com `comparacao_metodos.json`.
  - `conchadas.json`: schema `fosso.conchadas.v1`; 23 eventos ordenados (0,1–1026,64 s); todo `truck_id` existe em `trucks.json` e todo `t` cai dentro de `[start_s, end_s]` do evento correspondente (EV01–EV06 = `CARRETA 01`; EV07–EV23 = `CARRETA 02`); nenhum evento no intervalo de corredor vazio (212,24–383,73 s); `counters` recomputados = 6 e 17, batendo com eventos e docs.
- **Vídeo final (`resultados/videos/analise_fosso.mp4`)**:
  - `ffprobe`: H.264 High, `yuv420p`, 1280×720, 12001 frames, 1200,028 s, 227.429.498 bytes (217 MiB), apenas stream de vídeo (sem áudio), fps `50003/5000` (10,0006, mesmo avg_frame_rate do bruto `120010000/12000333`); `moov` antes de `mdat` (offset 36 vs 146767) → `+faststart` confirmado.
  - Bruto: 12001 frames, 1200,033 s → mesma contagem de frames e duração dentro de 6 ms.
  - **Conferência visual** de frames extraídos do vídeo final (pasta temporária; artefatos finais não foram alterados):
    - t=10 s: `CARRETA 01 ativa 00:10`, `OCUPAÇÃO DO FOSSO: 59%`, `ESCAVADEIRA 01 → CARRETA 01: 1`;
    - t=250 s: `CORREDOR VAZIO`, `OCUPAÇÃO DO FOSSO: 58%`, `ESCAVADEIRA 01 → CARRETA 01: 6`;
    - t=600 s: `CARRETA 02 ativa 03:36`, `OCUPAÇÃO DO FOSSO: 61%`, `ESCAVADEIRA 01 → CARRETA 01: 6` / `CARRETA 02: 4`;
    - t=1180 s: `CARRETA 02 ativa 13:16`, `OCUPAÇÃO DO FOSSO: 62%`, `ESCAVADEIRA 01 → CARRETA 01: 6` / `CARRETA 02: 17`.
    - Todos os valores/contadores/relógios conferem exatamente com o que os JSONs finais produziriam nesses instantes (calculado por script), confirmando que o vídeo final é coerente com os JSONs finais, apesar de `conchadas.json` ter mtime posterior ao do vídeo (15:52:57 vs 15:52:26).
    - Região do fosso está marcada em verde com preenchimento translúcido e barra de progresso; corredor e carregamento marcados; textos legíveis e com acentos; `overlay_conchadas_t600.jpg` da auditoria C também confere.
- **Ponta a ponta em clipe curto** (clipe real de 4 s em t=590–594 s, em diretório temporário): `PYTHONPATH=src .venv/bin/python -m fosso.cli all --video <clipe> --out-dir <tmp>` → rc 0, gerou os 4 JSONs e vídeo de 40 frames, H.264/`yuv420p`/1280×720/10 fps. Confirmou também o placeholder de `validacao` (ver M1).
- **Segurança/limpeza**: nenhum segredo, chave ou `.env` encontrado/exibido; nenhum arquivo `INSTRUCOES.txt` lido; grep só encontrou referências às próprias regras e `os.environ.get("FFMPEG_BIN", ...)`. Não rodei comandos destrutivos nem `git`.
- **Não verificado**: re-render completo dos 12.001 frames (não re-renderizado por orientação; verificação feita por ffprobe + 4 frames + consistência numérica); reexecução completa de `analyze` no bruto (evitando sobrescrever os artefatos finais; verificação feita pelos JSONs + clipe curto); conteúdo dos vídeos-fonte além do necessário; `.env`/`INSTRUCOES.txt`/`explicacao_desafio_voz.mp4`.

## Problemas por gravidade

### ALTO

**A1. Documentação final consolidada ausente; arquivo-sucata na raiz**
- Onde: raiz do repositório (não há `README.md`/`docs/ENTREGA.md`); `resultados_pelo_que_chegamos.txt:1-7`; `docs/frentes/frente-d.md:56,65-70`.
- Motivo: o desafio pede "documentação curta com decisões/limitações/validação". Hoje só existem o contrato (206 linhas) e quatro relatórios de frente extensos, escritos antes da integração final. O `frente-d.md` ainda afirma que `analyze` real não foi verificado e que a suíte tinha 54 testes (hoje são 72 e o pipeline real foi executado); `frente-a.md:51` também cita 72 testes, então há defasagem entre relatórios. O arquivo `resultados_pelo_que_chegamos.txt` é um fragmento de anotação interna (começa com `" schema: fosso.conchadas.v1..."`, sem cabeçalho) e está na raiz como se fosse entregável. Não existe um documento único com os resultados finais (2 carretas, ocupação 59,5%/85,0%, MAE 1,27 pp, 23 conchadas 6/17, 12001 frames, 217 MB, 72 testes) e as instruções de reprodução.
- Sugestão: criar um `README.md` curto (40–60 linhas) na raiz com: visão geral das 3 análises, comandos de teste/`analyze`/`render`/`all`, resultados finais e specs do vídeo, decisões e limitações principais por análise, validação (grade de 150 pontos + auditoria visual das 23 conchadas + folhas A) e o passo de restauração da validação de B (ver M1). Remover `resultados_pelo_que_chegamos.txt` do repositório (ou movê-lo para `docs/revisoes/` como nota). Opcionalmente, acrescentar uma linha no `frente-d.md` dizendo que a integração final foi executada depois.

### MÉDIO

**M1. `cli analyze`/`cli all` sobrescrevem a validação manual de B (reprodutibilidade dos JSONs entregues)**
- Onde: `src/fosso/occupancy.py:246` (`"validacao": (config or {}).get("validacao", {"status": "nao_incluida_no_config"})`), `src/fosso/pipeline.py:91-92` (chama `analyze_occupancy(video_path, rois, method=method)` sem `config`).
- Motivo: confirmado no teste ponta a ponta em clipe curto — os JSONs gerados por `cli analyze` saem com `validacao={"status": "nao_incluida_no_config"}`. Portanto, rodar o comando principal do contrato em `resultados/intermediario` destrói a validação manual (150 pontos, MAE 1,27 pp) hoje presente em `ocupacao_cobertura.json`/`ocupacao_altura.json`; para reproduzir os artefatos finais é obrigatório rodar depois `resultados/intermediario/auditoria_b/gerar_b.py final` (que refaz as duas análises de B). Isso já é mencionado em `docs/frentes/frente-b.md:113`, mas não está nos comandos principais nem em lugar visível para quem entrega/avalia.
- Sugestão (mínima): documentar no `README.md` que, após `analyze`/`all` no vídeo do desafio, deve-se rodar `PYTHONPATH=src .venv/bin/python resultados/intermediario/auditoria_b/gerar_b.py final` para restaurar a validação; e imprimir em `run_analyze` um aviso (`_err`) de que a validação de B não foi preservada. Alternativa um pouco maior: em `run_analyze`, se existir `<out_dir>/auditoria_b/validacao_manual.json`, passar uma `config` com `validacao` carregada (reaproveitando o cálculo de `gerar_b.py`) — avaliar custo/benefício com o tempo restante.

**M2. Destaque de "carreta ativa" no overlay de conchadas destaca carreta ausente**
- Onde: `src/fosso/overlay.py:222-228`.
- Motivo: a linha amarela usa o último `truck_id` não nulo entre eventos `t <= t` como "carreta ativa". No frame de t=250 s (corredor vazio), o painel de carretas mostra `CORREDOR VAZIO`, mas `ESCAVADEIRA 01 → CARRETA 01: 6` aparece destacado em amarelo. O contrato (`docs/CONTRATO_FRENTES.md:115`) diz "destacando a carreta ativa se houver". `frente-d.md:74` reconhece que é heurística, mas o resultado visual contraria o contrato nesse intervalo.
- Sugestão (mínima, sem quebrar assinatura congelada): adicionar parâmetro opcional `active_truck_id: str | None = None` em `draw_conchadas_overlay` (compatível com chamadas atuais) e, em `render_frame`, passar o ID da carreta ativa via `_find_active_truck(trucks_payload, t)`; quando `trucks_payload` não for fornecido, manter a heurística atual ou não destacar. Adicionar um teste em `tests/test_overlay.py` para t no intervalo vazio (212–384 s).

**M3. Nomes de saída por `--analysis` não são aplicados pela CLI**
- Onde: `src/fosso/pipeline.py:23-28,118-124,147`; `src/fosso/cli.py:25`; contrato `docs/CONTRATO_FRENTES.md:51`.
- Motivo: o contrato diz que `--analysis trucks|occupancy|conchadas` gera `analise_tempo_carretas.mp4`, `analise_ocupacao_fosso.mp4`, `analise_conchadas.mp4` em `resultados/videos/`. O mapa `_ANALYSIS_OUTPUT` existe, mas é usado apenas para validar a escolha; o arquivo é sempre gravado exatamente em `--out` (obrigatório). Na prática, `render --analysis trucks --out resultados/videos/analise_fosso.mp4` grava com nome errado. `frente-d.md:69` admite que não foi gerado em vídeo real.
- Sugestão: com o tempo restante, documentar explicitamente no `README.md` que o nome por análise é responsabilidade de quem passa `--out` (usando `pipeline._ANALYSIS_OUTPUT`), ou fazer o mínimo: se `--out` for um diretório existente, gravar `<out>/_ANALYSIS_OUTPUT[analysis]`; caso contrário manter o caminho informado.

### BAIXO

**B1. Lacunas de teste (não bloqueiam, mas são rápidas de cobrir)**
- Onde: `tests/test_overlay.py:71-110` (só verifica que o frame mudou; não valida textos/valores exibidos, p.ex. `CARRETA 02: 4` em t=600, `CORREDOR VAZIO`, arredondamento `XX%`); não há teste de consistência dos JSONs entregues (todo `truck_id` de `conchadas.json` dentro do intervalo em `trucks.json`, `summary` x amostras, `pct` em 0–100); `tests/test_conchadas.py:167` usa `tempfile.mkdtemp()` sem `shutil.rmtree` (vaza diretório temporário a cada execução).
- Sugestão: adicionar asserts de conteúdo renderizando em fonte determinística ou testando helpers (`_find_active_truck`, `_occupancy_at`), um teste de consistência dos artefatos (pode ler `resultados/intermediario/` se existir) e limpar o temp em `test_conchadas.py` (`addCleanup`).

**B2. Limpeza/artefatos e código morto menor**
- Onde: `src/fosso/__pycache__/`, `tests/__pycache__/`; `src/fosso/conchadas.py:138-145` (parâmetro `rois` de `montar_payload` não é usado); `resultados/intermediario/auditoria_b/gerar_b.py:86` (hardcoded `15` em vez de `cfg["height_min_col_px"]`); `src/fosso/overlay.py:244-245` (relógio usa `anchor="tl"` em `w - 14`, funcionando só pelo clamp; `anchor="tr"` seria o correto).
- Sugestão: remover `__pycache__` antes da entrega (ou ignorar em `.gitignore` quando virar git); opcionalmente trocar o literal 15 por `cfg["height_min_col_px"]` e usar `anchor="tr"` no relógio (sem efeito visual em 1280×720). O parâmetro `rois` em `montar_payload` pode ficar (compatibilidade), apenas registrar.

**B3. Auditoria de C sem script reprodutível para as folhas**
- Onde: `resultados/intermediario/auditoria_c/` (há `energia_*.npy` e `correcoes.json`, mas não há script que regenere `eventos_folha_1..3.jpg`/`linha_tempo_energia.jpg`/`overlay_conchadas_t600.jpg`).
- Motivo: as folhas atuais conferem com o `conchadas.json` final (overlay t=600 conferido visualmente), mas regenerá-las depende de código ad hoc não versionado. A frente B tem `gerar_b.py`; C não tem equivalente.
- Sugestão: se houver tempo, salvar o script gerador em `auditoria_c/`; caso contrário, registrar no README que as folhas são evidência estática e os eventos são reproduzíveis por `cli analyze`.

## Checklist consolidado

- **Corretude e casos de borda**: OK no caminho principal; atribuição de conchadas respeita intervalos e não há eventos em corredor vazio; suavização/clamps e histerese cobertos por testes sintéticos; ressalvas em M2 (destaque visual) e arredondamentos de fronteira documentados em A.
- **Testes**: 72/72 OK; boa cobertura sintética de A/B/C/D e CLI com stubs; lacunas em B1.
- **Legibilidade/simplicidade**: código modular e enxuto, imports preguiçosos, contratos respeitados; sem dependências novas; pequenas melhorias em B2.
- **Aderência ao desafio**: 3 análises presentes no vídeo combinado; IDs e cronômetro na tela; ocupação 0–100% com região marcada e barra; conchadas por escavadeira × carreta com contador; vídeo 1280×720/10 fps/H.264 yuv420p/+faststart/12001 frames; **documentação curta consolidada ausente (A1)**.
- **Reprodutibilidade**: pipeline determinístico e clipe curto OK; porém validação de B é sobrescrita por `cli analyze` (M1) e nomes por `--analysis` dependem de `--out` (M3).
- **Segurança**: sem segredos/.env/INSTRUCOES.txt expostos ou lidos.
- **Desempenho**: render ~6,5 min e analyze ~2,5–3 min no vídeo completo; aceitáveis para o volume; sem recomendações bloqueantes.
- **Coerência docs × resultados**: números de A/B/C conferem com JSONs e vídeo; `frente-d.md` defasado quanto ao estado da integração (coberto por A1).

## Veredito

**DEVOLVIDO** — resolver A1 (README curto consolidado + remover/mover `resultados_pelo_que_chegamos.txt`) e M1 (documentar/automatizar a restauração da validação de B após `analyze`, e registrar o passo no README); M2 e M3 são recomendados se houver folga até 16:55. Os testes passam e o produto principal (JSONs + vídeo final) está correto e coerente.
