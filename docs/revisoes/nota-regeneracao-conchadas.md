# Nota — regeneração de `conchadas.json` com o `trucks.json` final

Nota operacional preservada (originalmente um arquivo temporário na raiz, movido para cá na integração):

- Schema `fosso.conchadas.v1`, 23 eventos — mesmos timestamps de antes (nenhum evento mudou).
- `truck_id`: EV01–EV06 (0,1 → 170,5 s) = `CARRETA 01`; EV07–EV23 (408,1 → 1026,6 s) = `CARRETA 02`.
- `counters`: `ESCAVADEIRA 01 × CARRETA 01 = 6`; `ESCAVADEIRA 01 × CARRETA 02 = 17`. Conferido programaticamente que todo `truck_id` cai dentro de `[start_s, end_s]` do evento correspondente em `trucks.json`.
- Observação: `docs/frentes/frente-c.md` e `resultados/intermediario/auditoria_c/` (folhas e `overlay_conchadas_t600.jpg`, com `CARRETA 01: 6` / `CARRETA 02: 4`) já estavam com os rótulos finais; o JSON foi regenerado para bater com eles.
- Suíte completa: 77 testes OK.
