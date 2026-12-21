# fadwa-landing

Borde público de Cafetería Fadwa: portada, carta, Interludio y pedido por QR. **No guarda datos, no escribe precios y no toca la base**; todo lo que muestra lo lee de otro servicio.

Repositorio: <https://github.com/cafeteriafadwadev/fadwa-landing>. Ramas: solo `main`, `dev` y `qa` (se trabaja directo en `main`; `dev` y `qa` se avanzan a `main`).

## Estado (2026-12-21)

- **Versión `0.7.0`** (pre-release; archivo `VERSION`, visible en `GET /health`). Cambios: [`CHANGELOG.md`](CHANGELOG.md).
- **Publicada en GitHub** y **desplegada en staging (Railway)** con la carta de la plataforma (137 productos) y pedidos habilitados.
- La carta de producción sigue en <https://www.cafeteriafadwa.com/>; este repositorio **no** la reemplaza ni toca DNS. El corte es una decisión de Gerencia (B-14 en `fadwa-platform/docs/control/BLOCKERS.md`).
- Contrato con la plataforma: **OpenAPI `0.6.0`** (`fadwa-platform/contracts/public-api.yaml`); copia fijada y fixtures reales en `contracts/`.
- **72 pruebas** (`python -m unittest discover -s tests`). En Chrome y en Firefox reales: 0 violaciones de CSP y la carta conserva sus productos.

## Qué hay

| Carpeta | Contenido |
|---|---|
| `frontend/` | Portada, carta (`carta.html`), Interludio, carrito de pedido (en memoria, sin almacenamiento del navegador), `favicon.ico`, hojas de estilo y JavaScript propios |
| `backend/server.py` | Servidor HTTP mínimo: archivos estáticos permitidos, `/api/menu`, `/api/config`, `/api/pedidos`, `/health` |
| `backend/menu.py` | Proyección pública de la carta (solo campos permitidos) desde `legacy` o `platform` |
| `backend/seguridad.py` | **Cabeceras de seguridad y lista de archivos servibles** |
| `backend/orders.py`, `ratelimit.py` | Reenvío de pedidos a la plataforma y límite por IP |
| `contracts/` | Contrato fijado y fixtures capturados de una plataforma real |

## Carta: de dónde sale

```text
MENU_SOURCE=legacy     → proxy a MENU_UPSTREAM (www)               [por defecto]
MENU_SOURCE=platform   → GET {PLATFORM_PUBLIC_URL}/api/v1/public/catalog con Bearer
```

- Si la fuente falla **o la carta viene sin un solo producto**, `/api/menu` responde `502`: nunca inventa ni publica una carta vacía. El cliente, ante un error, conserva la carta que ya muestra (antes una carta vacía borraba los productos de la página).
- El menú secundario Interludio puede estar vacío a propósito (`?menu=interludio`).
- **Código de retiro y QR:** el pedido trae un código corto (`pickupCode`) y la landing sirve su QR en `GET /api/pedidos/<token>/qr` (se pide a la plataforma con la credencial de servicio; el borde no genera ni guarda nada). La confirmación muestra el código en grande y el QR; el token largo ya no se le pide guardar a la persona.
- Pedidos: `ORDERS_ENABLED=1` **y** `MENU_SOURCE=platform` → `ordersEnabled` en `/api/config`. Se reenvían a `/api/v1/public/orders`; si la plataforma cae responde `503` y no guarda nada. QR de mesa: `carta.html?m=<token>`.

Variables: `MENU_SOURCE`, `MENU_UPSTREAM`, `PLATFORM_PUBLIC_URL`, `PUBLIC_API_TOKEN` (el mismo que la plataforma), `ORDERS_ENABLED`, `ORDERS_RATE_MAX`, `PORT`.

## Seguridad del borde

`backend/seguridad.py` define las cabeceras y se aplican en `end_headers`: **toda** respuesta las lleva (páginas, JSON, 404, errores, HEAD y POST).

- CSP estricta sin `unsafe-inline` ni `unsafe-eval` (`default-src 'self'`; solo Google Fonts como origen externo), `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP y, sobre HTTPS, HSTS y `upgrade-insecure-requests`.
- Solo se sirven extensiones permitidas; nunca archivos ocultos ni fuera de `frontend/`. Las rutas bloqueadas (`/admin.html`, `/api/admin`, `/api/auth`, `/api/session`) se comparan decodificadas y sin distinguir mayúsculas.
- Las páginas no usan script, estilo ni controladores en línea; una prueba lo verifica para que la CSP nunca bloquee nada.
- `/favicon.ico` existe y todas las páginas declaran el icono con ruta absoluta.
- No abre administración, no consulta Postgres y la cabecera `Server` no revela versiones.

## Prueba

```text
python -m unittest discover -s tests
```

Recorrido completo en Firefox contra staging (desde `fadwa-platform`): `python scripts/e2e_firefox_staging.py`. Despliegue y variables: `fadwa-platform/docs/runbooks/staging-railway.md`.
