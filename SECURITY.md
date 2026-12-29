# Seguridad

Reportar al responsable de Cafetería Fadwa. No abrir issues públicos con detalles de la administración de la carta.

- Este repositorio **no guarda secretos**: `.env` está ignorado y `GET /health` no recibe parámetros de negocio.
- La administración viva de la carta está en `fadwa-platform`. No reproducir aquí rutas de autenticación ni de administración.
- Cabeceras y lista de archivos servibles: `backend/seguridad.py`. Cualquier cambio exige actualizar `tests/test_seguridad.py`, que comprueba que **toda** respuesta las lleve, que ninguna página use script o estilo en línea y que no se sirvan archivos ocultos ni fuera de `frontend/`.
- Una carta sin productos nunca se publica: se trata como fallo de la fuente (`502`).
- El token de servicio (`PUBLIC_API_TOKEN`) no llega al navegador. Las URLs públicas y el contrato de integración están en `docs/URLS.md` y `docs/INTEGRACION.md`.
