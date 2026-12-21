# Processo, decisões, uso de IA e verificação

Documento de referência da entrega do Desafio Noleak. Baseado apenas em fatos do repositório (contrato, relatórios das frentes, pareceres em `docs/revisoes/`, artefatos em `resultados/`) e nas instruções do dono do projeto registradas para a entrega final. Lacunas estão explícitas como pendências; nada foi inferido como se fosse fato.

## 1. Aspectos definidos pelo dono do projeto e pelo contrato

- **Problema:** analisar o vídeo bruto `Desafio UFG 12-2026/desafio_fosso.mp4` (1280×720, 10 fps, ~1200 s, câmera fixa, sem áudio) em 3 frentes de análise: (A) tempo de permanência das carretas no corredor, (B) ocupação do fosso em percentual 0–100%, (C) número de conchadas (escavadeira × carreta), gerando dados intermediários em JSON e vídeo anotado.
- **Restrições registradas no contrato congelado (`docs/CONTRATO_FRENTES.md`, v1 de 21/12/2026):** trabalhar só dentro do repositório; não ler nem expor `.env`, chaves ou `Desafio UFG 12-2026/INSTRUCOES.txt`; não instalar dependências novas (usar `.venv/bin/python` com OpenCV, numpy, Pillow, SciPy e `ffmpeg` do sistema); não executar comandos destrutivos; não fazer `git push`; não commitar sem OK; não alterar arquivo de outra frente. O contrato foi congelado antes do disparo das frentes e só o integrador poderia alterá-lo com aviso às frentes.
- **Escolha técnica do projeto:** visão computacional clássica (sem rede neural, sem reconstrução 3D nem calibração métrica), com ROI manual (`config/rois.json`) por ser câmera fixa; justificativa registrada no `README.md` (rápido, determinístico, auditável, sem treinamento).
- **Fluxo de trabalho do dono:** plano e critérios de aceite apresentados antes do código; uma etapa por vez, teste antes do código; revisão de código antes da entrega; resumo e testes ao dono; commit só com OK explícito. Na entrega final o dono deu **OK explícito** para documentar o repositório e fazer commits locais (sem push).
- **Decisão do dono sobre o entregável:** os **3 vídeos separados por análise** (`analise_tempo_carretas.mp4`, `analise_ocupacao_fosso.mp4`, `analise_conchadas.mp4`) são o entregável principal, por serem mais legíveis; o vídeo combinado (`analise_fosso.mp4`) é extra opcional.

## 2. Relato do processo (21/12/2026, horário local)

