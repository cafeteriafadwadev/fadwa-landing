"""Matriz de contrato (E): landing fija el OpenAPI publicado por platform y valida fixtures REALES.

El contrato canonico vive en fadwa-platform. `contracts/platform-public-api.json` es una copia
fijada (solo lectura, ver contracts/README.md). Si platform cambia el contrato, este archivo se
regenera a proposito y estas pruebas dicen que rompe en el borde.
Los fixtures los captura scripts/regenerar_contrato_landing.py de platform (respuestas HTTP reales).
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


FIXTURES = ROOT / "contracts" / "fixtures"


def fixture(name):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


CATALOG = fixture("catalog")["body"]
AVAILABILITY = fixture("availability")["body"]
ACCEPTED = fixture("order_202")["body"]
STATUS = fixture("order_status")["body"]


class ContractMatrixTest(unittest.TestCase):
    def test_version_fijada(self):
        self.assertEqual(SPEC["info"]["version"], "0.6.0")
        propiedades = SPEC["components"]["schemas"]["OrderRequest"]["properties"]
        self.assertNotIn("mesaId", propiedades)  # ADR-0020: la mesa no viaja como id en claro
        self.assertIn("mesaToken", propiedades)
        self.assertIn("mesaPin", propiedades)
        self.assertEqual(SPEC["x-pinned"]["version"], SPEC["info"]["version"])
        self.assertTrue(SPEC["x-pinned"]["platformCommit"])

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

    def test_fixtures_son_reales_y_traen_los_codigos_esperados(self):
        esperados = {"catalog": 200, "catalog_304": 304, "categories": 200, "availability": 200, "catalog_401": 401,
                     "order_202": 202, "order_409": 409, "order_422": 422, "order_422_pii": 422,
                     "order_status": 200, "order_404": 404, "order_202_mesa": 202, "order_409_mesa_ocupada": 409,
                     "order_422_qr_invalido": 422, "order_422_pin_incorrecto": 422, "order_429_mesa_bloqueada": 429,
                     "order_422_mesa_en_claro": 422}
        for nombre, status in esperados.items():
            captura = fixture(nombre)
            self.assertEqual(captura["status"], status, nombre)
            self.assertIn("respuesta HTTP real", captura["origen"], nombre)

    def test_fixtures_publicos_no_traen_campos_sensibles(self):
        for nombre in ("catalog", "categories", "availability", "order_202", "order_202_mesa", "order_status"):
            blob = json.dumps(fixture(nombre)["body"]).lower()
            for palabra in PROHIBIDOS:
                self.assertNotIn(palabra, blob, f"{nombre} trae {palabra}")

    def test_catalogo_real_solo_muestra_lo_publicado(self):
        ids = {i["id"] for c in CATALOG["categories"] for i in c["items"]}
        self.assertNotIn("nuevo", ids)  # operativo en platform pero sin publicar
        self.assertEqual(CATALOG["catalogRevision"], 1)
        estados = {i["id"]: i["status"] for i in AVAILABILITY["items"]}
        self.assertEqual(estados["nuevo"], "no_publicado")
        self.assertEqual(estados["agotado"], "agotado")

    def test_errores_reales_de_platform_se_traducen_sin_filtrar_detalle(self):
        import sys
        sys.path.insert(0, str(ROOT / "backend"))
        import io
        import urllib.error
        from unittest import mock
        import orders

        def http_error(nombre):
            captura = fixture(nombre)
            raw = json.dumps(captura["body"]).encode()
            return urllib.error.HTTPError("u", captura["status"], "x", {}, io.BytesIO(raw))

        with mock.patch.dict("os.environ", {"PUBLIC_API_TOKEN": "t" * 20}):
            codigos = {"order_409_mesa_ocupada": "mesa_ocupada", "order_422_qr_invalido": "qr_invalido",
                       "order_422_pin_incorrecto": "pin_incorrecto", "order_429_mesa_bloqueada": "mesa_bloqueada",
                       "order_409": "clave_reutilizada", "order_422": "pedido_invalido"}
            for nombre, status in (("order_409", 409), ("order_422", 422), ("order_422_pii", 422), ("order_404", 404),
                                   ("order_409_mesa_ocupada", 409), ("order_422_qr_invalido", 422),
                                   ("order_422_pin_incorrecto", 422), ("order_429_mesa_bloqueada", 429)):
                with mock.patch("urllib.request.urlopen", side_effect=http_error(nombre)):
                    got, body = orders.create_order(b'{"items": []}', "clave-estable-1")
                if nombre in codigos:
                    self.assertEqual(body["codigo"], codigos[nombre], nombre)
                self.assertEqual(got, status, nombre)
                self.assertNotIn("la clave ya fue usada", json.dumps(body))
                if nombre == "order_422":
                    self.assertEqual(body.get("detalle"), "producto no disponible: agotado")
                else:
                    self.assertNotIn("producto no disponible", json.dumps(body))
                self.assertNotIn("La mesa ya tiene una cuenta", json.dumps(body))   # el detalle interno no sale al navegador
                self.assertNotIn("PIN incorrecto", json.dumps(body))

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
        items = {i["id"]: i for c in projected["categories"] for i in c["items"]}
        self.assertEqual((items["espresso"]["price"], items["espresso"]["revision"]), (2200, 1))
        self.assertNotIn("cost", json.dumps(projected))

    def test_el_pedido_del_borde_cumple_la_solicitud(self):
        self.assertEqual(check({"items": [{"id": "espresso", "quantity": 2}], "name": "Ana"}, schema("OrderRequest")), [])


if __name__ == "__main__":
    unittest.main()
