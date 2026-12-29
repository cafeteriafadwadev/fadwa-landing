"""Garantias del borde publico que no deben romperse: cabeceras en TODA respuesta, favicon real, solo archivos permitidos,
sin script ni estilo en linea (la CSP no puede bloquear nada), y una carta vacia nunca reemplaza a la que ya se ve."""
import http.client
import json
import re
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import menu  # noqa: E402
import seguridad  # noqa: E402
import server  # noqa: E402

OBLIGATORIAS = ["Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Permissions-Policy",
                "Cross-Origin-Opener-Policy", "Cross-Origin-Resource-Policy"]


class Servidor:
    def __enter__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.puerto = self.httpd.server_address[1]
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()

    def pedir(self, metodo, ruta, cabeceras=None, cuerpo=None):
        c = http.client.HTTPConnection("127.0.0.1", self.puerto, timeout=10)
        c.request(metodo, ruta, body=cuerpo, headers=cabeceras or {})
        r = c.getresponse()
        datos = r.read()
        h = {k.lower(): v for k, v in r.getheaders()}
        c.close()
        return r.status, h, datos


class CabecerasEnTodaRespuesta(unittest.TestCase):
    RUTAS = [("GET", "/"), ("GET", "/carta.html"), ("GET", "/interludio.html"), ("GET", "/favicon.ico"), ("GET", "/img/logo-fadwa.png"),
             ("GET", "/carta.js"), ("GET", "/health"), ("GET", "/api/config"), ("GET", "/api/otra"), ("GET", "/no-existe"),
             ("GET", "/admin.html"), ("GET", "/%61dmin.html"), ("GET", "//admin.html"), ("GET", "/ADMIN.JS"), ("HEAD", "/carta.html"),
             ("HEAD", "/no-existe"), ("POST", "/api/pedidos"), ("PUT", "/x"), ("DELETE", "/x")]

    def test_toda_ruta_y_metodo_lleva_las_cabeceras_de_seguridad(self):
        with Servidor() as s:
            for metodo, ruta in self.RUTAS:
                estado, h, _ = s.pedir(metodo, ruta, cuerpo=b"{}" if metodo in ("POST", "PUT") else None)
                for nombre in OBLIGATORIAS:
                    self.assertIn(nombre.lower(), h, f"{metodo} {ruta} ({estado}) sin {nombre}")
                self.assertEqual(h["x-content-type-options"], "nosniff")
                self.assertEqual(h["x-frame-options"], "DENY")

    def test_la_politica_de_contenido_es_estricta(self):
        csp = seguridad.CSP
        for requerido in ("default-src 'self'", "script-src 'self'", "object-src 'none'", "frame-ancestors 'none'", "base-uri 'self'", "form-action 'self'"):
            self.assertIn(requerido, csp)
        for prohibido in ("unsafe-inline", "unsafe-eval", "*", "http:"):
            self.assertNotIn(prohibido, csp)

    def test_hsts_y_upgrade_solo_sobre_https(self):
        with Servidor() as s:
            _, h, _ = s.pedir("GET", "/health")
            self.assertNotIn("strict-transport-security", h)
            self.assertNotIn("upgrade-insecure-requests", h["content-security-policy"])
            _, h, _ = s.pedir("GET", "/health", {"X-Forwarded-Proto": "https"})
            self.assertIn("max-age=31536000", h["strict-transport-security"])
            self.assertIn("upgrade-insecure-requests", h["content-security-policy"])

    def test_no_revela_version_del_servidor(self):
        with Servidor() as s:
            _, h, _ = s.pedir("GET", "/health")
            self.assertEqual(h["server"], "Fadwa")
            self.assertNotIn("Python", h["server"])

    def test_head_no_trae_cuerpo(self):
        with Servidor() as s:
            for ruta in ("/carta.html", "/no-existe"):
                _, h, cuerpo = s.pedir("HEAD", ruta)
                self.assertEqual(cuerpo, b"", ruta)
                self.assertGreater(int(h["content-length"]), 0)


class Favicon(unittest.TestCase):
    def test_favicon_ico_existe_es_un_icono_y_se_puede_guardar(self):
        with Servidor() as s:
            estado, h, cuerpo = s.pedir("GET", "/favicon.ico", {"Accept": "image/avif,image/webp,image/png,image/svg+xml,image/*;q=0.8"})
            self.assertEqual(estado, 200)
            self.assertEqual(h["content-type"], "image/x-icon")
            self.assertEqual(cuerpo[:4], b"\x00\x00\x01\x00")  # cabecera ICO real
            self.assertIn("max-age", h["cache-control"])

    def test_todas_las_paginas_declaran_icono_absoluto(self):
        for pagina in (ROOT / "frontend").glob("*.html"):
            html = pagina.read_text(encoding="utf-8")
            self.assertIn('rel="icon" href="/favicon.ico"', html, pagina.name)
            self.assertIn('href="/img/logo-fadwa.png"', html, pagina.name)

    def test_las_paginas_se_revalidan_siempre(self):
        with Servidor() as s:
            for ruta in ("/", "/carta.html", "/carta.js"):
                self.assertEqual(s.pedir("GET", ruta)[1]["cache-control"], "no-store", ruta)