1. **Contrato e frentes (antes das 15:50):** o contrato definiu assinaturas, formatos de JSON, CLI e donos de arquivos. Quatro frentes trabalharam em paralelo com prazo de entrega até 15:50 — A (carretas), B (ocupação), C (conchadas), D (infraestrutura: ROIs, vídeo, overlay, pipeline, CLI) — cada uma entregando código, testes, artefatos reais e relatório em `docs/frentes/frente-{a,b,c,d}.md` com a seção "o que foi verificado e o que não foi".
2. **Integração:** pipeline/CLI foram executados de ponta a ponta no vídeo bruto; JSONs finais e auditorias ficaram em `resultados/intermediario/`; a validação manual de B passou a ser preservada pelo `cli analyze`; a suíte cresceu de 72 para 77 testes.
3. **Revisão independente v1 (15:55, `docs/revisoes/20261221-1555-revisor-integracao.md`):** veredito **DEVOLVIDO**, com achados: A1 (documentação consolidada ausente e arquivo-sucata na raiz), M1 (`cli analyze` sobrescrevia a validação manual de B), M2 (destaque de carreta ativa no overlay de conchadas incorreto no corredor vazio), M3 (nomes de saída por `--analysis` não aplicados). Todos foram tratados pelo integrador (README criado, nota movida para `docs/revisoes/nota-regeneracao-conchadas.md`, validação preservada, destaque corrigido, nomes por análise aplicados quando `--out` é diretório, testes adicionados).
4. **Revisão R2 (16:13, `docs/revisoes/20261221-1613-revisor-integracao-r2.md`):** reverificou o estado pós-correções e deu **APROVADO**.
5. **Segunda opinião 1 (16:14, `docs/revisoes/20261221-1614-segunda-opiniao-integracao.md`):** criticou os pareceres e o projeto em visão macro; apontou, entre outros, que a "grade de 150 pontos" são 25 rótulos reaplicados a 6 quadros, que o destaque de M2 só cobria o vídeo combinado e que `comparacao_metodos.json` estava defasado.
6. **Correções pós-segunda opinião:** `pipeline.py` passou a ler `trucks.json` como contexto opcional em `--analysis conchadas` e `render_frame` ganhou o parâmetro opcional `active_truck`, para destacar a carreta ativa também nos vídeos individuais; a decisão do dono definiu os 3 vídeos separados como entregável principal; o render combinado havia terminado às 16:12.
7. **Segunda opinião 2 (16:18, `docs/revisoes/20261221-1618-segunda-opiniao-integracao.md`):** criticou o parecer R2 (que aprovou sem notar que M2 não cobria `--analysis conchadas`, sem questionar a independência da grade de 150 pontos, sem confrontar artefacts defasados e sem ressalva ao reuso cego de `validacao`). Confirmou o combinado íntegro e listou ressalvas; nenhuma bloqueante para o combinado.
8. **Render final dos 3 vídeos por análise (16:16–16:23):** com o pipeline corrigido, os 3 renders foram executados em processos separados e concluíram íntegros (`analise_tempo_carretas.mp4` às 16:21:45, `analise_conchadas.mp4` às 16:23:06, `analise_ocupacao_fosso.mp4` às 16:23:25).
9. **Entrega e documentação (esta etapa):** conferência dos 4 vídeos por `ffprobe` e pixels, consistência dos JSONs, suíte de testes, atualização de `README.md` e dos relatórios das frentes, criação deste documento e commits locais organizados, sem push.

**Participação do dono do projeto:** definiu o desafio, as restrições do contrato, o fluxo com aprovação por etapa e o OK final de entrega; decidiu que os 3 vídeos separados são o entregável principal e o combinado é opcional. Não há registro no repositório de outras intervenções humanas pontuais (por exemplo, rotulagem manual feita pelo dono); a validação manual de B foi feita por um único observador, conforme o relatório da frente B.

## 3. Onde e como a IA foi usada

- **Agentes de IA** atuaram em todas as etapas de produção: frentes A–D (implementação, testes, execução no vídeo real, auditoria visual e relatório), integração (pipeline/CLI, correções, execução de `analyze`/`render`), revisão de código (perfil `revisor-codigo`), segunda opinião crítica (perfil `segunda-opiniao`) e entrega/documentação (perfil `entrega-documentacao`). Os perfis ficam em `.opencode/agents/` (configuração local, não versionada).
- **Revisão por IA:** o revisor e o autor da segunda opinião não editaram código; escreveram apenas pareceres em `docs/revisoes/` e conferiram de forma independente testes, JSONs, `ffprobe` e pixels dos vídeos.
- **Limites do uso de IA:** as decisões de escopo, restrições, prazo e autorização de commit são do dono do projeto; as correções de código, a renderização e a documentação foram executadas por agentes de IA. Números produzidos pelas frentes foram tratados como alegações até serem reconferidos por recomputação a partir dos artefatos, testes, `ffprobe` e pixels (ver seção 5).
- **Validação "manual" de B:** a classificação dos 25 pontos da grade e a inspeção visual dos overlays/folhas de auditoria foram feitas por um único observador e estão registradas em `resultados/intermediario/auditoria_b/` (`validacao_manual.json`, `gerar_b.py`); não há segundo observador nem referência física. A validação dos 23 eventos de C e das fronteiras de A é a auditoria visual registrada nas folhas de `auditoria_a/` e `auditoria_c/`.

## 4. Decisões e trade-offs

