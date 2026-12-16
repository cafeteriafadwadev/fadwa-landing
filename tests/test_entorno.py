"""Cargador del .env universal en landing (misma logica que platform) y su cableado."""
import importlib.util
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "backend" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


entorno = load("entorno")


class EntornoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.raiz = Path(self.tmp.name)
        (self.raiz / "fadwa-landing" / "backend").mkdir(parents=True)
        self.codigo = self.raiz / "fadwa-landing" / "backend"

    def test_lee_el_env_universal_de_la_raiz(self):
        (self.raiz / ".env").write_text("PUBLIC_API_TOKEN=tok\nBACKEND_URL=http://127.0.0.1:8000\n", encoding="utf-8")
        destino = {}
        entorno.cargar(self.codigo, entorno=destino)
        self.assertEqual(destino, {"PUBLIC_API_TOKEN": "tok", "BACKEND_URL": "http://127.0.0.1:8000"})

    def test_prioridad_y_no_pisa_el_proceso(self):
        (self.raiz / ".env").write_text("A=universal\nB=universal\nC=universal\n", encoding="utf-8")
        (self.raiz / "fadwa-landing" / ".env").write_text("B=repo\nC=repo\n", encoding="utf-8")
        destino = {"C": "proceso"}
        entorno.cargar(self.codigo, entorno=destino)
        self.assertEqual(destino, {"A": "universal", "B": "repo", "C": "proceso"})

    def test_apagado_en_despliegue(self):
        (self.raiz / ".env").write_text("A=1\n", encoding="utf-8")
        for marca in ({"RAILWAY_ENVIRONMENT": "production"}, {"CI": "true"}, {"FADWA_SIN_ENV": "1"}):
            destino = dict(marca)
            self.assertEqual(entorno.cargar(self.codigo, entorno=destino), [])

    def test_las_dos_copias_del_cargador_son_identicas_salvo_la_nota(self):
        platform = ROOT.parent / "fadwa-platform" / "servicio" / "entorno.py"
        if not platform.is_file():
            self.skipTest("fadwa-platform no esta junto a este repo")
        def cuerpo(p):
            return [l for l in p.read_text(encoding="utf-8").splitlines() if "duplicada en" not in l and "(mismo contenido)" not in l]
        self.assertEqual(cuerpo(platform), cuerpo(ROOT / "backend" / "entorno.py"))

    def test_url_de_platform_cae_en_backend_url_del_env_universal(self):
        orders, menu = load("orders"), load("menu")
        with mock.patch.dict(os.environ, {"BACKEND_URL": "http://127.0.0.1:8123", "PLATFORM_PUBLIC_URL": ""}):
            self.assertEqual(orders._base(), "http://127.0.0.1:8123")
            self.assertEqual(menu.platform_catalog_url(), "http://127.0.0.1:8123/api/v1/public/catalog")
        with mock.patch.dict(os.environ, {"BACKEND_URL": "http://x", "PLATFORM_PUBLIC_URL": "http://127.0.0.1:9"}):
            self.assertEqual(orders._base(), "http://127.0.0.1:9")


if __name__ == "__main__":
    unittest.main()
