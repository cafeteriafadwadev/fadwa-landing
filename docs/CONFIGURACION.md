# Configuración

## Arranque local

```text
python main.py
```

Equivale a `python backend/server.py`. El proceso escucha en `0.0.0.0` y en `PORT` (defecto `8080`).

En local, `backend/entorno.py` completa variables desde el `.env` del repositorio o del workspace Fadwa. No pisa variables ya definidas. No carga nada si existe `RAILWAY_ENVIRONMENT`, `CI` o `FADWA_SIN_ENV=1`. `FADWA_ENV_FILE` fija un archivo concreto.

Nunca se imprimen valores secretos.

## Modos

### Legacy (defecto)

```text
MENU_SOURCE=legacy
MENU_UPSTREAM=https://www.cafeteriafadwa.com/api/menu
```

La carta sale del sitio de producción. Los pedidos quedan apagados. Sirve para ver la carta sin plataforma.

### Plataforma

```text
MENU_SOURCE=platform
PLATFORM_PUBLIC_URL=https://platform-staging-921a6837.up.railway.app
PUBLIC_API_TOKEN=<el mismo token de la plataforma>
ORDERS_ENABLED=1
```

La carta y los pedidos salen de la API de staging. El token no se escribe en el repositorio.

En local, si la plataforma corre en la máquina:

```text
PLATFORM_PUBLIC_URL=http://127.0.0.1:8000
```

## Variables

| Variable | Defecto | Uso |
|---|---|---|
| `PORT` | `8080` | Puerto HTTP |
| `MENU_SOURCE` | `legacy` | `legacy` o `platform` |
| `MENU_UPSTREAM` | `https://www.cafeteriafadwa.com/api/menu` | Carta en modo legacy |
| `PLATFORM_PUBLIC_URL` | — | Base de la API de la plataforma |
| `BACKEND_URL` | — | Respaldo de la base si falta `PLATFORM_PUBLIC_URL` |
| `PUBLIC_API_TOKEN` | — | Bearer de servicio. Obligatorio en modo platform y para pedidos |
| `ORDERS_ENABLED` | apagado | `1` habilita `/api/pedidos` |
| `ORDERS_RATE_MAX` | `10` | Envíos de pedido por IP y minuto |
| `MENU_RATE_MAX` | `60` | Consultas de carta por IP y minuto |
| `EDGE_SHARED_SECRET` | vacío | Si está definido, `/api/*` exige `X-Fadwa-Edge` |
| `TURNSTILE_SITE_KEY` | vacío | Clave pública; se expone en `/api/config` |
| `TURNSTILE_SECRET_KEY` | vacío | Si está definida, el alta de pedido exige Turnstile |
| `CONFIAR_PROXY` | vacío | `1` permite leer `X-Forwarded-For` fuera de Railway |
| `FADWA_ENV_FILE` | — | Ruta explícita del `.env` |
| `FADWA_SIN_ENV` | — | `1` impide cargar `.env` |

Plantilla sin valores: [`.env.example`](../.env.example).

## Staging (Railway)

Servicio `web` del proyecto `fadwa-cafe`, ambiente `staging`.

URL: <https://web-staging-91bf4c90.up.railway.app/>

Variables mínimas del servicio, solo nombres: `PLATFORM_PUBLIC_URL`, `PUBLIC_API_TOKEN`, `MENU_SOURCE`, `ORDERS_ENABLED`. El procedimiento de despliegue está en `fadwa-platform/docs/runbooks/staging-railway.md`.

Comprobación:

```text
curl -s https://web-staging-91bf4c90.up.railway.app/health
curl -s https://web-staging-91bf4c90.up.railway.app/api/config
curl -s https://platform-staging-921a6837.up.railway.app/version
curl -s https://platform-staging-921a6837.up.railway.app/readiness
```

## Producción

El sitio de clientes sigue en <https://www.cafeteriafadwa.com/>. Este repositorio no se despliega ahí mientras Gerencia no autorice el corte.

## Pruebas

```text
python -m unittest discover -s tests
```

CI (`.github/workflows/ci.yml`) usa Python 3.12 y el mismo comando.
