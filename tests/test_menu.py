import json
import os
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


def load(name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / "backend" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class MenuProjectionTest(unittest.TestCase):
    def test_deja_fuera_costo_stock_y_datos_de_personas(self):
        menu = load("menu")
        projected = menu.project_public({
            "categories": [{
                "id": "calientes",
                "title": "Calientes",
                "secret": "no",
                "items": [{
                    "id": "turco",
                    "title": "Cafe turco",
                    "price": 2200,
                    "cost": 400,
                    "stock": 12,
                    "email": "nadie@ejemplo.cl",
                    "variants": [{"name": "chico", "price": 1800, "cost": 100}],
                }],
            }]
        })
        blob = json.dumps(projected)
        self.assertNotIn("cost", blob)
        self.assertNotIn("stock", blob)
        self.assertNotIn("email", blob)
        self.assertNotIn("secret", blob)
        self.assertEqual(projected["categories"][0]["items"][0]["price"], 2200)
        self.assertFalse(projected["writable"])

    def test_el_servidor_no_abre_la_administracion(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        server = load("server")
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        port = httpd.server_address[1]
        try:
            for path in ("/admin.html", "/admin.js", "/api/admin/menu", "/api/auth/login", "/api/session"):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}{path}")
                self.assertEqual(caught.exception.code, 404)
            request = urllib.request.Request(f"http://127.0.0.1:{port}/api/menu", method="POST")
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(request)
            self.assertEqual(caught.exception.code, 405)
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health") as response:
                body = json.loads(response.read().decode())
            self.assertEqual(body["catalog"], "not-owned")
            self.assertEqual(body["menuSource"], "legacy")
            self.assertEqual(body["menu"], "read-only-upstream")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/carta.html") as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"carta", response.read().lower())
        finally:
            httpd.shutdown()

    def test_dual_read_platform_adapta_catalog_sin_secretos(self):
        menu = load("menu")
        platform_payload = {
            "sucursalId": "CENTRO",
            "categories": [{
                "id": "barra",
                "title": "Barra",
                "items": [{
                    "id": "espresso",
                    "title": "Espresso",
                    "price": 2200,
                    "currency": "CLP",
                    "revision": 1,
                    "categoryId": "barra",
                    "active": True,
                    "cost": 100,
                    "stock": 5,
                }],
            }],
        }

        class FakeHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                raw = json.dumps(platform_payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                return

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), FakeHandler)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        port = upstream.server_address[1]
        env = {
            "MENU_SOURCE": "platform",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{port}",
            "PUBLIC_API_TOKEN": "token-de-prueba",
        }
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                projected = menu.fetch_public_menu()
            blob = json.dumps(projected)
            self.assertNotIn("cost", blob)
            self.assertNotIn("stock", blob)
            self.assertEqual(projected["source"], "platform-public-catalog")
            self.assertEqual(projected["categories"][0]["items"][0]["price"], 2200)
            self.assertFalse(projected["writable"])
        finally:
            upstream.shutdown()

    def test_dual_read_platform_5xx_no_inventa_carta(self):
        menu = load("menu")

        class FailHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(503)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"detail":"caido"}')

            def log_message(self, *args):
                return

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), FailHandler)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        port = upstream.server_address[1]
        env = {
            "MENU_SOURCE": "platform",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{port}",
            "PUBLIC_API_TOKEN": "token-de-prueba",
        }
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                with self.assertRaises(menu.MenuUpstreamError):
                    menu.fetch_public_menu()
        finally:
            upstream.shutdown()

    def test_servidor_platform_502_si_upstream_falla(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        server = load("server")
        menu = load("menu")

        class FailHandler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(500)
                self.end_headers()

            def log_message(self, *args):
                return

        upstream = ThreadingHTTPServer(("127.0.0.1", 0), FailHandler)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        up_port = upstream.server_address[1]

        env = {
            "MENU_SOURCE": "platform",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{up_port}",
            "PUBLIC_API_TOKEN": "token-de-prueba",
        }
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/api/menu")
                self.assertEqual(caught.exception.code, 502)
        finally:
            httpd.shutdown()
            upstream.shutdown()


class MenuInterludioTest(unittest.TestCase):
    def _servir(self, handler):
        upstream = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        return upstream

    def test_normaliza_menu_desconocido_a_carta(self):
        menu = load("menu")
        self.assertEqual(menu.normalizar_menu(None), "carta")
        self.assertEqual(menu.normalizar_menu(""), "carta")
        self.assertEqual(menu.normalizar_menu("carta"), "carta")
        self.assertEqual(menu.normalizar_menu("INTERLUDIO"), "interludio")
        self.assertEqual(menu.normalizar_menu("otro"), "carta")
        self.assertEqual(menu.normalizar_menu("interludio&x=1"), "carta")

    def test_platform_reenvia_menu_interludio_y_no_mezcla_cartas(self):
        menu = load("menu")
        vistos = []

        class Catalogo(BaseHTTPRequestHandler):
            def do_GET(self):
                vistos.append(self.path)
                if "menu=interludio" in self.path:
                    payload = {
                        "menu": "interludio",
                        "categories": [{
                            "id": "interludio-salado",
                            "title": "Salado",
                            "items": [{"id": "i1", "title": "Tabla", "price": 5000, "nota": "Para compartir"}],
                        }],
                    }
                else:
                    payload = {
                        "menu": "carta",
                        "categories": [{
                            "id": "calientes",
                            "title": "Calientes",
                            "items": [{"id": "c1", "title": "Cafe turco", "price": 2200, "note": "Puede ser en version frappe"}],
                        }],
                    }
                raw = json.dumps(payload).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                return

        upstream = self._servir(Catalogo)
        port = upstream.server_address[1]
        env = {
            "MENU_SOURCE": "platform",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{port}",
            "PUBLIC_API_TOKEN": "token-de-prueba",
        }
        try:
            with mock.patch.dict(os.environ, env, clear=False):
                carta = menu.fetch_public_menu(menu="carta")
                interludio = menu.fetch_public_menu(menu="interludio", permitir_vacio=True)
                carta_otra_vez = menu.fetch_public_menu(menu="carta")
                desconocido = menu.fetch_public_menu(menu="no-existe")
        finally:
            upstream.shutdown()

        self.assertEqual(vistos[0], "/api/v1/public/catalog")
        self.assertEqual(vistos[1], "/api/v1/public/catalog?menu=interludio")
        self.assertEqual(vistos[2], "/api/v1/public/catalog")
        self.assertEqual(vistos[3], "/api/v1/public/catalog")
        self.assertEqual(carta["categories"][0]["id"], "calientes")
        self.assertEqual(interludio["categories"][0]["id"], "interludio-salado")
        self.assertEqual(carta_otra_vez["categories"][0]["id"], "calientes")
        self.assertEqual(desconocido["categories"][0]["id"], "calientes")
        self.assertEqual(interludio["categories"][0]["items"][0]["note"], "Para compartir")
        self.assertNotIn("nota", interludio["categories"][0]["items"][0])
        self.assertEqual(carta["categories"][0]["items"][0]["note"], "Puede ser en version frappe")

    def test_servidor_separa_interludio_de_carta_y_cae_a_carta_si_menu_invalido(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        server = load("server")
        vistos = []

        class Catalogo(BaseHTTPRequestHandler):
            def do_GET(self):
                vistos.append(self.path)
                if "menu=interludio" in self.path:
                    cats = [{"id": "interludio-cafe", "title": "Cafe", "items": [
                        {"id": f"i{n}", "title": f"Item {n}", "price": 1000 + n, "nota": "Nota interludio"} for n in range(3)
                    ]}]
                else:
                    cats = [{"id": "salado", "title": "Salado", "items": [
                        {"id": "s1", "title": "Empanada", "price": 3500, "note": "Nota carta"}
                    ]}]
                raw = json.dumps({"categories": cats}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *args):
                return

        upstream = self._servir(Catalogo)
        up_port = upstream.server_address[1]
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        port = httpd.server_address[1]
        env = {
            "MENU_SOURCE": "platform",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{up_port}",
            "PUBLIC_API_TOKEN": "token-de-prueba",
        }

        def leer(path):
            with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}") as response:
                return json.loads(response.read().decode())

        try:
            with mock.patch.dict(os.environ, env, clear=False):
                carta = leer("/api/menu")
                interludio = leer("/api/menu?menu=interludio")
                carta_despues = leer("/api/menu")
                invalido = leer("/api/menu?menu=postre")
                interludio_despues = leer("/api/menu?menu=interludio")
        finally:
            httpd.shutdown()
            upstream.shutdown()

        self.assertEqual(carta["categories"][0]["id"], "salado")
        self.assertEqual(interludio["categories"][0]["id"], "interludio-cafe")
        self.assertEqual(sum(len(c["items"]) for c in interludio["categories"]), 3)
        self.assertEqual(carta_despues["categories"][0]["id"], "salado")
        self.assertEqual(invalido["categories"][0]["id"], "salado")
        self.assertEqual(interludio_despues["categories"][0]["items"][0]["note"], "Nota interludio")
        self.assertEqual(carta["categories"][0]["items"][0]["note"], "Nota carta")
        self.assertIn("/api/v1/public/catalog?menu=interludio", vistos)
        self.assertEqual(vistos.count("/api/v1/public/catalog?menu=interludio"), 2)
        self.assertNotIn("/api/v1/public/catalog?menu=postre", vistos)

    def test_legacy_sigue_pidiendo_interludio_al_upstream(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        server = load("server")
        with mock.patch.dict(os.environ, {"MENU_UPSTREAM": "https://www.cafeteriafadwa.com/api/menu"}, clear=False):
            self.assertEqual(server.menu_url("menu=interludio"), "https://www.cafeteriafadwa.com/api/menu?menu=interludio")
            self.assertEqual(server.menu_url("menu=otro"), "https://www.cafeteriafadwa.com/api/menu")
            self.assertEqual(server.menu_url(""), "https://www.cafeteriafadwa.com/api/menu")


if __name__ == "__main__":
    unittest.main()
