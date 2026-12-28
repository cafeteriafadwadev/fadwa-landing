"""Pedidos en el borde: reenvio sin estado, 503 sin inventar, apagado por defecto."""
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
    import sys
    sys.path.insert(0, str(ROOT / "backend"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "backend" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def serve(handler_cls):
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class FakePlatform(BaseHTTPRequestHandler):
    seen = []
    mode = "ok"

    def log_message(self, *a):
        return

    def _send(self, status, body):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        FakePlatform.seen.append((self.path, self.headers.get("Authorization"),
                                  self.headers.get("Idempotency-Key"), self.rfile.read(length)))
        if FakePlatform.mode == "down":
            self._send(503, {"detail": "interno secreto"})
        elif FakePlatform.mode == "mesa_ocupada":
            self._send(409, {"detail": {"codigo": "mesa_ocupada", "detalle": "SQL interno de la mesa"}})
        elif FakePlatform.mode == "bloqueada":
            self._send(429, {"detail": {"codigo": "mesa_bloqueada", "detalle": "detalle interno"}})
        elif FakePlatform.mode == "conflict":
            self._send(409, {"detail": {"codigo": "clave_reutilizada", "detalle": "SQL interno"}})
        elif FakePlatform.mode == "agotado_422":
            self._send(422, {"detail": {"codigo": "pedido_invalido", "detalle": "producto no disponible: sopa-del-dia"}})
        elif FakePlatform.mode == "celular_422_str":
            self._send(422, {"detail": "RF-050 celular chileno invalido"})
        elif FakePlatform.mode == "sql_422":
            self._send(422, {"detail": {"codigo": "pedido_invalido", "detalle": "SELECT * FROM productos traceback"}})
        else:
            self._send(202, {"orderToken": "T" * 32, "pickupCode": "K7QM2", "status": "recibido", "total": 4400,
                             "currency": "CLP", "catalogRevision": 1})

    SVG = b'<?xml version="1.0" encoding="UTF-8"?><svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"/>'

    def do_GET(self):
        FakePlatform.seen.append((self.path, self.headers.get("Authorization"), None, b""))
        if self.path.endswith("/pickup-qr"):
            if FakePlatform.mode == "down":
                return self._send(503, {"detail": "interno secreto"})
            if FakePlatform.mode == "sin_pedido":
                return self._send(404, {"detail": "no_encontrado"})
            self.send_response(200)
            self.send_header("Content-Type", "image/svg+xml")
            self.send_header("Content-Length", str(len(self.SVG)))
            self.end_headers()
            return self.wfile.write(self.SVG)
        self._send(200, {"status": "en_preparacion", "pickupCode": "K7QM2", "items": [], "catalogRevision": 1,
                         "createdAt": "2026-12-16T00:00:00+00:00"})


class OrdersTest(unittest.TestCase):
    def setUp(self):
        FakePlatform.seen, FakePlatform.mode = [], "ok"
        self.platform = serve(FakePlatform)
        self.addCleanup(self.platform.shutdown)
        env = {"ORDERS_ENABLED": "1", "PUBLIC_API_TOKEN": "tok-servicio-de-prueba",
               "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{self.platform.server_address[1]}"}
        patcher = mock.patch.dict(os.environ, env)
        patcher.start()
        self.addCleanup(patcher.stop)
        server = load("server")
        self.edge = serve(server.Handler)
        self.addCleanup(self.edge.shutdown)
        self.url = f"http://127.0.0.1:{self.edge.server_address[1]}"

    def post(self, body=b'{"items":[{"id":"espresso","quantity":2}]}', key="clave-estable-1"):
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Idempotency-Key"] = key
        request = urllib.request.Request(self.url + "/api/pedidos", data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(request, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_reenvia_con_credencial_de_servicio_y_clave(self):
        status, body = self.post()
        self.assertEqual(status, 202)
        self.assertEqual(body["orderToken"], "T" * 32)
        path, auth, key, raw = FakePlatform.seen[0]
        self.assertEqual(path, "/api/v1/public/orders")
        self.assertEqual(auth, "Bearer tok-servicio-de-prueba")
        self.assertEqual(key, "clave-estable-1")
        self.assertEqual(json.loads(raw)["items"][0]["quantity"], 2)

    def get(self, ruta):
        try:
            with urllib.request.urlopen(self.url + ruta, timeout=5) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_el_codigo_de_retiro_llega_al_cliente_en_el_pedido_y_en_el_seguimiento(self):
        status, body = self.post()
        self.assertEqual((status, body["pickupCode"]), (202, "K7QM2"))
        status, _, raw = self.get("/api/pedidos/" + "T" * 32)
        self.assertEqual((status, json.loads(raw)["pickupCode"]), (200, "K7QM2"))

    def test_qr_de_retiro_se_pide_a_platform_con_la_credencial_y_sale_como_svg_con_cabeceras(self):
        status, cabeceras, datos = self.get("/api/pedidos/" + "T" * 32 + "/qr")
        self.assertEqual(status, 200)
        self.assertEqual(cabeceras["Content-Type"], "image/svg+xml")
        self.assertEqual(cabeceras["Cache-Control"], "no-store")
        self.assertIn("Content-Security-Policy", cabeceras)          # el SVG también sale con las cabeceras de seguridad
        self.assertTrue(datos.startswith(b"<?xml"))
        self.assertEqual(FakePlatform.seen[-1][:2], ("/api/v1/public/orders/" + "T" * 32 + "/pickup-qr", "Bearer tok-servicio-de-prueba"))

    def test_qr_de_retiro_token_invalido_no_llega_a_platform(self):
        for malo in ("corto", "../x" * 12, "%2e%2e%2fadmin" + "A" * 20):
            self.assertEqual(self.get(f"/api/pedidos/{malo}/qr")[0], 404, malo)
        self.assertEqual([x for x in FakePlatform.seen if x[0].endswith("/pickup-qr")], [])

    def test_qr_de_retiro_platform_caida_503_y_pedido_desconocido_404_sin_detalle_interno(self):
        FakePlatform.mode = "down"
        status, _, raw = self.get("/api/pedidos/" + "T" * 32 + "/qr")
        self.assertEqual(status, 503)
        self.assertNotIn(b"secreto", raw)
        FakePlatform.mode = "sin_pedido"
        self.assertEqual(self.get("/api/pedidos/" + "T" * 32 + "/qr")[0], 404)

    def test_sin_clave_no_llega_a_platform(self):
        status, _ = self.post(key=None)
        self.assertEqual(status, 400)
        self.assertEqual(FakePlatform.seen, [])

    def test_platform_caida_da_503_sin_detalle_interno_ni_pedido_local(self):
        FakePlatform.mode = "down"
        status, body = self.post()
        self.assertEqual(status, 503)
        self.assertNotIn("orderToken", body)
        self.assertNotIn("secreto", json.dumps(body))

    def test_platform_inalcanzable_da_503(self):
        self.platform.shutdown()
        self.platform.server_close()
        status, body = self.post()
        self.assertEqual(status, 503)
        self.assertNotIn("orderToken", body)

    def test_409_no_filtra_detalle_interno(self):
        FakePlatform.mode = "conflict"
        status, body = self.post()
        self.assertEqual(status, 409)
        self.assertNotIn("SQL", json.dumps(body))

    def test_sin_token_de_servicio_no_inventa(self):
        with mock.patch.dict(os.environ, {"PUBLIC_API_TOKEN": ""}):
            status, _ = self.post()
        self.assertEqual(status, 503)
        self.assertEqual(FakePlatform.seen, [])

    def test_seguimiento_valida_forma_del_token(self):
        request = urllib.request.Request(self.url + "/api/pedidos/" + "A" * 32)
        with urllib.request.urlopen(request, timeout=5) as r:
            self.assertEqual(json.loads(r.read())["status"], "en_preparacion")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(self.url + "/api/pedidos/../admin", timeout=5)
        self.assertEqual(caught.exception.code, 404)

    def test_apagado_por_defecto(self):
        with mock.patch.dict(os.environ, {"ORDERS_ENABLED": "0"}):
            status, _ = self.post()
        self.assertEqual(status, 405)
        self.assertEqual(FakePlatform.seen, [])

    def test_limite_de_envios_por_ip(self):
        with mock.patch.dict(os.environ, {"ORDERS_RATE_MAX": "3"}):
            server = load("server")
            edge = serve(server.Handler)
            self.addCleanup(edge.shutdown)
            self.url = f"http://127.0.0.1:{edge.server_address[1]}"
            estados = [self.post(key=f"clave-estable-{i}")[0] for i in range(5)]
        self.assertEqual(estados, [202, 202, 202, 429, 429])
        self.assertEqual(len(FakePlatform.seen), 3)   # los rechazados por el limite nunca llegan a platform

    def test_codigos_del_qr_llegan_al_navegador_sin_detalle_interno(self):
        FakePlatform.mode = "mesa_ocupada"
        status, body = self.post()
        self.assertEqual((status, body["codigo"]), (409, "mesa_ocupada"))
        self.assertNotIn("detalle", json.dumps(body))
        FakePlatform.mode = "bloqueada"
        status, body = self.post()
        self.assertEqual((status, body["codigo"]), (429, "mesa_bloqueada"))


    def test_422_reenvia_detalle_saneado_y_filtra_internos(self):
        FakePlatform.mode = "agotado_422"
        status, body = self.post()
        self.assertEqual((status, body["codigo"], body.get("detalle")),
                         (422, "pedido_invalido", "producto no disponible: sopa-del-dia"))

        FakePlatform.mode = "celular_422_str"
        status, body = self.post(key="clave-estable-cel")
        self.assertEqual(status, 422)
        self.assertEqual(body.get("detalle"), "celular chileno invalido")
        self.assertNotIn("RF-050", body.get("detalle", ""))

        FakePlatform.mode = "sql_422"
        status, body = self.post(key="clave-estable-sql")
        self.assertEqual(status, 422)
        self.assertNotIn("detalle", body)


if __name__ == "__main__":
    unittest.main()
