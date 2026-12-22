# Registro de cambios

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/). La versión vive en `VERSION`. El contrato con la plataforma (`contracts/platform-public-api.json`) se versiona aparte (hoy `0.5.0`).

## [Sin publicar]

(sin cambios pendientes)

## [0.7.1] - 2026-12-22

### Agregado
- Pie de la página de inicio: botón **«Equipo Fadwa · Ingresar a la plataforma →»** hacia el ingreso de la plataforma (borde dorado, mismos colores y tipografía; discreto para no confundirlo con la carta). Hoy apunta a la URL de staging; al tener dominio propio hay que cambiarlo en `frontend/index.html`.

## [0.7.0] - 2026-12-21

Primera versión etiquetada. Alineada con `fadwa-platform` `0.7.0`; el contrato con la plataforma sube a **`0.6.0`** (aditivo: código de retiro y QR).

### Agregado
- **Cabeceras de seguridad** en toda respuesta (CSP estricta sin `unsafe-inline`, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, COOP/CORP y HSTS sobre HTTPS) en `backend/seguridad.py`.
- **Favicon real** (`/favicon.ico`) y declaración del icono con ruta absoluta en todas las páginas.
- **Lista de archivos servibles**: solo extensiones permitidas, nunca ocultos ni fuera de `frontend/`; rutas bloqueadas comparadas decodificadas y sin distinguir mayúsculas.
- **Versión** (`VERSION`, `GET /health`) y 27 pruebas nuevas (78 en total).
- Contrato `0.5.0` con variantes (`variantId`) y carta de la plataforma (`MENU_SOURCE=platform`), publicados en `main`.

- **Código de retiro y QR del pedido:** `GET /api/pedidos/<token>/qr`; la confirmación muestra el código de 5 caracteres en grande y su QR, y el seguimiento (`#pedido=…`) también. Antes se mostraba el token de 32 caracteres como «código», imposible de teclear o dictar en el mostrador.

### Cambiado
- `index.html` sin `<style>` en línea (pasa a `index.css`) para no necesitar `unsafe-inline`.
- `HEAD` ya no devuelve cuerpo; la cabecera `Server` no revela versiones.

### Corregido
- **Una carta sin productos borraba los de la página.** Ahora es un fallo de la fuente (`502`) y `carta.js` nunca reemplaza una carta visible por una vacía.
