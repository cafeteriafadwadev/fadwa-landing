"""Borde publico. Sirve la carta observada y lee el menu vigente.

No publica precios, no abre la administracion y no usa la base de Railway.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import client_context
import orders
import ratelimit
import seguridad
from menu import DEFAULT_UPSTREAM, MenuUpstreamError, fetch_public_menu, menu_source, normalizar_menu

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
LIMITE_PEDIDOS = ratelimit.desde_entorno()
LIMITE_MENU = ratelimit.menu_desde_entorno()
BLOCKED = ("/admin.html", "/admin.js", "/api/admin", "/api/auth", "/api/session")


def menu_pedido(query: str) -> str:
    """Menu publico pedido en la query. Desconocido o ausente = carta."""
    return normalizar_menu(parse_qs(query).get("menu", [""])[0])


def menu_url(query: str) -> str:
    base = os.environ.get("MENU_UPSTREAM", DEFAULT_UPSTREAM)
    if menu_pedido(query) == "interludio":
        join = "&" if "?" in base else "?"
        return base + join + "menu=interludio"
    return base


def normalizar(path: str) -> str:
    """Ruta decodificada, sin barras repetidas y en minusculas para comparar con la lista de bloqueo (no distingue %61dmin ni //admin)."""
    texto = unquote(path)
    while "//" in texto:
        texto = texto.replace("//", "/")
    return texto.lower()


def blocked(path: str) -> bool:
    ruta = normalizar(path)
    return any(ruta == item or ruta.startswith(item + "/") for item in BLOCKED)


def static_file(path: str) -> Path | None:
    """Archivo estatico servible o None. Solo extensiones permitidas, nunca archivos ocultos ni fuera de /frontend."""
    ruta = normalizar(path)
    relative = "index.html" if ruta in ("", "/") else ruta.lstrip("/")
    if "\x00" in relative or "\\" in relative or any(parte.startswith(".") for parte in relative.split("/")):
        return None
    candidate = (FRONTEND / relative).resolve()
    if FRONTEND.resolve() not in candidate.parents:
        return None
    if candidate.suffix.lower() not in seguridad.PERMITIDOS or not candidate.is_file():
        return None
    return candidate


class Handler(BaseHTTPRequestHandler):
    server_version = "Fadwa"
    sys_version = ""

    def version_string(self) -> str:
        return "Fadwa"  # no revela el software ni la version de Python

    def _https(self) -> bool:
        return (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip().lower() == "https" or bool(os.environ.get("RAILWAY_ENVIRONMENT"))

    def _contexto_cliente(self) -> client_context.ContextoCliente:
        return client_context.extraer(self.headers, self.client_address[0])

    def _ip_limite(self) -> str:
        return ratelimit.ip_cliente(
            self.client_address[0],
            self.headers.get("X-Forwarded-For"),
            self.headers.get("CF-Connecting-IP"),
        )

    def end_headers(self) -> None:
        """Punto unico por el que sale TODA respuesta: aqui se agregan las cabeceras de seguridad (ver seguridad.py)."""
        for nombre, valor in seguridad.cabeceras(self._https()):
            self.send_header(nombre, valor)
        super().end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if blocked(path):
            self._json(404, {"error": "no publicado"})
            return
        if path == "/health":
            from health import health
            body = health()
            source = menu_source()
            body["menu"] = "platform-public-catalog" if source == "platform" else "read-only-upstream"
            body["menuSource"] = source
            self._json(200, body)
            return
        if path.startswith("/api/") and not client_context.edge_autorizado(self.headers):
            self._json(403, {"error": "acceso no autorizado", "codigo": "origen_invalido"})
            return
        if path == "/api/config":
            self._json(200, {
                "ordersEnabled": orders.enabled() and menu_source() == "platform",
                "turnstileSiteKey": client_context.turnstile_site_key(),
            })
            return
        if path == "/api/menu":
            permitido, espera = LIMITE_MENU.permitir_con_espera(self._ip_limite())
            if not permitido:
                self._json(
                    429,
                    {"error": "demasiadas consultas de carta, espera un momento", "codigo": "limite_tasa"},
                    extra_headers={"Retry-After": str(espera)},
                )
                return
            ctx = self._contexto_cliente()
            signed = client_context.cabeceras_firmadas(ctx)
            try:
                self._json(
                    200,
                    fetch_public_menu(
                        menu_url(parsed.query),
                        permitir_vacio=menu_pedido(parsed.query) == "interludio",
                        client_headers=signed,
                        menu=menu_pedido(parsed.query),
                    ),
                )
            except (MenuUpstreamError, ValueError, OSError):  # incluye la carta vacia: nunca se publica un menu sin productos
                self._json(502, {"error": "la carta vigente no respondio"})
            return
        if path.startswith("/api/pedidos/") and path.endswith("/qr") and orders.enabled():
            signed = client_context.cabeceras_firmadas(self._contexto_cliente())
            status, body = orders.get_pickup_qr(path[len("/api/pedidos/"):-len("/qr")], client_headers=signed)
            if status == 200:
                self._bytes(200, "image/svg+xml", body)
            else:
                self._json(status, body)
            return
        if path.startswith("/api/pedidos/") and orders.enabled():
            signed = client_context.cabeceras_firmadas(self._contexto_cliente())
            status, body = orders.get_order(path.rsplit("/", 1)[-1], client_headers=signed)
            self._json(status, body)
            return
        if path.startswith("/api/"):
            self._json(404, {"error": "no publicado"})
            return
        found = static_file(path)
        if found is None:
            self._json(404, {"error": "no encontrado"})
            return
        data = found.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type(found))
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "public, max-age=86400" if found.suffix.lower() in seguridad.CACHE_ESTATICO else "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path.startswith("/api/") and not client_context.edge_autorizado(self.headers):
            self._json(403, {"error": "acceso no autorizado", "codigo": "origen_invalido"})
            return
        if path == "/api/pedidos" and orders.enabled():
            ip = self._ip_limite()
            permitido, espera = LIMITE_PEDIDOS.permitir_con_espera(ip)
            if not permitido:
                self._json(
                    429,
                    {"error": "demasiados envios, espera un minuto", "codigo": "limite"},
                    extra_headers={"Retry-After": str(espera)},
                )
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0 or length > orders.MAX_BODY:
                self._json(413, {"error": "pedido demasiado grande"})
                return
            raw = self.rfile.read(length)
            ctx = self._contexto_cliente()
            signed = client_context.cabeceras_firmadas(ctx)
            status, body = orders.create_order(
                raw,
                self.headers.get("Idempotency-Key"),
                client_headers=signed,
                remote_ip=ctx.ip,
            )
            self._json(status, body)
            return
        self._json(405, {"error": "este borde no escribe la carta"})

    def do_PUT(self) -> None:
        self.do_POST()

    def do_DELETE(self) -> None:
        self.do_POST()

    def log_message(self, fmt: str, *args) -> None:
        return

    def _bytes(self, status: int, content_type: str, datos: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(datos)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(datos)

    def _json(self, status: int, body: dict, extra_headers: dict[str, str] | None = None) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        for nombre, valor in (extra_headers or {}).items():
            self.send_header(nombre, valor)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(raw)


def content_type(path: Path) -> str:
    return seguridad.PERMITIDOS.get(path.suffix.lower(), "application/octet-stream")


def main() -> None:
    import entorno

    entorno.cargar()  # .env universal del workspace; no pisa variables reales ni carga en Railway/CI
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
