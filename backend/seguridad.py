"""Cabeceras de seguridad y archivos servibles del borde publico.

Todas las respuestas HTTP pasan por Handler.end_headers() (ver server.py), asi que ninguna ruta —ni 200, ni 404, ni 405, ni 502—
sale sin estas cabeceras.
"""
import os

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

_CSP_TURNSTILE = "; ".join([
    "default-src 'self'",
    "script-src 'self' https://challenges.cloudflare.com",
    "style-src 'self' https://fonts.googleapis.com",
    "font-src https://fonts.gstatic.com",
    "img-src 'self' data:",
    "connect-src 'self' https://challenges.cloudflare.com",
    "frame-src https://challenges.cloudflare.com",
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
    csp = _CSP_TURNSTILE if (os.environ.get("TURNSTILE_SITE_KEY") or "").strip() else CSP
    salida = [(k, csp if k == "Content-Security-Policy" else v) for k, v in BASE]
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
