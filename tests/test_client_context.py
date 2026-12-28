"""Pruebas de contexto de cliente (IP/geo Cloudflare + HMAC), rate limit de menu, Origin Lockdown y Turnstile."""
import hashlib
import hmac
import http.client
import io
import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import client_context  # noqa: E402
import menu  # noqa: E402
import orders  # noqa: E402
import ratelimit  # noqa: E402
import seguridad  # noqa: E402
import server  # noqa: E402


class _FakePlatform(BaseHTTPRequestHandler):
    seen = []
    mode = "ok"

    def log_message(self, *a):
        return

    def _send(self, status, body, ctype="application/json"):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _record(self, raw_body=b""):
        _FakePlatform.seen.append({
            "method": self.command,
            "path": self.path,
            "headers": {k.lower(): v for k, v in self.headers.items()},
            "body": raw_body,
        })

    def do_GET(self):
        self._record()
        if self.path == "/api/v1/public/catalog":
            return self._send(200, {"categories": [{"id": "c1", "title": "Café", "items": [{"id": "i1", "title": "Espresso", "price": 2000}]}]})
        if self.path.endswith("/pickup-qr"):
            return self._send(200, b'<svg xmlns="http://www.w3.org/2000/svg"></svg>', "image/svg+xml")
        return self._send(200, {"status": "recibido", "pickupCode": "AB123"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        self._record(raw)
        if _FakePlatform.mode == "ip_bloqueada":
            return self._send(403, {"detail": {"codigo": "ip_bloqueada", "detalle": "bloqueo temporal"}})
        if _FakePlatform.mode == "pin_bloqueado_ip":
            return self._send(429, {"detail": {"codigo": "pin_bloqueado_ip", "detalle": "muchos intentos"}})
        if _FakePlatform.mode == "mesa_inactiva":
            return self._send(422, {"detail": {"codigo": "mesa_inactiva", "detalle": "mesa deshabilitada"}})
        if _FakePlatform.mode == "monto_excedido":
            return self._send(422, {"detail": {"codigo": "monto_excedido", "detalle": "supera tope"}})
        return self._send(202, {"orderToken": "T" * 32, "pickupCode": "K7QM2", "status": "recibido", "total": 2000})


class _LiveServer:
    def __enter__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.port = self.httpd.server_address[1]
        return self

    def __exit__(self, *a):
        self.httpd.shutdown()
        self.httpd.server_close()

    def req(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.request(method, path, body=body, headers=headers or {})
        resp = conn.getresponse()
        data = resp.read()
        hdrs = {k.lower(): v for k, v in resp.getheaders()}
        conn.close()
        return resp.status, hdrs, data


class ClientContextUnitTest(unittest.TestCase):
    def test_extraer_ip_orden_cf_xff_host(self):
        self.assertEqual(
            client_context.extraer_ip(
                {"CF-Connecting-IP": "190.10.20.30", "X-Forwarded-For": "1.1.1.1, 2.2.2.2"},
                "10.0.0.1",
            ),
            "190.10.20.30",
        )
        self.assertEqual(
            client_context.extraer_ip({"X-Forwarded-For": "1.1.1.1, 2.2.2.2"}, "10.0.0.1"),
            "2.2.2.2",
        )
        self.assertEqual(client_context.extraer_ip({}, "10.0.0.1"), "10.0.0.1")

    def test_extraer_geo_sanitiza_y_acota(self):
        ctx = client_context.extraer(
            {
                "CF-Connecting-IP": " 190.1.2.3\r\n ",
                "CF-IPCountry": " cl ",
                "CF-Region": "Ñuble\n" + "x" * 100,
                "CF-IPCity": " Chillán\t ",
            },
            "127.0.0.1",
        )
        self.assertEqual(ctx.ip, "190.1.2.3")
        self.assertEqual(ctx.country, "CL")
        self.assertEqual(len(ctx.region), 80)
        self.assertNotIn("\n", ctx.region)
        self.assertEqual(ctx.city, "Chillán")

        ctx_bad = client_context.extraer({"CF-IPCountry": "CHILE"}, "127.0.0.1")
        self.assertEqual(ctx_bad.country, "")

    def test_firma_hmac_exacta_y_edge_opcional(self):
        ctx = client_context.ContextoCliente(ip="190.5.6.7", country="CL", region="Ñuble", city="Chillán")
        token = "secreto-compartido-123"
        ahora = 1766920000
        with mock.patch.dict(os.environ, {"PUBLIC_API_TOKEN": token, "EDGE_SHARED_SECRET": "edge-xyz"}):
            hdrs = client_context.cabeceras_firmadas(ctx, ahora=ahora)
        expected = hmac.new(
            token.encode("utf-8"),
            f"{ahora}|190.5.6.7|CL|Ñuble|Chillán".encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        self.assertEqual(hdrs["X-Fadwa-Client-IP"], "190.5.6.7")
        self.assertEqual(hdrs["X-Fadwa-Client-Country"], "CL")
        self.assertEqual(hdrs["X-Fadwa-Client-Region"], "Ñuble")
        self.assertEqual(hdrs["X-Fadwa-Client-City"], "Chillán")
        self.assertEqual(hdrs["X-Fadwa-Client-Ts"], str(ahora))
        self.assertEqual(hdrs["X-Fadwa-Client-Sig"], expected)
        self.assertEqual(hdrs["X-Fadwa-Edge"], "edge-xyz")

    def test_ratelimit_ip_cliente_usa_cf_connecting_ip(self):
        with mock.patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "", "CONFIAR_PROXY": ""}):
            self.assertEqual(ratelimit.ip_cliente("10.0.0.1", "1.2.3.4", "190.8.8.8"), "190.8.8.8")


class SecurityHardeningIntegrationTest(unittest.TestCase):
    def setUp(self):
        _FakePlatform.seen = []
        _FakePlatform.mode = "ok"
        self.platform = ThreadingHTTPServer(("127.0.0.1", 0), _FakePlatform)
        threading.Thread(target=self.platform.serve_forever, daemon=True).start()
        self.addCleanup(self.platform.shutdown)
        self.addCleanup(self.platform.server_close)
        self.base_env = {
            "ORDERS_ENABLED": "1",
            "MENU_SOURCE": "platform",
            "PUBLIC_API_TOKEN": "tok-prueba-hmac-123",
            "PLATFORM_PUBLIC_URL": f"http://127.0.0.1:{self.platform.server_address[1]}",
            "EDGE_SHARED_SECRET": "",
            "TURNSTILE_SITE_KEY": "",
            "TURNSTILE_SECRET_KEY": "",
        }
        self.env_patch = mock.patch.dict(os.environ, self.base_env)
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        self.orig_lim_ped = server.LIMITE_PEDIDOS
        self.orig_lim_menu = server.LIMITE_MENU
        server.LIMITE_PEDIDOS = ratelimit.Ventana(10, 60.0)
        server.LIMITE_MENU = ratelimit.Ventana(60, 60.0)
        self.addCleanup(self._restore_limits)

    def _restore_limits(self):
        server.LIMITE_PEDIDOS = self.orig_lim_ped
        server.LIMITE_MENU = self.orig_lim_menu

    def test_reenvia_cabeceras_hmac_en_pedidos_consulta_qr_y_menu(self):
        cf = {
            "CF-Connecting-IP": "190.44.55.66",
            "CF-IPCountry": "CL",
            "CF-Region": "Nuble",
            "CF-IPCity": "Chillan",
        }
        with _LiveServer() as s:
            st, _, _ = s.req("GET", "/api/menu", headers=cf)
            self.assertEqual(st, 200)
            st, _, _ = s.req(
                "POST",
                "/api/pedidos",
                headers={**cf, "Content-Type": "application/json", "Idempotency-Key": "web-hmac-test-0001"},
                body=json.dumps({"items": [{"id": "i1", "quantity": 1}], "name": "Ana"}).encode("utf-8"),
            )
            self.assertEqual(st, 202)
            tok = "T" * 32
            self.assertEqual(s.req("GET", f"/api/pedidos/{tok}", headers=cf)[0], 200)
            self.assertEqual(s.req("GET", f"/api/pedidos/{tok}/qr", headers=cf)[0], 200)

        self.assertEqual(len(_FakePlatform.seen), 4)
        for req in _FakePlatform.seen:
            h = req["headers"]
            self.assertEqual(h.get("x-fadwa-client-ip"), "190.44.55.66", req["path"])
            self.assertEqual(h.get("x-fadwa-client-country"), "CL", req["path"])
            self.assertEqual(h.get("x-fadwa-client-region"), "Nuble", req["path"])
            self.assertEqual(h.get("x-fadwa-client-city"), "Chillan", req["path"])
            ts = h.get("x-fadwa-client-ts")
            expected = hmac.new(
                b"tok-prueba-hmac-123",
                f"{ts}|190.44.55.66|CL|Nuble|Chillan".encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            self.assertEqual(h.get("x-fadwa-client-sig"), expected, req["path"])

    def test_rate_limit_menu_responde_429_con_retry_after(self):
        server.LIMITE_MENU = ratelimit.Ventana(2, 60.0)
        with _LiveServer() as s:
            self.assertEqual(s.req("GET", "/api/menu", headers={"CF-Connecting-IP": "190.1.1.1"})[0], 200)
            self.assertEqual(s.req("GET", "/api/menu", headers={"CF-Connecting-IP": "190.1.1.1"})[0], 200)
            st, hdrs, body = s.req("GET", "/api/menu", headers={"CF-Connecting-IP": "190.1.1.1"})
            self.assertEqual(st, 429)
            self.assertIn("retry-after", hdrs)
            self.assertGreaterEqual(int(hdrs["retry-after"]), 1)
            self.assertEqual(json.loads(body)["codigo"], "limite_tasa")
            # Otra IP sigue pudiendo consultar
            self.assertEqual(s.req("GET", "/api/menu", headers={"CF-Connecting-IP": "190.1.1.2"})[0], 200)

    def test_origin_lockdown_exige_edge_en_api_pero_exime_health(self):
        with mock.patch.dict(os.environ, {"EDGE_SHARED_SECRET": "secreto-borde-999"}):
            with _LiveServer() as s:
                # /health siempre pasa sin cabecera
                self.assertEqual(s.req("GET", "/health")[0], 200)
                # /api/* sin cabecera -> 403
                st, _, body = s.req("GET", "/api/config")
                self.assertEqual(st, 403)
                self.assertEqual(json.loads(body)["codigo"], "origen_invalido")
                # /api/* con cabecera incorrecta -> 403
                self.assertEqual(s.req("GET", "/api/menu", headers={"X-Fadwa-Edge": "malo"})[0], 403)
                self.assertEqual(
                    s.req("POST", "/api/pedidos", headers={"X-Fadwa-Edge": "malo"}, body=b"{}")[0],
                    403,
                )
                # /api/* con cabecera correcta -> 200
                self.assertEqual(s.req("GET", "/api/config", headers={"X-Fadwa-Edge": "secreto-borde-999"})[0], 200)
                self.assertEqual(s.req("GET", "/api/menu", headers={"X-Fadwa-Edge": "secreto-borde-999"})[0], 200)
                # Y reenvia X-Fadwa-Edge a platform
                self.assertEqual(_FakePlatform.seen[-1]["headers"].get("x-fadwa-edge"), "secreto-borde-999")

    def test_turnstile_config_csp_y_verificacion(self):
        with _LiveServer() as s:
            # Apagado: config trae cadena vacia, CSP sin challenges.cloudflare.com, pedido pasa sin token
            st, hdrs, raw = s.req("GET", "/api/config")
            self.assertEqual(st, 200)
            self.assertEqual(json.loads(raw)["turnstileSiteKey"], "")
            self.assertNotIn("challenges.cloudflare.com", hdrs["content-security-policy"])

            st, _, _ = s.req(
                "POST",
                "/api/pedidos",
                headers={"Content-Type": "application/json", "Idempotency-Key": "web-no-ts-00001"},
                body=json.dumps({"items": [{"id": "i1", "quantity": 1}], "name": "Ana"}).encode("utf-8"),
            )
            self.assertEqual(st, 202)

        with mock.patch.dict(os.environ, {"TURNSTILE_SITE_KEY": "0xSITEKEY", "TURNSTILE_SECRET_KEY": "0xSECRET"}):
            with _LiveServer() as s:
                st, hdrs, raw = s.req("GET", "/api/config")
                self.assertEqual(st, 200)
                self.assertEqual(json.loads(raw)["turnstileSiteKey"], "0xSITEKEY")
                self.assertIn("https://challenges.cloudflare.com", hdrs["content-security-policy"])

                # Sin token -> 403 captcha_requerido
                st, _, raw = s.req(
                    "POST",
                    "/api/pedidos",
                    headers={"Content-Type": "application/json", "Idempotency-Key": "web-ts-missing-1"},
                    body=json.dumps({"items": [{"id": "i1", "quantity": 1}], "name": "Ana"}).encode("utf-8"),
                )
                self.assertEqual(st, 403)
                self.assertEqual(json.loads(raw)["codigo"], "captcha_requerido")

                real_urlopen = client_context.urllib.request.urlopen

                def _mock_siteverify(payload_bytes):
                    def _fake(req, *a, **kw):
                        url = req.full_url if hasattr(req, "full_url") else str(req)
                        if url == client_context.TURNSTILE_VERIFY_URL:
                            resp = mock.MagicMock()
                            resp.__enter__.return_value = resp
                            resp.read.return_value = payload_bytes
                            return resp
                        return real_urlopen(req, *a, **kw)
                    return _fake

                # Token rechazado por siteverify -> 403
                with mock.patch.object(client_context.urllib.request, "urlopen", side_effect=_mock_siteverify(b'{"success": false}')):
                    st, _, raw = s.req(
                        "POST",
                        "/api/pedidos",
                        headers={"Content-Type": "application/json", "Idempotency-Key": "web-ts-bad-0001"},
                        body=json.dumps({"items": [{"id": "i1", "quantity": 1}], "turnstileToken": "bad"}).encode("utf-8"),
                    )
                    self.assertEqual(st, 403)
                    self.assertEqual(json.loads(raw)["codigo"], "captcha_requerido")

                # Token valido -> 202 y turnstileToken se elimina antes de reenviar a platform
                _FakePlatform.seen.clear()
                with mock.patch.object(client_context.urllib.request, "urlopen", side_effect=_mock_siteverify(b'{"success": true}')):
                    st, _, _ = s.req(
                        "POST",
                        "/api/pedidos",
                        headers={
                            "Content-Type": "application/json",
                            "Idempotency-Key": "web-ts-ok-00001",
                            "CF-Connecting-IP": "190.77.88.99",
                        },
                        body=json.dumps({"items": [{"id": "i1", "quantity": 1}], "name": "Ana", "turnstileToken": "valid-tok"}).encode("utf-8"),
                    )
                    self.assertEqual(st, 202)
                self.assertEqual(len(_FakePlatform.seen), 1)
                forwarded = json.loads(_FakePlatform.seen[0]["body"].decode("utf-8"))
                self.assertNotIn("turnstileToken", forwarded)
                self.assertEqual(forwarded["name"], "Ana")

    def test_reenvia_codigos_antiabuso_de_platform(self):
        with _LiveServer() as s:
            for mode, expected_status in (
                ("ip_bloqueada", 403),
                ("pin_bloqueado_ip", 429),
                ("mesa_inactiva", 422),
                ("monto_excedido", 422),
            ):
                _FakePlatform.mode = mode
                st, _, raw = s.req(
                    "POST",
                    "/api/pedidos",
                    headers={"Content-Type": "application/json", "Idempotency-Key": f"web-anti-{mode}"},
                    body=json.dumps({"items": [{"id": "i1", "quantity": 1}]}).encode("utf-8"),
                )
                self.assertEqual(st, expected_status, mode)
                self.assertEqual(json.loads(raw)["codigo"], mode, mode)


if __name__ == "__main__":
    unittest.main()
