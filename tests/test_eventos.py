"""Eventos en la landing: la pagina nueva, su JSON y la cuarta tarjeta del hub, con las cabeceras de seguridad intactas."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "tests"))
from test_seguridad import Servidor  # noqa: E402

FRONTEND = ROOT / "frontend"


class EventosPublicos(unittest.TestCase):
    def test_eventos_html_se_sirve_con_csp_estricta(self):
        with Servidor() as s:
            estado, h, datos = s.pedir("GET", "/eventos.html")
        self.assertEqual(estado, 200)
        self.assertIn("text/html", h["content-type"])
        csp = h["content-security-policy"]
        for regla in ("script-src 'self'", "img-src 'self' data:", "connect-src 'self'", "frame-ancestors 'none'"):
            self.assertIn(regla, csp)
        self.assertEqual(h["x-frame-options"], "DENY")
        html = datos.decode("utf-8")
        self.assertIn('href="carta.css"', html)
        self.assertIn('href="eventos.css"', html)
        self.assertIn('src="/eventos.js"', html)
        self.assertIn("Nuestros <em>eventos.</em>", html)
        self.assertIn("01 / FADWA", html)
        self.assertIn("Próximos encuentros", html)
        self.assertIn("02 / FADWA", html)
        self.assertIn("Así lo vivimos", html)
        self.assertIn("Pronto anunciaremos nuevos encuentros culturales.", html)
        self.assertIn("Nos encontramos alrededor de la mesa.", html)
        self.assertIn("Arturo Prat 430, local 14, Chillán", html)

    def test_eventos_json_y_recursos_propios(self):
        with Servidor() as s:
            estado, h, datos = s.pedir("GET", "/eventos.json")
            self.assertEqual(estado, 200)
            self.assertIn("application/json", h["content-type"])
            self.assertIn("script-src 'self'", h["content-security-policy"])
            for ruta, tipo in (("/eventos.css", "text/css"), ("/eventos.js", "javascript")):
                e2, h2, _ = s.pedir("GET", ruta)
                self.assertEqual(e2, 200, ruta)
                self.assertIn(tipo, h2["content-type"], ruta)
        cuerpo = json.loads(datos.decode("utf-8"))
        self.assertIsInstance(cuerpo["proximos"], list)
        self.assertGreaterEqual(len(cuerpo["pasados"]), 1)
        self.assertIn("Miradas que Pintan", [e["titulo"] for e in cuerpo["pasados"]])
        for evento in cuerpo["proximos"] + cuerpo["pasados"]:
            portada = evento.get("portada", "")
            self.assertTrue(portada.startswith("img/"), portada)
            self.assertTrue((FRONTEND / portada).is_file(), portada)
            self.assertTrue(evento["instagram"].startswith("https://www.instagram.com/fadwacafecultura"), evento["instagram"])
            with Servidor() as s:
                self.assertEqual(s.pedir("GET", "/" + portada)[0], 200, portada)

    def test_el_hub_suma_eventos_despues_de_instagram_sin_tocar_lo_demas(self):
        with Servidor() as s:
            estado, h, datos = s.pedir("GET", "/")
        self.assertEqual(estado, 200)
        self.assertIn("img-src 'self' data:", h["content-security-policy"])
        self.assertIn("frame-ancestors 'none'", h["content-security-policy"])
        html = datos.decode("utf-8")
        self.assertEqual(html.count('class="link"'), 4)
        pos_instagram = html.index("instagram.com/fadwacafecultura")
        pos_eventos = html.index('href="eventos.html"')
        pos_resena = html.index("Déjanos tu reseña")
        self.assertLess(pos_instagram, pos_eventos)
        self.assertLess(pos_eventos, pos_resena)
        self.assertIn('<span class="link-title">Eventos</span>', html)
        self.assertIn("Exposiciones, arte y cultura en Fadwa", html)
        tarjeta = html[html.rindex('<a class="link"', 0, pos_eventos):html.index("</a>", pos_eventos)]
        self.assertEqual(tarjeta.count('<i class="corner'), 4)
        self.assertIn('stroke="#EBD9AC"', tarjeta)
        css = (FRONTEND / "index.css").read_text(encoding="utf-8")
        self.assertIn(".link:nth-child(4){ animation-delay:.70s; }", css)

    def test_eventos_js_intenta_la_api_y_cae_al_json_estatico(self):
        js = (FRONTEND / "eventos.js").read_text(encoding="utf-8")
        self.assertIn("'/api/eventos'", js)
        self.assertIn("'/eventos.json'", js)
        self.assertNotIn("innerHTML", js)


if __name__ == "__main__":
    unittest.main()