| Decisão | Trade-off / motivo |
|---|---|
| Visão computacional clássica, sem rede neural nem 3D | Rápida, determinística e auditável com os recursos disponíveis; sensível a limiares, iluminação e oclusão. |
| ROI manual único para todo o vídeo | Câmera fixa; simples e estável; exige calibração visual no vídeo bruto. |
| Carretas: fundo automático (k-means), maior componente conexa, histerese e ID por assinatura de cor | Não depende de frame vazio escolhido à mão; não distingue carretas de aparência idêntica e exige que o corredor fique vazio em algum trecho (~16%). |
| Ocupação: cobertura como principal; altura como proxy alternativo | Cobertura mede área diretamente e é validável por grade; altura é mais estável porém superestima (~+25 p.p.) e as duas concordam (r ≈ 0,89), não sendo a altura referência física. |
| Conchadas: zonas derivadas de `carregamento`, máquina de estados com histerese e rearme | Zonas de `extras` não seguiam o braço; assume uma escavadeira e uma zona de despejo; evento inicial já em curso no 1º frame contado com confiança 0,49. |
| Validação de B: grade fixa de 25 pontos reaplicada a 6 quadros (150 observações) | Baixo custo e reprodutível; são 25 julgamentos efetivos, não 150 independentes; não valida tendência temporal. |
| Saída a 10 fps nominais | Cumpre "10 fps" do contrato; 12.001 frames a 10 fps = 1200,1 s contra 1200,033 s do bruto (+67 ms, ~0,7 frame). |
| 3 vídeos separados como entregável principal; combinado opcional | Decisão do dono pela legibilidade; o combinado fica como extra e tem 3 painéis sobrepostos. |
| Vídeos e pasta do desafio fora do git | `Desafio UFG 12-2026/` contém chave/instruções; os MP4 finais têm ~217–235 MiB cada e são regeneráveis pelo render. Os vídeos continuam disponíveis em `resultados/videos/` no diretório de entrega. |

## 5. Como os números foram validados

- **Testes automatizados:** `PYTHONPATH=src .venv/bin/python -m unittest discover -s tests` → **77 testes OK** (última execução na entrega: `Ran 77 tests in 11.636s ... OK`; distribuição: cli 16, conchadas 12, contracts 3, occupancy 20, overlay 7, rois 5, trucks 8, video_io 6).
- **JSONs contra o contrato e entre si (recomputação própria nesta entrega):**
  - Schemas: `fosso.trucks.v1`, `fosso.conchadas.v1`, `fosso.occupancy.v1` (cobertura e altura).
  - `trucks.json`: `CARRETA 01` 0,0–212,24 s (`still_present_at_end=false`), `CARRETA 02` 383,73–1200,03 s (`true`), `meta.duration_s=1200.033`.
  - `conchadas.json`: 23 eventos ordenados; todo `truck_id` existe em `trucks.json` e cai dentro de `[start_s, end_s]` do evento correspondente (0 exceções); nenhum evento no corredor vazio; `counters` recomputados = 6 (`CARRETA 01`) + 17 (`CARRETA 02`) = 23, iguais aos entregues.
  - `ocupacao_cobertura.json` / `ocupacao_altura.json`: 1201 amostras cada (t = 0,0–1199,933 s; Δt 0,999–1,0 s; `pct` em [0,100]); `summary` bate com a recomputação (cobertura média 59,541%, p50 59,938%, mín. 52,981%, máx. 62,417%; altura média 85,021%, p50 85,573%, mín. 79,635%, máx. 86,527%); Pearson recalculado nas 1201 amostras = **0,8921** (0,893 registrado na `validacao` antes da correção de off-by-one); `validacao` com 6 quadros de 25 pontos (mesmo vetor de rótulos; 150 observações, 25 julgamentos efetivos), viés +0,04 p.p. e MAE 1,27 p.p.
