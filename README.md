# fadwa-landing

Borde publico de Cafeteria Fadwa. No sustituye el sitio en produccion ni escribe precios.

Repositorio: https://github.com/cafeteriafadwadev/fadwa-landing.

La carta vigente en produccion sigue en https://www.cafeteriafadwa.com/ . Este arbol puede desplegarse en staging Railway y sirve `GET /api/menu` en dual-read. DNS/www no se tocan.

Diagnostico: `../docs/fase-0/`. Contrato canonico (dueña platform): `../fadwa-platform/contracts/public-api.yaml` (**version `0.3.1-orders-mesa`**). Copia fijada: `contracts/platform-public-api.json`. ADR: `../fadwa-platform/docs/adr/ADR-0019-api-publica-landing.md`.

PR pareja: platform **#176**, este repo **#33**.

## Que hay

- `frontend/`: portada, carta, Interludio; carrito de pedido publico (apagado por defecto).
- `backend/`:
  - Carta: `MENU_SOURCE=legacy|platform` (default **legacy**).
    - `legacy`: proxy a `MENU_UPSTREAM` / www.
    - `platform`: `GET {PLATFORM_PUBLIC_URL}/api/v1/public/catalog` con Bearer; 502 si platform falla (no inventa carta).
  - Pedidos: `ORDERS_ENABLED=1` **y** `MENU_SOURCE=platform` → `ordersEnabled` en `GET /api/config`. Reenvia a `/api/v1/public/orders`; 503 sin guardar nada local. QR: `carta.html?mesa=<id>`.
- No abre `/api/admin` ni `/api/auth`. No consulta Postgres.
- `contracts/`: OpenAPI fijado + fixtures reales (regenerar desde platform; ver `contracts/README.md`).

## Dual-read y pedidos (solo local / decision explicita)

```text
MENU_SOURCE=platform
PLATFORM_PUBLIC_URL=http://127.0.0.1:8000
PUBLIC_API_TOKEN=...          # mismo valor que platform
# ORDERS_ENABLED=1            # opcional; apagado por defecto
```

Staging debe permanecer con `MENU_SOURCE=legacy` y sin `ORDERS_ENABLED` hasta decision documentada (`../docs/fase-0/STAGING_ACTIVATION_CHECKLIST.md`).

## Prueba

```text
python -m unittest discover -s tests
```
