# fadwa-landing

Esqueleto del borde publico de Cafeteria Fadwa. No sustituye el sitio en produccion.

Repositorio: https://github.com/cafeteriafadwadev/fadwa-landing (privado).

La carta vigente sigue en https://www.cafeteriafadwa.com/ . Este arbol esta desplegado en https://web-staging-91bf4c90.up.railway.app/ y sirve `GET /api/menu` en dual-read. No reemplaza el dominio publico ni escribe precios.

`frontend/` contiene el cliente publico observado el 2026-12-02: portada, carta, Interludio y administracion. La carta pide `GET /api/menu` al mismo host.

Diagnostico: `../docs/fase-0/`. Contrato canonico: `../fadwa-platform/contracts/public-api.yaml`. ADR: `../fadwa-platform/docs/adr/ADR-0019-api-publica-landing.md`.

## Que hay

- `design-system/tokens.json`: colores extraidos el 2026-12-02, sin aprobar.
- `frontend/`: portada de referencia que no llama a una API nueva.
- `backend/`: sirve el cliente y lee la carta con `MENU_SOURCE`:
  - `legacy` (default): proxy a `MENU_UPSTREAM` / www.
  - `platform`: `GET {PLATFORM_PUBLIC_URL}/api/v1/public/catalog` con Bearer `PUBLIC_API_TOKEN`; adapta al shape de `carta.js`. Si platform responde 5xx o timeout → `502` (no inventa carta).
- No abre `/api/admin` ni `/api/auth`. No consulta Postgres.
- `contracts/README.md`: este repo no edita el OpenAPI.

## Dual-read local

```text
# En fadwa-platform: PUBLIC_API_TOKEN=... PUBLIC_SUCURSAL_ID=CENTRO
# En landing:
MENU_SOURCE=platform
PLATFORM_PUBLIC_URL=http://127.0.0.1:8000
PUBLIC_API_TOKEN=...   # mismo valor que platform
```

Staging debe permanecer con `MENU_SOURCE=legacy` por defecto hasta validar en local.

## Prueba

```text
python -m unittest discover -s tests
```
