# Contratos

El OpenAPI canonico esta en `fadwa-platform/contracts/public-api.yaml` (dueña: platform).

Este directorio guarda una **copia fijada y de solo lectura**, generada desde un platform real:

- `platform-public-api.json`: el OpenAPI de esa version (campo `x-pinned` con version y commit de platform).
- `fixtures/*.json`: respuestas HTTP **reales** de platform (catalog, 304, 401, categories, availability,
  orders 202/409/422/404 y seguimiento). Solo se sanean `orderToken` y `createdAt`; cada fixture lo declara en `origen`.

No se editan a mano. Para regenerarlos (levanta platform sobre una base desechable, publica una revision, hace pedidos y captura):

```
cd <fadwa-platform>
set DATABASE_URL_TEST=postgresql://<usuario>:<clave>@127.0.0.1:5433/postgres
python scripts/regenerar_contrato_landing.py --landing <ruta a fadwa-landing>
```

Luego correr `python -m unittest discover -s tests` aqui y commitear el cambio por separado, indicando el commit de platform.

`tests/test_contract_matrix.py` valida los fixtures contra la copia fijada, verifica que el catalogo publico solo trae lo publicado
y que los errores reales de platform se traducen sin filtrar detalle interno. Falla si un esquema declara costo, stock, receta
o datos de personas.

Estado: 0.6.0 (código de retiro y QR del pedido, sobre 0.5.0: carta comercial, variantes, QR opaco y límite de tasa directo en platform), servidor real en platform. Pedidos apagados por defecto (`ORDERS_ENABLED`) y la pantalla solo
aparece con `ORDERS_ENABLED=1` **y** `MENU_SOURCE=platform`.
