# Arquitectura

`fadwa-landing` es el **borde público**. Atiende al navegador del cliente. La plataforma (`fadwa-platform`) es el núcleo: publica la carta, recibe pedidos y opera caja, cocina y bodega.

## Límites

Este repositorio:

- sirve HTML, CSS, JavaScript e imágenes de `frontend/`;
- lee la carta vigente y la proyecta a campos públicos;
- reenvía pedidos a la plataforma cuando están habilitados;
- aplica cabeceras de seguridad, límites por IP y, si está configurado, Turnstile y bloqueo de origen.

Este repositorio no:

- guarda pedidos, precios, stock ni datos de personas;
- calcula el total del pedido (lo informa la plataforma);
- abre administración ni consulta Postgres;
- publica precios ni toca DNS de `www.cafeteriafadwa.com`.

`frontend/admin.html` y `frontend/admin.js` existen como resto del sitio antiguo. El servidor bloquea `/admin.html`, `/admin.js`, `/api/admin`, `/api/auth` y `/api/session`.

## Páginas

| Archivo | Ruta | Función |
|---|---|---|
| `frontend/index.html` | `/` | Portada: carta, Instagram, Eventos, reseña e ingreso del equipo |
| `frontend/carta.html` | `/carta.html` | Carta comercial y panel de pedido |
| `frontend/interludio.html` | `/interludio.html` | Menú Interludio Cultural |
| `frontend/eventos.html` | `/eventos.html` | Eventos próximos y pasados |
| `frontend/eventos.json` | `/eventos.json` | Fuente estática de Eventos mientras la API no publique `/api/eventos` |

El HTML de carta e Interludio trae productos estáticos. Al cargar, el JavaScript pide `/api/menu` y reemplaza el menú **solo si la respuesta trae productos**. Si la fuente falla o llega vacía y ya hay platos visibles, la página conserva lo que se ve.

## Flujo de la carta

```text
carta.js / interludio.js
        │  GET /api/menu  o  GET /api/menu?menu=interludio
        ▼
backend/server.py
        │
        ├─ MENU_SOURCE=legacy    → GET MENU_UPSTREAM[?menu=interludio]
        └─ MENU_SOURCE=platform  → GET {PLATFORM_PUBLIC_URL}/api/v1/public/catalog[?menu=interludio]
                                   Authorization: Bearer PUBLIC_API_TOKEN
        ▼
backend/menu.py  proyecta solo campos públicos
        ▼
JSON { categories, source, writable: false }
```

`?menu=` admite `carta` (defecto) e `interludio`. Cualquier otro valor cae a carta. Las dos lecturas no se mezclan.

## Flujo del pedido

```text
pedido.js
  GET  /api/config                 ¿se puede pedir?
  POST /api/pedidos                crear (Idempotency-Key)
  GET  /api/pedidos/<token>        seguimiento
  GET  /api/pedidos/<token>/qr     SVG del código de retiro
        ▼
backend/orders.py  →  /api/v1/public/orders...
```

El panel de pedido solo aparece si `GET /api/config` devuelve `ordersEnabled: true`. Eso exige `ORDERS_ENABLED=1` **y** `MENU_SOURCE=platform`.

El carrito vive en memoria de la página. No hay `localStorage` ni `sessionStorage`.

Pedido de mostrador o para llevar: sin token de mesa.  
Pedido en mesa: la URL trae `carta.html?m=<token opaco>` y la persona escribe el PIN de 4 dígitos. El identificador de mesa en claro no se acepta.

## Flujo de Eventos

`eventos.js` intenta `GET /api/eventos`. Esa ruta **no está publicada** en este borde (responde `404`). Si falla, pinta `GET /eventos.json`. Las portadas solo pueden ser imágenes propias bajo `img/`.

## Módulos del servidor

| Módulo | Responsabilidad |
|---|---|
| `backend/server.py` | HTTP, rutas, archivos estáticos, orquestación |
| `backend/menu.py` | Lectura y proyección de la carta |
| `backend/orders.py` | Reenvío de pedidos y QR |
| `backend/client_context.py` | IP real, firma HMAC, bloqueo de origen, Turnstile |
| `backend/ratelimit.py` | Ventanas por IP para carta y pedidos |
| `backend/seguridad.py` | CSP y lista de archivos servibles |
| `backend/health.py` | Salud y versión |
| `backend/entorno.py` | Carga del `.env` del workspace, sin imprimir valores |
| `main.py` | Punto de entrada |

## Qué queda fuera de este borde

- Operación interna: <https://front-staging-28cd086c.up.railway.app/login>
- Contrato canónico: `fadwa-platform/contracts/public-api.yaml`
- Copia fijada en este repo: `contracts/platform-public-api.json`
