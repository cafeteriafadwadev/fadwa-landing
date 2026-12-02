import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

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
            self.assertEqual(body["menu"], "read-only-upstream")
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/carta.html") as response:
                self.assertEqual(response.status, 200)
                self.assertIn(b"carta", response.read().lower())
        finally:
            httpd.shutdown()


if __name__ == "__main__":
    unittest.main()
