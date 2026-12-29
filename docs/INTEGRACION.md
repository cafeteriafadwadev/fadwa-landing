# Integración con la API de la plataforma

La dueña del contrato es `fadwa-platform`. Este repositorio guarda una copia fijada de solo lectura:

- OpenAPI: [`contracts/platform-public-api.json`](../contracts/platform-public-api.json) versión **`0.6.0`**
- Origen declarado: `fadwa-platform/contracts/public-api.yaml`, commit `fa4ae4e`
- Fixtures: [`contracts/fixtures/`](../contracts/fixtures/)

El navegador **no** llama a la plataforma. Llama a este borde. El borde llama a la plataforma con la credencial de servicio.

```text
Navegador                 fadwa-landing                      fadwa-platform
─────────                 ─────────────                      ──────────────
GET /api/menu      →      GET /api/v1/public/catalog
GET /api/menu?menu=interludio
                   →      GET /api/v1/public/catalog?menu=interludio
POST /api/pedidos  →      POST /api/v1/public/orders
GET /api/pedidos/T →      GET /api/v1/public/orders/T
GET /api/pedidos/T/qr
                   →      GET /api/v1/public/orders/T/pickup-qr
```

Base de la plataforma en staging: <https://platform-staging-921a6837.up.railway.app>  
Base local por defecto: `http://127.0.0.1:8000`

`PLATFORM_PUBLIC_URL` gana sobre `BACKEND_URL`. Sin ninguna de las dos, el borde usa `http://127.0.0.1:8000`.

## Autenticación servicio a servicio

Cada llamada del borde a la plataforma lleva:

```http
Authorization: Bearer <PUBLIC_API_TOKEN>
Accept: application/json
User-Agent: FadwaLanding/1.0
```

El QR pide `Accept: image/svg+xml`.

Sin token, la lectura de catálogo falla y los pedidos responden `503`. El token es el mismo que `PUBLIC_API_TOKEN` de la plataforma. No se escribe en el repositorio ni se envía al navegador.

Sin Bearer, el catálogo de staging responde `401`:

<https://platform-staging-921a6837.up.railway.app/api/v1/public/catalog>

## Contexto del cliente

Cuando hay token, el borde firma el contexto y lo reenvía:

| Cabecera | Contenido |
|---|---|
| `X-Fadwa-Client-IP` | IP real |
| `X-Fadwa-Client-Country` | País Cloudflare, si viene |
| `X-Fadwa-Client-Region` | Región, si viene |
| `X-Fadwa-Client-City` | Ciudad, si viene |
| `X-Fadwa-Client-Ts` | Unix time |
| `X-Fadwa-Client-Sig` | HMAC-SHA256 de `ts\|ip\|country\|region\|city` con `PUBLIC_API_TOKEN` |
| `X-Fadwa-Edge` | Solo si `EDGE_SHARED_SECRET` está definido |

La IP se toma, en este orden: `CF-Connecting-IP`, último salto de `X-Forwarded-For`, dirección de la conexión.

## Correspondencia de rutas

| El navegador pide | El borde llama a la plataforma | Auth |
|---|---|---|
| `GET /api/menu` | `GET /api/v1/public/catalog` | Bearer |
| `GET /api/menu?menu=interludio` | `GET /api/v1/public/catalog?menu=interludio` | Bearer |
| `POST /api/pedidos` + `Idempotency-Key` | `POST /api/v1/public/orders` + la misma clave | Bearer |
| `GET /api/pedidos/<token>` | `GET /api/v1/public/orders/<token>` | Bearer |
| `GET /api/pedidos/<token>/qr` | `GET /api/v1/public/orders/<token>/pickup-qr` | Bearer |

Rutas del OpenAPI fijado que **este borde no expone** al navegador:

| Ruta de la plataforma | Estado |
|---|---|
| `GET /api/v1/public/availability` | No se reenvía |
| `GET /api/v1/public/categories` | No se reenvía |
| `GET /api/v1/public/events` | Propuesta. Eventos usa `frontend/eventos.json` |
| `GET /api/v1/public/promotions` | Propuesta. No se reenvía |

`/api/eventos` en este borde responde `404`. `eventos.js` cae al JSON estático.

## Modo legacy

Con `MENU_SOURCE=legacy` el borde no llama a la plataforma para la carta:

