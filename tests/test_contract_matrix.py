"""Matriz de contrato (E): landing fija el OpenAPI publicado por platform y valida fixtures.

El contrato canonico vive en fadwa-platform. `contracts/platform-public-api.json` es una copia
fijada (solo lectura, ver contracts/README.md). Si platform cambia el contrato, este archivo se
regenera a proposito y estas pruebas dicen que rompe en el borde.
Validador minimo en stdlib (type, required, properties, additionalProperties, items, enum, min/max).
"""
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = json.loads((ROOT / "contracts" / "platform-public-api.json").read_text(encoding="utf-8"))
PROHIBIDOS = ("cost", "stock", "receta", "email", "margen", "proveedor", "kardex", "phone", "telefono")


def resolve(schema):
    while "$ref" in schema:
        node = SPEC
        for part in schema["$ref"].lstrip("#/").split("/"):
            node = node[part]
        schema = node
    return schema


def check(value, schema, path="$"):
    schema = resolve(schema)
    kind = schema.get("type")
    errors = []
    if kind == "object":
        if not isinstance(value, dict):
            return [f"{path}: se esperaba objeto"]
        props = schema.get("properties", {})
        errors += [f"{path}.{k}: falta" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            errors += [f"{path}.{k}: campo fuera del contrato" for k in value if k not in props]
        for k, v in value.items():
            if k in props:
                errors += check(v, props[k], f"{path}.{k}")
    elif kind == "array":
        if not isinstance(value, list):
            return [f"{path}: se esperaba lista"]
        for i, item in enumerate(value):
            errors += check(item, schema.get("items", {}), f"{path}[{i}]")
    elif kind == "integer":
        if isinstance(value, bool) or not isinstance(value, int):
            return [f"{path}: se esperaba entero"]
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"{path}: bajo el minimo")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"{path}: sobre el maximo")
    elif kind == "string":
        if not isinstance(value, str):
            return [f"{path}: se esperaba texto"]
    elif kind == "boolean":
        if not isinstance(value, bool):
            return [f"{path}: se esperaba booleano"]
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: valor fuera de enum")
    return errors


def schema(name):
    return SPEC["components"]["schemas"][name]


CATALOG = {
    "sucursalId": "CENTRO", "catalogRevision": 2,
    "categories": [{"id": "barra", "title": "Barra", "items": [
        {"id": "espresso", "title": "Espresso", "price": 2800, "currency": "CLP",
         "revision": 2, "categoryId": "barra", "active": True}]}],
}
AVAILABILITY = {"sucursalId": "CENTRO", "catalogRevision": 2,
                "items": [{"id": "espresso", "status": "disponible"}, {"id": "otro", "status": "no_publicado"}]}
ACCEPTED = {"orderToken": "T" * 32, "status": "recibido", "total": 4400, "currency": "CLP", "catalogRevision": 2}
STATUS = {"status": "en_preparacion", "catalogRevision": 2, "createdAt": "2026-12-16T12:00:00+00:00",
          "items": [{"id": "espresso", "title": "Espresso", "quantity": 2}]}


class ContractMatrixTest(unittest.TestCase):
    def test_version_fijada(self):
        self.assertEqual(SPEC["info"]["version"], "0.3.0-orders")
        self.assertEqual(SPEC["x-pinned"]["version"], SPEC["info"]["version"])

    def test_rutas_que_consume_el_borde_existen(self):
        for path in ("/api/v1/public/catalog", "/api/v1/public/availability",
                     "/api/v1/public/orders", "/api/v1/public/orders/{token}"):
            self.assertIn(path, SPEC["paths"])
        self.assertIn("202", SPEC["paths"]["/api/v1/public/orders"]["post"]["responses"])
        self.assertIn("409", SPEC["paths"]["/api/v1/public/orders"]["post"]["responses"])
        self.assertIn("503", SPEC["paths"]["/api/v1/public/orders"]["post"]["responses"])

    def test_fixtures_cumplen_el_contrato(self):
        for name, fixture in (("Catalog", CATALOG), ("Availability", AVAILABILITY),
                              ("OrderAccepted", ACCEPTED), ("OrderStatus", STATUS)):
            self.assertEqual(check(fixture, schema(name)), [], name)

    def test_el_validador_detecta_fugas_y_cambios(self):
        con_costo = json.loads(json.dumps(CATALOG))
        con_costo["categories"][0]["items"][0]["cost"] = 400
        self.assertTrue(check(con_costo, schema("Catalog")))
        sin_revision = {k: v for k, v in ACCEPTED.items() if k != "catalogRevision"}
        self.assertTrue(check(sin_revision, schema("OrderAccepted")))
        self.assertTrue(check({"items": [{"id": "x", "quantity": 1}], "email": "a@b.cl"}, schema("OrderRequest")))

    def test_ningun_esquema_publico_declara_campos_sensibles(self):
        for name, node in SPEC["components"]["schemas"].items():
            blob = json.dumps(node).lower()
            for palabra in PROHIBIDOS:
                self.assertNotIn(palabra, blob, f"{name} declara {palabra}")

    def test_landing_consume_el_contrato_fijado(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        import menu
        projected = menu.project_public(CATALOG, source="platform-public-catalog")
        item = projected["categories"][0]["items"][0]
        self.assertEqual((item["id"], item["price"], item["revision"]), ("espresso", 2800, 2))
        self.assertNotIn("cost", json.dumps(projected))

    def test_el_pedido_del_borde_cumple_la_solicitud(self):
        self.assertEqual(check({"items": [{"id": "espresso", "quantity": 2}], "name": "Ana"}, schema("OrderRequest")), [])


if __name__ == "__main__":
    unittest.main()
