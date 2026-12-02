# fadwa-landing

Esqueleto del borde publico de Cafeteria Fadwa. No sustituye el sitio en produccion.

Repositorio: https://github.com/cafeteriafadwadev/fadwa-landing (privado).

La carta vigente sigue en https://www.cafeteriafadwa.com/ . Este arbol se despliega en el servicio `web` del ambiente `staging` de Railway y solo lee `GET /api/menu`. No reemplaza el dominio publico ni escribe precios.

`frontend/` contiene el cliente publico observado el 2026-12-02: portada, carta, Interludio y administracion. La carta pide `GET /api/menu` al mismo host. Ese servidor no esta en este repositorio: en Railway, el proyecto `fadwa-cafe` ambiente `staging` tiene Postgres desplegado y los servicios `web` y `club` con cero despliegues.

Diagnostico: `../../fase-0/`. Contrato canonico: `../fadwa-platform/contracts/public-api.yaml`.

## Que hay

- `design-system/tokens.json`: colores extraidos el 2026-12-02, sin aprobar.
- `frontend/`: portada de referencia que no llama a una API nueva.
- `backend/`: sirve el cliente y reenvia `GET /api/menu` y `GET /api/menu?menu=interludio` desde la web publica. No abre `/api/admin` ni `/api/auth`. No consulta Postgres.
- `contracts/README.md`: este repo no edita el OpenAPI.

## Prueba

```text
python -m unittest discover -s tests
```
