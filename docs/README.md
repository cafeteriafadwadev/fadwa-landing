# Documentación de fadwa-landing

Índice de la documentación de este borde. El README de la raíz es la puerta de entrada.

## Lectura recomendada

1. [`URLS.md`](URLS.md) — URLs reales de producción, staging y local.
2. [`ARQUITECTURA.md`](ARQUITECTURA.md) — páginas, flujo y límites.
3. [`API.md`](API.md) — API HTTP que usa el navegador.
4. [`INTEGRACION.md`](INTEGRACION.md) — cómo este borde habla con la plataforma.
5. [`FUNCIONES.md`](FUNCIONES.md) — funciones de backend y frontend.
6. [`CONFIGURACION.md`](CONFIGURACION.md) — variables y arranque.

## Otros documentos del repositorio

| Documento | Para qué |
|---|---|
| [`../README.md`](../README.md) | Resumen, URLs y arranque |
| [`../contracts/README.md`](../contracts/README.md) | Contrato OpenAPI fijado y fixtures |
| [`../CHANGELOG.md`](../CHANGELOG.md) | Historial de cambios |
| [`../SECURITY.md`](../SECURITY.md) | Seguridad y reporte |
| [`../AGENTS.md`](../AGENTS.md) | Límites de este repositorio |
| [`../specs/README.md`](../specs/README.md) | Relación con la especificación maestra |
| [`bitacora/2026-12-16.md`](bitacora/2026-12-16.md) | Bitácora del día en que se conectó la carta de la plataforma |

La especificación maestra vive fuera de este repositorio. Este borde **consume** el contrato público de la plataforma; no lo redefine.

El diagnóstico de fase 0 está en `../../docs/fase-0/` del workspace Fadwa, para no duplicar la maestra.
