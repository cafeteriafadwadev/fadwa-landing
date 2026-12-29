# URLs reales

Comprobación: **2026-12-29**. Estas direcciones son las que responden hoy. Staging no reemplaza producción.

## Sitios

| Rol | URL | Qué responde hoy |
|---|---|---|
| Sitio público de producción | <https://www.cafeteriafadwa.com/> | Portada de clientes |
| Apex de producción | <https://cafeteriafadwa.com/> | El mismo sitio |
| Carta de producción | <https://www.cafeteriafadwa.com/carta.html> | Carta pública |
| Interludio de producción | <https://www.cafeteriafadwa.com/interludio.html> | Menú Interludio con productos |
| Salud de producción | <https://www.cafeteriafadwa.com/health> | Texto plano `ok` |
| Carta JSON de producción | <https://www.cafeteriafadwa.com/api/menu> | 7 categorías, 138 productos, sin campo `source` |
| Interludio JSON de producción | <https://www.cafeteriafadwa.com/api/menu?menu=interludio> | 7 categorías, 92 productos |
| Landing de staging (este repo) | <https://web-staging-91bf4c90.up.railway.app/> | Portada con carta, Eventos y acceso del equipo |
| Salud de staging | <https://web-staging-91bf4c90.up.railway.app/health> | JSON `fadwa-landing` `0.7.1`, `menuSource: platform` |
| Configuración de staging | <https://web-staging-91bf4c90.up.railway.app/api/config> | `ordersEnabled: true`, `turnstileSiteKey` vacío |
| Carta JSON de staging | <https://web-staging-91bf4c90.up.railway.app/api/menu> | `source: platform-public-catalog`, 7 categorías, 137 productos |
| Interludio JSON de staging | <https://web-staging-91bf4c90.up.railway.app/api/menu?menu=interludio> | `categories: []` |
| API de la plataforma (staging) | <https://platform-staging-921a6837.up.railway.app> | Núcleo. `/version` → `0.17.0`. `/readiness` → listo |
| Catálogo de la plataforma | <https://platform-staging-921a6837.up.railway.app/api/v1/public/catalog> | `401` sin credencial de servicio |
| Plataforma del equipo | <https://front-staging-28cd086c.up.railway.app/login> | Ingreso de caja, cocina, bodega y gestión |
| Salón del equipo | <https://front-staging-28cd086c.up.railway.app/salon> | Operación de mesas |
| Landing local | `http://127.0.0.1:8080` | `python main.py` |
| API local de la plataforma | `http://127.0.0.1:8000` | Valor por defecto si no hay `PLATFORM_PUBLIC_URL` |

## Páginas de la landing de staging

| Página | URL |
|---|---|
| Portada | <https://web-staging-91bf4c90.up.railway.app/> |
| Carta y pedido | <https://web-staging-91bf4c90.up.railway.app/carta.html> |
| Carta con QR de mesa | `https://web-staging-91bf4c90.up.railway.app/carta.html?m=<token>` |
| Seguimiento de pedido | `https://web-staging-91bf4c90.up.railway.app/carta.html#pedido=<token>` |
| Interludio | <https://web-staging-91bf4c90.up.railway.app/interludio.html> |
| Eventos | <https://web-staging-91bf4c90.up.railway.app/eventos.html> |

## API pública de este borde en staging

El navegador solo llama a estas rutas. La credencial de la plataforma no viaja al cliente.

| Método | URL |
|---|---|
| `GET` | <https://web-staging-91bf4c90.up.railway.app/health> |
| `GET` | <https://web-staging-91bf4c90.up.railway.app/api/config> |
| `GET` | <https://web-staging-91bf4c90.up.railway.app/api/menu> |
| `GET` | <https://web-staging-91bf4c90.up.railway.app/api/menu?menu=interludio> |
| `POST` | <https://web-staging-91bf4c90.up.railway.app/api/pedidos> |
| `GET` | `https://web-staging-91bf4c90.up.railway.app/api/pedidos/<token>` |
| `GET` | `https://web-staging-91bf4c90.up.railway.app/api/pedidos/<token>/qr` |

## Enlaces externos de la portada

| Destino | URL |
|---|---|
| Instagram | <https://www.instagram.com/fadwacafecultura> |
| Reseña en Google | <https://maps.app.goo.gl/fWyDZrN2R5HhdehF8> |
| Ingreso del equipo | <https://front-staging-28cd086c.up.railway.app/login> |
| Local | Arturo Prat 430, local 14, Chillán |

El botón «Equipo Fadwa» de `frontend/index.html` apunta hoy a la plataforma de staging. Cuando exista dominio propio hay que cambiar ese enlace.

## Qué no es este repositorio

- Producción sigue en `www.cafeteriafadwa.com`. Ese sitio no sirve `/api/config`, `/eventos.html` ni el JSON de salud de `fadwa-landing`.
- La API de la plataforma no es pública para el navegador: exige `Authorization: Bearer`.
- No hay URL de producción de la plataforma ni de esta landing sobre el dominio de la cafetería. El corte de DNS no está hecho.