| Pedido del navegador | Upstream |
|---|---|
| `GET /api/menu` | `GET https://www.cafeteriafadwa.com/api/menu` |
| `GET /api/menu?menu=interludio` | `GET https://www.cafeteriafadwa.com/api/menu?menu=interludio` |

Los pedidos siguen apagados en este modo, aunque `ORDERS_ENABLED=1`.

## Qué se proyecta de la carta

`backend/menu.py` deja pasar solo:

- categoría: `id`, `title`, `subtitle`, `note`, `extra`, `position`, `items`
- producto: `id`, `title`, `description`, `price`, `note`, `variants`, `active`, `categoryId`, `station`, `currency`, `revision`
- variante: `id`, `name`, `price`

La nota puede llegar como `note` o `nota`. El borde la publica como `note`.  
Añade `source` y `writable: false`.

Tiempo máximo de lectura: 8 segundos. Tope: 2 000 000 bytes.

Una carta sin ningún producto es error (`502`). Interludio puede volver vacío; `fetch_public_menu(..., permitir_vacio=True)`.

## Pedido: cuerpo y respuestas

Cabecera obligatoria hacia la plataforma: `Idempotency-Key`.

Cuerpo que reenvía el borde (sin `turnstileToken`):

| Campo | Uso actual |
|---|---|
| `items[].id` | Producto publicado |
| `items[].quantity` | 1 a 20 |
| `items[].variantId` | Variante publicada, si hay |
| `name` | Nombre para llamar a la persona |
| `phone` | Celular `+569XXXXXXXX` |
| `mesaToken` | Token opaco del QR de mesa |
| `mesaPin` | PIN de 4 dígitos; no se registra |

La plataforma calcula el total. El navegador no suma montos.

Si la plataforma responde `5xx`, red caída o JSON inválido, el borde devuelve `503` y no guarda el pedido.

Códigos de negocio que el borde deja pasar: `ip_bloqueada`, `captcha_requerido`, `origen_invalido`, `clave_reutilizada`, `mesa_ocupada`, `qr_cerrado`, `mesa_inactiva`, `pedido_invalido`, `qr_invalido`, `pin_incorrecto`, `monto_excedido`, `mesa_bloqueada`, `pin_bloqueado_ip`, `limite_tasa`.

## Desfase conocido del contrato fijado

Hay que leer el OpenAPI fijado junto con el código actual. No son idénticos.

| Tema | OpenAPI fijado `0.6.0` / fixtures | Código y plataforma actuales |
|---|---|---|
| `contractVersion` del catálogo | El esquema de availability aún enumera `0.5.0` | El catálogo en vivo sigue declarando `0.5.0` |
| Query `menu=carta\|interludio` | El path fijado de catalog solo documenta `branch` | El borde ya pide `?menu=interludio` |
| `phone` en el pedido | `OrderRequest` fijado no declara `phone`; las pruebas de fixtures prohíben `phone`/`telefono` | La pantalla y la plataforma actual exigen celular |
| `name` | El esquema fijado lo describe como «sin contacto» | La pantalla pide nombre y celular |
| `pendiente_pago` | Fixture `order_202.json` muestra `status: recibido` y `pickupCode` | La plataforma puede crear el pedido en `pendiente_pago` y retener el código |
| Eventos y promociones | Marcados como propuestos | Siguen sin publicarse en este borde |

Los fixtures **no se editan a mano**. Se regeneran desde un platform real con `fadwa-platform/scripts/regenerar_contrato_landing.py`. Hasta esa captura, el desfase queda documentado aquí.

## Variables que cierran la integración

| Variable | Rol |
|---|---|
| `MENU_SOURCE` | `legacy` o `platform` |
| `PLATFORM_PUBLIC_URL` | Base de la API de la plataforma |
| `BACKEND_URL` | Respaldo de la base si falta `PLATFORM_PUBLIC_URL` |
| `PUBLIC_API_TOKEN` | Bearer compartido con la plataforma |
| `ORDERS_ENABLED` | `1` habilita el reenvío de pedidos |
| `MENU_UPSTREAM` | URL de carta en modo legacy |
| `EDGE_SHARED_SECRET` | Bloqueo de origen opcional |
| `TURNSTILE_SITE_KEY` / `TURNSTILE_SECRET_KEY` | Verificación antiabuso opcional |

En staging, el servicio `web` de Railway usa `MENU_SOURCE=platform` y `ORDERS_ENABLED=1`. Los nombres de variables del despliegue están en `fadwa-platform/docs/runbooks/staging-railway.md`.
