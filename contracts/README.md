# Contratos

El OpenAPI canónico está en `fadwa-platform/contracts/public-api.yaml` (dueña: platform).

Este directorio guarda una **copia fijada y de solo lectura**, generada desde un platform real:

- `platform-public-api.json`: el OpenAPI de esa versión (campo `x-pinned` con versión `0.6.0` y commit `fa4ae4e`).
- `fixtures/*.json`: respuestas HTTP **reales** de platform (catalog, 304, 401, categories, availability, orders 202/409/422/404 y seguimiento). Solo se sanean `orderToken` y `createdAt`; cada fixture lo declara en `origen`.

No se editan a mano. Para regenerarlos (levanta platform sobre una base desechable, publica una revisión, hace pedidos y captura):

```text
cd <fadwa-platform>
set DATABASE_URL_TEST=postgresql://<usuario>:<clave>@127.0.0.1:5433/postgres
python scripts/regenerar_contrato_landing.py --landing <ruta a fadwa-landing>
```

Luego correr `python -m unittest discover -s tests` aquí y commitear el cambio por separado, indicando el commit de platform.

`tests/test_contract_matrix.py` valida los fixtures contra la copia fijada, verifica que el catálogo público solo trae lo publicado y que los errores reales de platform se traducen sin filtrar detalle interno. Falla si un esquema declara costo, stock, receta o datos de personas.

## Cómo lo usa este borde

La correspondencia de rutas, la autenticación y el desfase actual (celular, `pendiente_pago`, `?menu=interludio`) están en [`../docs/INTEGRACION.md`](../docs/INTEGRACION.md).

Estado de la copia fijada: **0.6.0** (código de retiro y QR del pedido, sobre 0.5.0: carta comercial, variantes, QR opaco y límite de tasa directo en platform). Pedidos apagados por defecto (`ORDERS_ENABLED`). La pantalla solo aparece con `ORDERS_ENABLED=1` **y** `MENU_SOURCE=platform`.

El catálogo en vivo todavía declara `contractVersion` `0.5.0`. La plataforma actual pide nombre y celular y puede crear el pedido en `pendiente_pago`. Esos hechos aún no están capturados en esta copia: no se inventan fixtures.
