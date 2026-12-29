# API HTTP de fadwa-landing

Esta es la API que consume el **navegador**. No es la API de la plataforma. El cliente nunca envía `PUBLIC_API_TOKEN`.

Base de staging: <https://web-staging-91bf4c90.up.railway.app>  
Base local: `http://127.0.0.1:8080`

Todas las respuestas llevan las cabeceras de `backend/seguridad.py`. Las respuestas JSON usan `Cache-Control: no-store`.

Si `EDGE_SHARED_SECRET` está definido, toda ruta `/api/*` exige la cabecera `X-Fadwa-Edge`. `/health` y los archivos estáticos no la piden.

## `GET /health`

Comprueba que el proceso responde. No consulta la carta ni la base.

```json
{
  "status": "ok",
  "service": "fadwa-landing",
  "version": "0.7.1",
  "catalog": "not-owned",
  "menu": "platform-public-catalog",
  "menuSource": "platform"
}
```

`menu` es `platform-public-catalog` o `read-only-upstream`. `menuSource` es `platform` o `legacy`.

En producción, <https://www.cafeteriafadwa.com/health> responde el texto `ok`, no este JSON.

## `GET /api/config`

Indica al navegador si puede mostrar el pedido y si hay Turnstile.

```json
{
  "ordersEnabled": true,
  "turnstileSiteKey": ""
}
```

`ordersEnabled` es verdadero solo con `ORDERS_ENABLED=1` y `MENU_SOURCE=platform`.  
`turnstileSiteKey` es la clave pública; la secreta no sale del servidor.

## `GET /api/menu`

Carta vigente, ya proyectada.

| Query | Efecto |
|---|---|
| (ausente) o `menu=carta` | Carta comercial |
| `menu=interludio` | Menú Interludio |
| otro valor | Se trata como carta |

Respuesta `200`:

```json
{
  "categories": [
    {
      "id": "salado",
      "title": "Salado",
      "subtitle": "Sabores para acompañar tu día.",
      "note": "",
      "extra": "",
      "position": 0,
      "items": [
        {
          "id": "salado-1",
          "title": "Sopa del día",
          "description": "…",
          "price": 1500,
          "note": "",
          "categoryId": "salado",
          "station": "cocina",
          "currency": "CLP",
          "revision": 1,
          "active": true,
          "variants": []
        }
      ]
    }
  ],
  "source": "platform-public-catalog",
  "writable": false
}
```

`source` es `platform-public-catalog` o `public-menu-upstream`. Una variante trae `id`, `name` y `price`.

| Código | Cuándo |
|---|---|
| `200` | Hay carta. Interludio puede devolver `categories: []` |
| `429` | Más de `MENU_RATE_MAX` consultas por IP en 60 s (defecto 60). Incluye `Retry-After` |
| `502` | La fuente no responde, responde mal, o la **carta** llega sin productos |
| `403` | Bloqueo de origen activo y cabecera ausente o distinta |

La carta vacía **no** se publica. Interludio sí puede estar vacío a propósito. El cliente de Interludio, si ya muestra platos, no los borra cuando la API llega vacía.

Campos que esta proyección **no** reenvía: costo, stock, receta, correo, margen, proveedor, kárdex.

## Pedidos

Las rutas de pedido existen solo con `ORDERS_ENABLED=1`. Si los pedidos están apagados, `GET /api/pedidos/...` responde `404` (`no publicado`) y `POST`/`PUT`/`DELETE` responden `405` («este borde no escribe la carta»).

### `POST /api/pedidos`

Crea un pedido. Cuerpo máximo: 4096 bytes.

Cabeceras:

| Cabecera | Obligatoria | Regla |
|---|---|---|
| `Content-Type` | sí | `application/json` |
| `Idempotency-Key` | sí | 8 a 128 caracteres `[A-Za-z0-9._:-]` |

Cuerpo que arma hoy el navegador:

