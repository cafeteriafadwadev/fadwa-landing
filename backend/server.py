"""Borde publico. Sirve la carta observada y lee el menu vigente.

No publica precios, no abre la administracion y no usa la base de Railway.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import orders
import ratelimit
import seguridad
from menu import DEFAULT_UPSTREAM, MenuUpstreamError, fetch_public_menu, menu_source

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
LIMITE_PEDIDOS = ratelimit.desde_entorno()
BLOCKED = ("/admin.html", "/admin.js", "/api/admin", "/api/auth", "/api/session")


def menu_url(query: str) -> str:
    base = os.environ.get("MENU_UPSTREAM", DEFAULT_UPSTREAM)
    asked = parse_qs(query).get("menu", [""])[0]
    if asked == "interludio":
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
        if path == "/api/config":
            self._json(200, {"ordersEnabled": orders.enabled() and menu_source() == "platform"})
            return
        if path == "/api/menu":
            try:
                self._json(200, fetch_public_menu(menu_url(parsed.query), permitir_vacio=parse_qs(parsed.query).get("menu", [""])[0] == "interludio"))
            except (MenuUpstreamError, ValueError, OSError):  # incluye la carta vacia: nunca se publica un menu sin productos
                self._json(502, {"error": "la carta vigente no respondio"})
            return
        if path.startswith("/api/pedidos/") and path.endswith("/qr") and orders.enabled():
            status, body = orders.get_pickup_qr(path[len("/api/pedidos/"):-len("/qr")])
            if status == 200:
                self._bytes(200, "image/svg+xml", body)
            else:
                self._json(status, body)
            return
        if path.startswith("/api/pedidos/") and orders.enabled():
            status, body = orders.get_order(path.rsplit("/", 1)[-1])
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
        if urlparse(self.path).path == "/api/pedidos" and orders.enabled():
            ip = ratelimit.ip_cliente(self.client_address[0], self.headers.get("X-Forwarded-For"))
            if not LIMITE_PEDIDOS.permitir(ip):
                self._json(429, {"error": "demasiados envios, espera un minuto", "codigo": "limite"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0 or length > orders.MAX_BODY:
                self._json(413, {"error": "pedido demasiado grande"})
                return
            raw = self.rfile.read(length)
            status, body = orders.create_order(raw, self.headers.get("Idempotency-Key"))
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

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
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