- **Vídeos (esta entrega, `ffprobe` + `cv2` em frames extraídos para pasta temporária):** os 4 arquivos têm H.264 High `yuv420p`, 1280×720, `r_frame_rate=avg_frame_rate=10/1`, 12.001 frames/pacotes, 1200,100 s, apenas stream de vídeo, `moov` no offset 36 antes do `mdat` (`+faststart`); tamanhos e mtimes no `README.md`. Conferência por pixels: no vídeo de conchadas o painel inferior tem ~1.209/1.292/1.311 px amarelos em t=10/600/1180 s e 0 em t=250 s (corredor vazio); os vídeos de tempo e de ocupação não têm painéis/polígonos das outras análises (contagens de cor nas regiões dos painéis ~0–2 px); o combinado repete o padrão do destaque (1.203/5/1.295/1.311 px amarelos em 10/250/600/1180 s). Os valores numéricos exibidos nesses instantes já haviam sido conferidos contra os JSONs nos pareceres anteriores.
- **Auditorias visuais das frentes:** A (`auditoria_a/`: fronteiras, assinaturas, eventos; incerteza ~3–10 s nas fronteiras), B (`auditoria_b/`: 6 quadros-chave com máscara/linha de contato/grade; 25 pontos reaplicados), C (`auditoria_c/`: 23 eventos em folhas de contato, 0 FP / 0 FN).
- **O que a validação não cobre:** não há referência física de volume/massa nem segundo observador na grade; o erro de 1,27 p.p. de B mede o desvio da cobertura bruta em torno de um manual constante de 60% e não valida tendência temporal; o r ≈ 0,89 mede concordância entre cobertura e altura, não acurácia; os números de A/C dependem da auditoria visual registrada e da estabilidade dos limiares relatada nas frentes. Não foram reexecutados `cli analyze` nem `cli render` completos nesta etapa de entrega (os artefatos já estavam gerados e foram verificados como estão).

## 6. Pendências e ressalvas registradas (sem alteração de código/dados)

- `resultados/intermediario/auditoria_b/comparacao_metodos.json` e `comparativo_series.png` (15:47) foram gerados com a série anterior de 1200 amostras (mín. 53,05/79,76; máx. 62,40/86,54; Pearson 0,893) e não foram regenerados; diferenças ≤0,07 p.p. frente à série final de 1201 amostras. `docs/frentes/frente-b.md` traz a tabela recalculada e a nota sobre os artefatos defasados.
- `resultados/intermediario/overlay_preview.jpg` (15:29) antecede o ajuste final do overlay; em t=120 s a `CARRETA 01` está ativa, então o preview não exibe o defeito antigo, mas é mantido apenas como preview histórico de D.
- Em `src/fosso/pipeline.py` (apontado pela segunda opinião de 16:18): o reuso da `validacao` anterior em `run_analyze` não confere se os valores brutos por quadro ainda correspondem à série nova, e `_write_json`/`_remover` não são atômicos (o JSON é apagado antes do recálculo). Hoje os valores conferem; não foi refatorado por se tratar de código fora do escopo desta entrega documental.
- `tests/test_conchadas.py` usa `tempfile.mkdtemp()` sem limpeza em dois testes (vaza diretórios temporários por execução); melhoria cosmética não aplicada.
- As folhas de `auditoria_c/` são evidência estática gerada durante a análise; não há script versionado para regenerá-las (os 23 eventos são reproduzíveis por `cli analyze`, sem correções manuais — `correcoes.json`).
- `docs/frentes/frente-d.md` mantém o corpo descrevendo a entrega original da frente, com nota de atualização no topo; `docs/frentes/frente-a.md`, `frente-b.md` e `frente-c.md` seguem o mesmo padrão.
- A pasta `Desafio UFG 12-2026/` e os vídeos de `resultados/videos/` não são versionados (`.gitignore`); para reproduzir os comandos do README no diretório local, o vídeo bruto precisa estar presente. No pacote compartilhado, os vídeos devem ser copiados à parte.

## 7. Referências

- Contrato: `docs/CONTRATO_FRENTES.md`, `src/fosso/contracts.py`.
- Relatórios: `docs/frentes/frente-a.md`, `frente-b.md`, `frente-c.md`, `frente-d.md`.
- Pareceres: `docs/revisoes/20261221-1555-revisor-integracao.md` (DEVOLVIDO), `20261221-1613-revisor-integracao-r2.md` (APROVADO), `20261221-1614-segunda-opiniao-integracao.md`, `20261221-1618-segunda-opiniao-integracao.md`, `nota-regeneracao-conchadas.md`.
- Reprodução e resultados: `README.md`.
