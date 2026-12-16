"""Límite de envíos por IP (ADR-0020, capa C)."""
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
import ratelimit  # noqa: E402


class RateLimitTest(unittest.TestCase):
    def test_ventana_deslizante(self):
        t = [0.0]
        v = ratelimit.Ventana(3, 60, reloj=lambda: t[0])
        self.assertEqual([v.permitir("ip") for _ in range(4)], [True, True, True, False])
        self.assertTrue(v.permitir("otra"))        # cada IP tiene su propia ventana
        t[0] = 61.0
        self.assertTrue(v.permitir("ip"))          # pasada la ventana vuelve a permitir

    def test_acota_la_memoria(self):
        t = [0.0]
        v = ratelimit.Ventana(1, 60, reloj=lambda: t[0])
        for i in range(10050):
            v.permitir(f"ip{i}")
        t[0] = 120.0
        v.permitir("nueva")
        self.assertLess(len(v._eventos), 100)

    def test_ip_ignora_xff_sin_proxy_de_confianza_y_lo_usa_con_el(self):
        with mock.patch.dict(os.environ, {"RAILWAY_ENVIRONMENT": "", "CONFIAR_PROXY": ""}):
            self.assertEqual(ratelimit.ip_cliente("10.0.0.5", "1.2.3.4"), "10.0.0.5")   # falsificable: no se cree
        with mock.patch.dict(os.environ, {"CONFIAR_PROXY": "1"}):
            self.assertEqual(ratelimit.ip_cliente("10.0.0.5", "9.9.9.9, 1.2.3.4"), "1.2.3.4")
            self.assertEqual(ratelimit.ip_cliente("10.0.0.5", None), "10.0.0.5")

    def test_maximo_desde_entorno_con_respaldo(self):
        with mock.patch.dict(os.environ, {"ORDERS_RATE_MAX": "abc"}):
            self.assertEqual(ratelimit.desde_entorno().maximo, 10)
        with mock.patch.dict(os.environ, {"ORDERS_RATE_MAX": "4"}):
            self.assertEqual(ratelimit.desde_entorno().maximo, 4)


if __name__ == "__main__":
    unittest.main()
