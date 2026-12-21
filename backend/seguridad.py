"""Cabeceras de seguridad del borde publico. Un solo lugar: el servidor las agrega en `end_headers`, de modo que ninguna
respuesta (pagina, JSON, 404, error, HEAD, POST) pueda salir sin ellas. Cambiarlas exige tocar este archivo y sus pruebas."""
from __future__ import annotations

# La landing no ejecuta script en linea, no usa estilos en linea ni controladores `on*=`. Las pruebas lo verifican sobre cada pagina:
# si alguien agrega uno, falla la prueba antes de que la politica lo bloquee en produccion.
CSP = "; ".join([
    "default-src 'self'",
    "script-src 'self'",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self'",
    "object-src 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "frame-ancestors 'none'",
])

BASE = (
    ("Content-Security-Policy", CSP),
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "strict-origin-when-cross-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Cross-Origin-Resource-Policy", "same-origin"),
    ("X-Permitted-Cross-Domain-Policies", "none"),
)
HSTS = ("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
UPGRADE = "upgrade-insecure-requests"


def cabeceras(https: bool) -> list[tuple[str, str]]:
    """HSTS y upgrade-insecure-requests solo tienen sentido sobre HTTPS (detras del proxy: X-Forwarded-Proto)."""
    salida = list(BASE)
    if https:
        salida = [(k, v + "; " + UPGRADE if k == "Content-Security-Policy" else v) for k, v in salida]
        salida.append(HSTS)
    return salida


# Solo se sirven estos tipos desde /frontend. Cualquier otro archivo (por error o por un despliegue sucio) responde 404.
PERMITIDOS = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}
# Recursos que cambian poco: el navegador los puede guardar un dia. Lo demas (paginas, scripts, datos) siempre se revalida.
CACHE_ESTATICO = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".ico", ".woff2"}
