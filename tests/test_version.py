"""La version vive en `VERSION`; /health la expone y el README y el CHANGELOG la muestran."""
import re
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "backend"))
V = (RAIZ / "VERSION").read_text(encoding="utf-8").strip()


class VersionTest(unittest.TestCase):
    def test_es_semver(self):
        self.assertRegex(V, r"^\d+\.\d+\.\d+$")

    def test_health_la_expone_sin_datos_de_negocio(self):
        from health import health
        h = health()
        self.assertEqual(h["version"], V)
        self.assertEqual(set(h), {"status", "service", "version", "catalog"})

    def test_readme_y_changelog_coinciden(self):
        self.assertIn(f"`{V}`", (RAIZ / "README.md").read_text(encoding="utf-8"))
        self.assertRegex((RAIZ / "CHANGELOG.md").read_text(encoding="utf-8"), rf"(?m)^## \[{re.escape(V)}\] - \d{{4}}-\d{{2}}-\d{{2}}$")


if __name__ == "__main__":
    unittest.main()
