import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class SkeletonTest(unittest.TestCase):
    def test_tokens_son_los_observados_y_no_la_adenda(self):
        data = json.loads((ROOT / "design-system" / "tokens.json").read_text(encoding="utf-8"))
        self.assertEqual(data["hub"]["teal"], "#4FACAD")
        self.assertEqual(data["menu"]["teal"], "#307f80")
        blob = json.dumps(data)
        self.assertNotIn("#23463E", blob)
        self.assertNotIn("#C5A35D", blob)

    def test_health_no_declara_catalogo(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("health", ROOT / "backend" / "health.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        body = mod.health()
        self.assertEqual(body["catalog"], "not-owned")
        self.assertNotIn("price", body)


if __name__ == "__main__":
    unittest.main()
