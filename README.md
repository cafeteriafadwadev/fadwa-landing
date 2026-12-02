# fadwa-landing

Esqueleto del borde publico de Cafeteria Fadwa. No sustituye el sitio en produccion.

Repositorio: https://github.com/cherrera0001/fadwa-landing (privado). La organizacion hotelherencia rechazo la creacion; el traslado queda pendiente de membresia.

La carta vigente sigue en https://www.cafeteriafadwa.com/ . Este arbol no se despliega encima.

`frontend/` contiene el cliente publico observado el 2026-12-02: portada, carta, Interludio y administracion. La carta pide `GET /api/menu` al mismo host. Ese servidor no esta en este repositorio: en Railway, el proyecto `fadwa-cafe` ambiente `staging` tiene Postgres desplegado y los servicios `web` y `club` con cero despliegues.

Diagnostico: `../../fase-0/`. Contrato canonico: `../fadwa-platform/contracts/public-api.yaml`.

## Que hay

- `design-system/tokens.json`: colores extraidos el 2026-12-02, sin aprobar.
- `frontend/`: portada de referencia que no llama a una API nueva.
- `backend/`: proceso minimo con `GET /health`. No consulta la base de Fadwa ni la de Herencia.
- `contracts/README.md`: este repo no edita el OpenAPI.

## Prueba

```text
python -m unittest discover -s tests
```
