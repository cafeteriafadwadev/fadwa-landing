"""Borde publico. Sirve la carta observada y lee el menu vigente.

No publica precios, no abre la administracion y no usa la base de Railway.
"""
from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import orders
import ratelimit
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


def blocked(path: str) -> bool:
    return any(path == item or path.startswith(item + "/") for item in BLOCKED)


def static_file(path: str) -> Path | None:
    relative = "index.html" if path in ("", "/") else path.lstrip("/")
    candidate = (FRONTEND / relative).resolve()
    if FRONTEND.resolve() not in candidate.parents and candidate != FRONTEND.resolve():
        return None
    if candidate.is_file():
        return candidate
    return None


class Handler(BaseHTTPRequestHandler):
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
                self._json(200, fetch_public_menu(menu_url(parsed.query)))
            except (MenuUpstreamError, ValueError, OSError):
                self._json(502, {"error": "la carta vigente no respondio"})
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
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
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

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(raw)


def content_type(path: Path) -> str:
    return {
        ".html": "text/html; charset=utf-8",
        ".css": "text/css; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".png": "image/png",
        ".json": "application/json; charset=utf-8",
        ".svg": "image/svg+xml",
    }.get(path.suffix.lower(), "application/octet-stream")


def main() -> None:
    import entorno

    entorno.cargar()  # .env universal del workspace; no pisa variables reales ni carga en Railway/CI
    port = int(os.environ.get("PORT", "8080"))
    server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
    server.serve_forever()


if __name__ == "__main__":
    main()