```json
{
  "items": [
    { "id": "espresso", "quantity": 2 },
    { "id": "dulces-7", "quantity": 1, "variantId": "dulces-7::v0:helado-crema-y-topping-chispitas-de-choc" }
  ],
  "name": "Ana",
  "phone": "+56912345678",
  "mesaToken": "token-opaco-del-qr",
  "mesaPin": "1234",
  "turnstileToken": "solo-si-Turnstile-esta-activo"
}
```

- `items`: 1 a 30 líneas; cada cantidad entre 1 y 20.
- `name`: obligatorio en la pantalla; máximo 40 caracteres.
- `phone`: celular chileno normalizado a `+569XXXXXXXX`.
- `mesaToken` y `mesaPin`: solo en pedido de mesa. El PIN no se guarda ni se devuelve.
- `turnstileToken`: el borde lo verifica y **no** lo reenvía a la plataforma.

Respuesta `202` (ejemplo de forma; el token real es opaco):

```json
{
  "orderToken": "…",
  "status": "recibido",
  "total": 8900,
  "currency": "CLP",
  "pickupCode": "92UZT",
  "catalogRevision": 1
}
```

Si el pago aún no está confirmado, la plataforma puede devolver `status: "pendiente_pago"` y omitir `pickupCode`. La pantalla espera y no muestra código ni QR hasta que el pago quede confirmado.

| Código | Significado en este borde |
|---|---|
| `202` | Pedido aceptado. La misma clave y el mismo cuerpo devuelven el mismo token |
| `400` | Falta `Idempotency-Key` válida o el JSON no es un objeto |
| `403` | Origen inválido, IP bloqueada o Turnstile fallido (`captcha_requerido`) |
| `409` | Clave reutilizada con otro cuerpo, mesa ocupada, QR cerrado o mesa inactiva |
| `413` | Cuerpo mayor que 4096 bytes |
| `422` | Pedido inválido, QR inválido, PIN incorrecto, mesa inactiva o monto excedido |
| `429` | Límite de este borde (defecto 10 envíos por IP por minuto) o mesa/PIN bloqueados |
| `503` | Pedidos no disponibles. **No se guardó nada** |

Los errores de negocio llegan como `{ "error": "…", "codigo": "…" }`. En `422` puede viajar además un `detalle` saneado, sin trazas internas.

### `GET /api/pedidos/<token>`

Seguimiento. El token tiene 16 a 64 caracteres `[A-Za-z0-9_-]`.

`200` informa `status`, ítems, `pickupCode` cuando corresponde, y `createdAt`.  
`404` si el token no existe o no tiene forma válida.  
`503` si la plataforma no responde.

Estados que la pantalla traduce: `pendiente_pago`, `recibido`, `en_preparacion`, `listo`, `entregado`, `cancelado`.

### `GET /api/pedidos/<token>/qr`

SVG del código de retiro (`image/svg+xml`). El borde lo pide a la plataforma; no genera el QR.  
`404` si el token no vale o el pedido aún no tiene código.  
`503` si la plataforma no responde o no entrega un SVG.

## Otras respuestas

| Caso | Código | Cuerpo |
|---|---|---|
| Archivo estático permitido | `200` | HTML, CSS, JS, imagen o JSON de `frontend/` |
| Ruta bloqueada o archivo no permitido | `404` | `{ "error": "no publicado" }` o `{ "error": "no encontrado" }` |
| `PUT`, `DELETE` o `POST` fuera de `/api/pedidos` | `405` | `{ "error": "este borde no escribe la carta" }` |
| `HEAD` | igual que `GET` | sin cuerpo |

## Límites por IP

La IP se toma de `CF-Connecting-IP`; si no viene, del último salto de `X-Forwarded-For` cuando hay proxy de confianza (`RAILWAY_ENVIRONMENT` o `CONFIAR_PROXY=1`); si no, de la conexión.

| Recurso | Variable | Defecto | Ventana |
|---|---|---|---|
| Carta | `MENU_RATE_MAX` | 60 | 60 s |
| Pedidos | `ORDERS_RATE_MAX` | 10 | 60 s |

El límite vive en memoria de un solo proceso.
