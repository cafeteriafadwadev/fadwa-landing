# fadwa-landing

Borde público de Cafetería Fadwa: portada, carta, Interludio, Eventos y pedido por QR. **No guarda datos, no escribe precios y no toca la base.** Todo lo que muestra lo lee de otro servicio.

Repositorio: <https://github.com/cafeteriafadwadev/fadwa-landing>.  
Ramas: `main`, `dev` y `qa`. Se trabaja en `main`; `dev` y `qa` se avanzan a `main`.

## URLs reales

Comprobadas el **2026-12-29**. El detalle de cada ruta está en [`docs/URLS.md`](docs/URLS.md).

| Ambiente | Qué es | URL |
|---|---|---|
| Producción pública | Sitio que hoy ven los clientes | <https://www.cafeteriafadwa.com/> |
| Producción (apex) | Mismo sitio | <https://cafeteriafadwa.com/> |
| Staging de este repo | Landing desplegada en Railway | <https://web-staging-91bf4c90.up.railway.app/> |
| API de la plataforma | Núcleo que publica carta y recibe pedidos | <https://platform-staging-921a6837.up.railway.app> |
| Plataforma del equipo | Caja, cocina, bodega y gestión | <https://front-staging-28cd086c.up.railway.app/login> |
| Local | Este servidor | `http://127.0.0.1:8080` |

Este repositorio **no reemplaza** `www.cafeteriafadwa.com` ni toca DNS. El corte de producción es una decisión de Gerencia.

Rutas públicas de cada ambiente:

| Página | Producción | Staging de este repo |
|---|---|---|
| Portada | <https://www.cafeteriafadwa.com/> | <https://web-staging-91bf4c90.up.railway.app/> |
| Carta | <https://www.cafeteriafadwa.com/carta.html> | <https://web-staging-91bf4c90.up.railway.app/carta.html> |
| Interludio | <https://www.cafeteriafadwa.com/interludio.html> | <https://web-staging-91bf4c90.up.railway.app/interludio.html> |
| Eventos | no existe en producción (`404`) | <https://web-staging-91bf4c90.up.railway.app/eventos.html> |
| Salud | <https://www.cafeteriafadwa.com/health> responde el texto `ok` | <https://web-staging-91bf4c90.up.railway.app/health> responde JSON |
| Carta JSON | <https://www.cafeteriafadwa.com/api/menu> | <https://web-staging-91bf4c90.up.railway.app/api/menu> |

Estado observado el 2026-12-29:

- Producción: carta con **138** productos; Interludio con **92**. `/api/config` no existe.
- Staging de este repo: `GET /health` → versión `0.7.1`, `menuSource: platform`. Carta con **137** productos (**135** activos). Pedidos habilitados. Interludio de la API llega vacío. En `main` la página conserva los 92 sabores visibles; staging seguirá vaciando el menú hasta el próximo despliegue.
- API de staging: `GET /version` → `0.17.0`. `GET /readiness` → listo, 103 migraciones. El catálogo público exige credencial de servicio (`401` sin Bearer).

## Qué hace este borde

```text
Navegador  →  fadwa-landing  →  plataforma (carta y pedidos)
                           ↘  o www.cafeteriafadwa.com/api/menu  (modo legacy)
```

1. Sirve las páginas estáticas de `frontend/`.
2. Expone una API propia (`/api/menu`, `/api/config`, `/api/pedidos`) para que el navegador **nunca** hable con la plataforma ni vea el token de servicio.
3. Con `MENU_SOURCE=platform`, lee el catálogo público y reenvía pedidos.
4. Con `MENU_SOURCE=legacy` (valor por defecto), copia la carta de `MENU_UPSTREAM` (hoy `https://www.cafeteriafadwa.com/api/menu`).

La integración con la API de la plataforma está definida en [`docs/INTEGRACION.md`](docs/INTEGRACION.md).  
La API que consume el navegador está en [`docs/API.md`](docs/API.md).  
Las funciones de cada módulo están en [`docs/FUNCIONES.md`](docs/FUNCIONES.md).

## Documentación clave

| Documento | Contenido |
|---|---|
| [`docs/URLS.md`](docs/URLS.md) | URLs reales de producción, staging y local |
| [`docs/API.md`](docs/API.md) | Rutas HTTP de este borde, cuerpos y códigos |
| [`docs/INTEGRACION.md`](docs/INTEGRACION.md) | Contrato con la plataforma, cabeceras y correspondencia de rutas |
| [`docs/FUNCIONES.md`](docs/FUNCIONES.md) | Funciones del backend y del frontend |
| [`docs/CONFIGURACION.md`](docs/CONFIGURACION.md) | Variables, arranque local y modos `legacy` / `platform` |
| [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) | Páginas, flujo de datos y límites del borde |
| [`contracts/README.md`](contracts/README.md) | OpenAPI fijado y fixtures reales |
| [`CHANGELOG.md`](CHANGELOG.md) | Cambios por versión |
| [`SECURITY.md`](SECURITY.md) | Qué no publicar y cómo reportar |
| [`AGENTS.md`](AGENTS.md) | Límites de trabajo en este repositorio |

## Estado del código

- **Versión `0.7.1`** (`VERSION`, visible en `GET /health`).
- **`main` publicado:** `3a55df5`.
- Contrato fijado: OpenAPI **`0.6.0`** de la plataforma (`contracts/platform-public-api.json`, commit de origen `fa4ae4e`).
- El catálogo de la plataforma todavía declara `contractVersion` `0.5.0`.
- La plataforma actual exige **nombre y celular** en el pedido web y puede dejar el pedido en `pendiente_pago`. Esos campos aún no están en el OpenAPI fijado ni en los fixtures: hay desfase documentado en [`docs/INTEGRACION.md`](docs/INTEGRACION.md).
- **108 pruebas:** `python -m unittest discover -s tests`.

## Arranque rápido

```text
python main.py
```

Por defecto escucha en el puerto `8080`, lee la carta de producción (`legacy`) y deja los pedidos apagados. Para hablar con la plataforma hace falta `MENU_SOURCE=platform`, `PLATFORM_PUBLIC_URL` y `PUBLIC_API_TOKEN`. Ver [`docs/CONFIGURACION.md`](docs/CONFIGURACION.md).

## Seguridad del borde

`backend/seguridad.py` aplica cabeceras en **toda** respuesta.

- CSP estricta sin `unsafe-inline` ni `unsafe-eval`. Google Fonts es el único origen externo habitual; Turnstile se suma solo si está configurado.
- Solo se sirven extensiones permitidas de `frontend/`. Las rutas de administración (`/admin.html`, `/api/admin`, `/api/auth`, `/api/session`) responden `404`.
- Una carta sin productos es fallo de la fuente (`502`). El cliente conserva lo que ya muestra.
- El token de servicio vive solo en el servidor. El navegador no lo recibe.

## Prueba

```text
python -m unittest discover -s tests
```

Recorrido en Firefox contra staging (desde `fadwa-platform`): `python scripts/e2e_firefox_staging.py`.  
Despliegue y variables de Railway: `fadwa-platform/docs/runbooks/staging-railway.md`.