class SoloArchivosPermitidos(unittest.TestCase):
    def test_no_sirve_ocultos_ni_extensiones_fuera_de_lista_ni_salidas_del_directorio(self):
        (ROOT / "frontend" / ".secreto").write_text("x", encoding="utf-8")
        (ROOT / "frontend" / "nota.txt").write_text("x", encoding="utf-8")
        try:
            with Servidor() as s:
                for ruta in ("/.secreto", "/nota.txt", "/../backend/server.py", "/%2e%2e/backend/server.py", "/img/../../main.py", "/%00", "/backend/server.py", "/.git/config"):
                    self.assertEqual(s.pedir("GET", ruta)[0], 404, ruta)
        finally:
            (ROOT / "frontend" / ".secreto").unlink()
            (ROOT / "frontend" / "nota.txt").unlink()

    def test_la_administracion_no_se_publica_con_ninguna_variante(self):
        with Servidor() as s:
            for ruta in ("/admin.html", "/ADMIN.html", "/%61dmin.html", "//admin.html", "/admin.js", "/api/admin/x", "/API/ADMIN", "/api/auth", "/api/session"):
                self.assertEqual(s.pedir("GET", ruta)[0], 404, ruta)


class SinScriptNiEstiloEnLinea(unittest.TestCase):
    """Si una pagina tuviera script o estilo en linea, la CSP lo bloquearia en produccion. Se detecta aqui, antes."""

    def test_paginas_publicas(self):
        for pagina in (ROOT / "frontend").glob("*.html"):
            if pagina.name == "admin.html":
                continue
            html = pagina.read_text(encoding="utf-8")
            self.assertEqual(re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html), [], f"{pagina.name}: script en linea")
            self.assertNotRegex(html, r"<style[\s>]", f"{pagina.name}: <style> en linea")
            self.assertNotRegex(html, r"\sstyle\s*=", f"{pagina.name}: atributo style")
            self.assertNotRegex(html, r"\son[a-z]+\s*=", f"{pagina.name}: controlador on*=")
            for destino in re.findall(r'(?:src|href)="(https?://[^"]+)"', html):
                if destino.startswith(("https://fonts.googleapis.com", "https://fonts.gstatic.com")):
                    continue
                self.assertRegex(html, r'<a [^>]*href="' + re.escape(destino), f"{pagina.name}: recurso externo no permitido {destino}")

    def test_el_javascript_no_inyecta_estilos_ni_scripts(self):
        for js in list((ROOT / "frontend").glob("*.js")) + list((ROOT / "frontend" / "shared").glob("*.js")):
            texto = js.read_text(encoding="utf-8")
            for patron in (r"setAttribute\(['\"]style", r"cssText", r"\beval\(", r"new Function\(", r"document\.write\(", r"innerHTML[^;]*<script", r"<[a-z]+[^>]*\sstyle="):
                self.assertNotRegex(texto, patron, f"{js.name}: {patron}")


class CartaVacia(unittest.TestCase):
    def vacia(self):
        return {"categories": [{"id": "a", "title": "A", "items": []}]}

    def test_una_carta_sin_productos_es_un_fallo_de_la_fuente(self):
        with mock.patch.object(menu, "fetch_legacy_menu", return_value=menu.project_public(self.vacia())):
            with self.assertRaises(menu.MenuUpstreamError):
                menu.fetch_public_menu("http://x")

    def test_catalogo_de_plataforma_vacio_no_se_publica(self):
        with mock.patch.dict("os.environ", {"MENU_SOURCE": "platform"}), mock.patch.object(menu, "fetch_platform_menu", return_value=menu.project_public(self.vacia())):
            with self.assertRaises(menu.MenuUpstreamError):
                menu.fetch_public_menu()

    def test_el_menu_secundario_puede_estar_vacio(self):
        with mock.patch.object(menu, "fetch_legacy_menu", return_value=menu.project_public(self.vacia())):
            self.assertEqual(menu.fetch_public_menu("http://x", permitir_vacio=True)["categories"][0]["items"], [])

    def test_con_una_carta_vacia_la_api_responde_502_y_no_200(self):
        with mock.patch.object(server, "fetch_public_menu", side_effect=menu.MenuUpstreamError("vacia")):
            with Servidor() as s:
                estado, h, cuerpo = s.pedir("GET", "/api/menu")
                self.assertEqual(estado, 502)
                self.assertIn("content-security-policy", h)
                self.assertNotIn("categories", json.loads(cuerpo))

    def test_el_cliente_no_reemplaza_la_carta_visible_por_una_vacia(self):
        js = (ROOT / "frontend" / "carta.js").read_text(encoding="utf-8")
        self.assertRegex(js, r"if \(!menu\.length\) throw")
        self.assertLess(js.index("if (!menu.length) throw"), js.index("innerHTML = renderNav"))

    def test_el_cliente_no_borra_interludio_si_la_fuente_llega_vacia(self):
        js = (ROOT / "frontend" / "interludio.js").read_text(encoding="utf-8")
        self.assertIn("if (!menu.length && visibles) throw", js)
        self.assertLess(js.index("if (!menu.length && visibles) throw"), js.index("innerHTML = renderInterludioNav"))


if __name__ == "__main__":
    unittest.main()
