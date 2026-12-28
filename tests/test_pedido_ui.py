"""UI de pedido: apagada por defecto, logica pura probada con node, sin persistencia local."""
import json
import os
import re
import shutil
import subprocess
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
FRONT = ROOT / "frontend"


def load_server():
    import importlib.util
    import sys
    sys.path.insert(0, str(ROOT / "backend"))
    spec = importlib.util.spec_from_file_location("server", ROOT / "backend" / "server.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ConfigTest(unittest.TestCase):
    def config(self, **env):
        base = {"ORDERS_ENABLED": "", "MENU_SOURCE": "", "TURNSTILE_SITE_KEY": ""}
        with mock.patch.dict(os.environ, {**base, **env}):
            server = ThreadingHTTPServer(("127.0.0.1", 0), load_server().Handler)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{server.server_address[1]}/api/config", timeout=5) as r:
                    return json.loads(r.read())
            finally:
                server.shutdown()
                server.server_close()

    def test_apagado_por_defecto(self):
        self.assertEqual(self.config(), {"ordersEnabled": False, "turnstileSiteKey": ""})

    def test_orders_sin_platform_no_activa_ui(self):
        # Los ids de la carta legacy no existen en platform: no se puede pedir con ellos.
        self.assertEqual(self.config(ORDERS_ENABLED="1", MENU_SOURCE="legacy"), {"ordersEnabled": False, "turnstileSiteKey": ""})

    def test_solo_con_ambos_flags(self):
        self.assertEqual(self.config(ORDERS_ENABLED="1", MENU_SOURCE="platform"), {"ordersEnabled": True, "turnstileSiteKey": ""})
        self.assertEqual(self.config(ORDERS_ENABLED="0", MENU_SOURCE="platform"), {"ordersEnabled": False, "turnstileSiteKey": ""})


class MarkupTest(unittest.TestCase):
    def test_panel_oculto_y_sin_script_inline(self):
        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<aside id="pedido-panel"[^>]*\bhidden\b')
        self.assertNotRegex(html, r"<script(?![^>]*\bsrc=)[^>]*>")

    def test_carta_estatica_no_trae_botones_de_pedido(self):
        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        self.assertNotIn("add-item", html)

    def test_sin_persistencia_local_ni_montos_en_el_navegador(self):
        codigo = (FRONT / "pedido.js").read_text(encoding="utf-8") + (FRONT / "shared" / "pedido-logic.js").read_text(encoding="utf-8")
        for prohibido in ("localStorage", "sessionStorage", "indexedDB", "document.cookie"):
            self.assertNotIn(prohibido, codigo)
        # El navegador no suma precios: no hay price/precio en la logica del carrito.
        self.assertNotRegex(codigo, r"\.price\b|precio")

    def test_boton_solo_si_orderable(self):
        render = (FRONT / "shared" / "render.js").read_text(encoding="utf-8")
        self.assertIn("orderable && item.id", render)


@unittest.skipUnless(shutil.which("node"), "node no disponible")
class LogicTest(unittest.TestCase):
    def run_js(self, code):
        url = (FRONT / "shared" / "pedido-logic.js").as_uri()
        script = f"import * as L from '{url}'; {code}"
        out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_carrito_limites_y_cuerpo(self):
        r = self.run_js("""
          const c = new Map();
          for (let i = 0; i < 25; i++) L.agregar(c, 'a');
          L.agregar(c, 'b'); L.quitar(c, 'b'); L.agregar(c, 'a2');
          console.log(JSON.stringify({a: c.get('a'), tiene_b: c.has('b'), total: L.cantidadTotal(c),
            cuerpo: L.armarCuerpo(c, '  Ana\\u0007  ')}));""")
        self.assertEqual(r["a"], 20)
        self.assertFalse(r["tiene_b"])
        self.assertEqual(r["total"], 21)
        self.assertEqual(r["cuerpo"], {"items": [{"id": "a", "quantity": 20}, {"id": "a2", "quantity": 1}], "name": "Ana"})

    def test_clave_se_reutiliza_solo_con_el_mismo_cuerpo(self):
        r = self.run_js("""
          let n = 0; const gen = () => 'k' + (++n); const e = {firma: null, clave: null};
          const c1 = {items: [{id: 'a', quantity: 1}]};
          const a = L.claveParaCuerpo(e, c1, gen), b = L.claveParaCuerpo(e, c1, gen);
          const c = L.claveParaCuerpo(e, {items: [{id: 'a', quantity: 2}]}, gen);
          console.log(JSON.stringify({a, b, c}));""")
        self.assertEqual((r["a"], r["b"], r["c"]), ("k1", "k1", "k2"))

    def test_respuestas_202_409_422_503(self):
        r = self.run_js("""
          console.log(JSON.stringify([
            L.interpretar(202, {orderToken: 'T'.repeat(32), total: 4400}),
            L.interpretar(409, {}), L.interpretar(422, {}), L.interpretar(503, {error: 'x'}), L.interpretar(0, null)]));""")
        self.assertEqual(r[0]["tipo"], "ok")
        self.assertEqual(r[0]["total"], 4400)
        self.assertIsNone(r[0]["pickupCode"])                                   # sin código en la respuesta (plataforma antigua): no se inventa
        self.assertTrue(r[1]["renovarClave"])
        self.assertTrue(r[2]["refrescarCarta"])
        for caido in (r[3], r[4]):
            self.assertEqual(caido["tipo"], "no_disponible")
            self.assertIn("no se guardó nada", caido["mensaje"])
            self.assertNotIn("renovarClave", caido)  # el reintento reutiliza la clave: no duplica

    def test_codigo_de_retiro_se_toma_de_la_respuesta(self):
        r = self.run_js("""
          console.log(JSON.stringify([L.interpretar(202, {orderToken: 'T'.repeat(32), total: 1, pickupCode: 'K7QM2'}).pickupCode,
                                      L.interpretar(202, {orderToken: 'T'.repeat(32), total: 1, pickupCode: 12345}).pickupCode]));""")
        self.assertEqual(r, ["K7QM2", None])

    def test_la_confirmacion_muestra_codigo_corto_y_qr_no_el_token(self):
        js = (FRONT / "pedido.js").read_text(encoding="utf-8")
        self.assertIn("pedido-codigo", js)
        self.assertIn("/qr", js)
        self.assertNotIn("<code>${escape(token)}</code>", js)                   # el token largo ya no se le pide guardar a la persona
        self.assertIn("Tu código de retiro", js)
        css = (FRONT / "carta.css").read_text(encoding="utf-8")
        self.assertIn(".retiro-codigo", css)
        self.assertNotRegex(js, r"style\s*=")                                    # nada en línea: la CSP no puede bloquearlo

    def test_token_en_hash(self):
        r = self.run_js("""
          console.log(JSON.stringify([L.tokenDeHash('#pedido=' + 'A'.repeat(32)), L.tokenDeHash('#pedido=../x'), L.tokenDeHash('')]));""")
        self.assertEqual(r, ["A" * 32, None, None])

    def test_qr_firmado_desde_query_y_cuerpo(self):
        tok = "A" * 22 + "." + "b" * 27
        r = self.run_js(f"""
          const c = new Map([['espresso', 1]]);
          console.log(JSON.stringify({{
            ok: L.qrDeQuery('?m={tok}&x=1'),
            mesa_en_claro: L.qrDeQuery('?mesa=M1'),
            mala: L.qrDeQuery('?m=../x'),
            cuerpo: L.armarCuerpo(c, '', {{ token: '{tok}', pin: '0420' }}),
            sin: L.armarCuerpo(c, ''),
            pin: [L.pinValido('1234'), L.pinValido('12a4'), L.pinValido('123'), L.pinValido('')],
          }}));""")
        self.assertEqual(r["ok"], tok)
        self.assertIsNone(r["mesa_en_claro"])  # ?mesa=M1 ya no sirve: sin token no hay mesa
        self.assertIsNone(r["mala"])
        self.assertEqual(r["cuerpo"], {"items": [{"id": "espresso", "quantity": 1}], "mesaToken": tok, "mesaPin": "0420"})
        self.assertNotIn("mesaId", r["cuerpo"])
        self.assertEqual(r["sin"], {"items": [{"id": "espresso", "quantity": 1}]})
        self.assertEqual(r["pin"], [True, False, False, False])

    def test_mensajes_por_codigo_del_qr(self):
        r = self.run_js("""
          const q = (s, codigo) => L.interpretar(s, { codigo });
          console.log(JSON.stringify({
            ocupada: q(409, 'mesa_ocupada'), cerrado: q(409, 'qr_cerrado'), clave: q(409, 'clave_reutilizada'),
            qr: q(422, 'qr_invalido'), pin: q(422, 'pin_incorrecto'), prod: q(422, 'pedido_invalido'),
            bloq: q(429, 'mesa_bloqueada'), limite: q(429, 'limite'),
          }));""")
        self.assertEqual(r["ocupada"]["tipo"], "mesa")
        self.assertNotIn("renovarClave", r["ocupada"])
        self.assertEqual(r["cerrado"]["tipo"], "mesa")
        self.assertTrue(r["clave"]["renovarClave"])
        self.assertIn("Escanea de nuevo", r["qr"]["mensaje"])
        self.assertTrue(r["pin"]["borrarPin"])
        self.assertTrue(r["prod"]["refrescarCarta"])
        self.assertTrue(r["bloq"]["borrarPin"])
        self.assertEqual(r["limite"]["tipo"], "limite")
        for resultado in r.values():
            self.assertNotIn("PIN incorrecto", resultado["mensaje"].replace("El PIN no es correcto", ""))

    def test_carrito_con_variantes_envia_variant_id(self):
        render_url = (FRONT / "shared" / "render.js").as_uri()
        r = self.run_js(f"""
          import * as R from '{render_url}';
          const c = new Map();
          L.agregar(c, 'frio-1', 'var-grande');
          L.agregar(c, 'frio-1', 'var-grande');
          L.agregar(c, 'espresso');
          const html = R.renderSections([{{
            id: 'frios', title: 'Fríos',
            items: [{{ id: 'frio-1', title: 'Iced Latte', active: true, variants: [{{ id: 'var-grande', name: 'Grande', price: 3800 }}] }}],
          }}], {{ orderable: true }});
          console.log(JSON.stringify({{ cuerpo: L.armarCuerpo(c, 'Ana'), html }}));""")
        self.assertEqual(
            r["cuerpo"],
            {"items": [{"id": "espresso", "quantity": 1}, {"id": "frio-1", "quantity": 2, "variantId": "var-grande"}], "name": "Ana"},
        )
        self.assertIn('data-variant="var-grande"', r["html"])
        self.assertIn("Agregar Grande", r["html"])

    def test_panel_pide_pin_solo_si_hay_qr(self):
        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        self.assertRegex(html, r'<div id="pedido-pin-bloque"[^>]*\bhidden\b')
        ui = (FRONT / "pedido.js").read_text(encoding="utf-8")
        self.assertIn("qrDeQuery(location.search)", ui)
        self.assertNotIn("mesaId", ui)
        self.assertNotIn("localStorage", ui + (FRONT / "shared" / "pedido-logic.js").read_text(encoding="utf-8"))


class CelularYBarreraPagoTest(unittest.TestCase):
    """Celular chileno obligatorio (+56 9) y barrera de pago: sin pago confirmado no hay código ni QR de retiro."""

    def run_js(self, code):
        url = (FRONT / "shared" / "pedido-logic.js").as_uri()
        script = f"import * as L from '{url}'; {code}"
        out = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_celular_se_normaliza_a_e164(self):
        r = self.run_js("""
          const casos = ['1234 5678', '912345678', '9 1234 5678', '+56 9 1234 5678', '+56912345678', '569 1234 5678', '56-9-1234-5678',
                         '(9) 1234 5678', '812345678', '223456789', '1234567', '9123456789', '+54 9 1234 5678', '', 'abc', null];
          console.log(JSON.stringify(casos.map(c => L.normalizarCelular(c))));""")
        self.assertEqual(r[:8], ["+56912345678"] * 8)
        self.assertEqual(r[8:], [None] * 8)

    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_formato_legible_del_celular(self):
        r = self.run_js("console.log(JSON.stringify([L.formatearCelular('+56912345678'), L.formatearCelular('1234'), L.nombreValido('  '), L.nombreValido('Ana')]));")
        self.assertEqual(r, ["+56 9 1234 5678", "", False, True])

    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_cuerpo_lleva_phone_normalizado(self):
        tok = "A" * 22 + "." + "b" * 27
        r = self.run_js(f"""
          const c = new Map([['espresso', 1]]);
          console.log(JSON.stringify([
            L.armarCuerpo(c, 'Ana', null, '+56 9 1234 5678'),
            L.armarCuerpo(c, 'Ana', {{ token: '{tok}', pin: '0420' }}, '1234 5678'),
            L.armarCuerpo(c, 'Ana', null, '812345678'),
          ]));""")
        self.assertEqual(r[0], {"items": [{"id": "espresso", "quantity": 1}], "name": "Ana", "phone": "+56912345678"})
        self.assertEqual(r[1]["phone"], "+56912345678")
        self.assertEqual(r[1]["mesaPin"], "0420")
        self.assertNotIn("phone", r[2])

    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_pendiente_de_pago_nunca_trae_codigo(self):
        r = self.run_js("""
          const T = 'T'.repeat(32);
          console.log(JSON.stringify([
            L.interpretar(202, {orderToken: T, total: 4400, status: 'pendiente_pago'}),
            L.interpretar(202, {orderToken: T, total: 4400, status: 'pendiente_pago', pickupCode: 'K7QM2'}),
            L.interpretar(202, {orderToken: T, total: 4400, status: 'recibido', pickupCode: 'K7QM2'}),
          ]));""")
        self.assertTrue(r[0]["pendientePago"]); self.assertIsNone(r[0]["pickupCode"])
        self.assertTrue(r[1]["pendientePago"]); self.assertIsNone(r[1]["pickupCode"])   # aunque viniera un código, no se muestra
        self.assertFalse(r[2]["pendientePago"]); self.assertEqual(r[2]["pickupCode"], "K7QM2")
        self.assertNotIn("Pagas en el local", r[0]["mensaje"])

    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_codigo_visible_solo_con_pago_confirmado(self):
        r = self.run_js("""
          console.log(JSON.stringify({
            visibles: [L.codigoRetiroVisible('recibido', 'K7QM2'), L.codigoRetiroVisible('pendiente_pago', 'K7QM2'),
                       L.codigoRetiroVisible('en_preparacion', ''), L.codigoRetiroVisible('en_preparacion', null), L.codigoRetiroVisible(null, undefined)],
            espera: [L.esperandoPago('pendiente_pago', null), L.esperandoPago(null, null), L.esperandoPago('recibido', null),
                     L.esperandoPago('en_preparacion', 'K7QM2'), L.esperandoPago('cancelado', null)],
            etiqueta: L.etiquetaEstado('pendiente_pago'),
          }));""")
        self.assertEqual(r["visibles"], ["K7QM2", None, None, None, None])
        self.assertEqual(r["espera"], [True, True, True, False, False])
        self.assertEqual(r["etiqueta"], "Esperando confirmación de pago")

    def test_formulario_pide_nombre_y_celular_con_copy_nuevo(self):
        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        self.assertIn('id="pedido-celular"', html)
        self.assertIn("+56 9</span>", html)
        self.assertRegex(html, r'<input id="pedido-celular"[^>]*\brequired\b')
        self.assertRegex(html, r'<input id="pedido-nombre"[^>]*\brequired\b')
        self.assertNotIn("No pedimos correo ni teléfono", html)
        self.assertNotIn("(opcional)", html[html.index('id="pedido-panel"'):])
        self.assertIn("Club Fadwa", html)
        self.assertIn("cuando tu pedido esté listo", html)
        ui = (FRONT / "pedido.js").read_text(encoding="utf-8")
        self.assertIn("normalizarCelular(campoCelular.value)", ui)
        self.assertIn("nombreValido(campoNombre.value)", ui)

    def test_confirmacion_espera_el_pago_antes_de_mostrar_qr(self):
        ui = (FRONT / "pedido.js").read_text(encoding="utf-8")
        self.assertIn("Estamos esperando la confirmación de tu pago", ui)
        self.assertNotIn("Pagas en el local", ui)
        self.assertIn('id="pedido-qr" alt="Código QR de tu pedido para mostrar en el mostrador" width="176" height="176" hidden', ui)
        self.assertIn("codigoRetiroVisible(status, pickupCode)", ui)
        self.assertIn("esperandoPago(status, pickupCode)", ui)
        # El QR solo recibe src cuando hay código visible.
        self.assertLess(ui.index("const codigo = codigoRetiroVisible(status, pickupCode);"), ui.index("qr.src ="))
        css = (FRONT / "carta.css").read_text(encoding="utf-8")
        self.assertIn(".pedido-espera", css)
        self.assertIn(".pedido-celular-prefijo", css)

    def test_sin_codigos_de_requisito_en_la_ui(self):
        for nombre in ("carta.html", "pedido.js"):
            texto = (FRONT / nombre).read_text(encoding="utf-8")
            visible = re.sub(r"<!--.*?-->|//[^\n]*", "", texto, flags=re.S)
            self.assertNotRegex(visible, r"RF-\d+", nombre)



    @unittest.skipUnless(shutil.which("node"), "node no disponible")
    def test_interpretar_422_mensajes_claros_y_nombre_producto(self):
        r = self.run_js("""
          const cat = new Map([['sopa-del-dia', { title: 'Sopa del día' }], ['cafe-1', { title: 'Espresso' }]]);
          console.log(JSON.stringify({
            qr: L.interpretar(422, { codigo: 'qr_invalido' }, cat),
            pin: L.interpretar(422, { codigo: 'pin_incorrecto' }, cat),
            cel: L.interpretar(422, { codigo: 'pedido_invalido', detalle: 'celular chileno inválido' }, cat),
            nom: L.interpretar(422, { codigo: 'pedido_invalido', detalle: 'indica tu nombre para el pedido' }, cat),
            sopa: L.interpretar(422, { codigo: 'pedido_invalido', detalle: 'producto no disponible: sopa-del-dia' }, cat),
            varios: L.interpretar(422, { codigo: 'pedido_invalido', detalle: 'producto no disponible: sopa-del-dia, cafe-1' }, cat),
            otro: L.interpretar(422, { codigo: 'pedido_invalido', detalle: 'RF-050 cantidad máxima superada' }, cat),
          }));""")
        self.assertIn("expiró o no es válido", r["qr"]["mensaje"])
        self.assertIn("no coincide", r["pin"]["mensaje"])
        self.assertTrue(r["pin"]["borrarPin"])
        self.assertIn("+56 9 1234 5678", r["cel"]["mensaje"])
        self.assertNotIn("refrescarCarta", r["cel"])
        self.assertIn("nombre", r["nom"]["mensaje"].lower())
        self.assertNotIn("refrescarCarta", r["nom"])
        self.assertEqual(r["sopa"]["mensaje"], "Sopa del día ya no está disponible. Actualizamos la carta para que ajustes tu pedido.")
        self.assertTrue(r["sopa"]["refrescarCarta"])
        self.assertEqual(r["varios"]["mensaje"], "Sopa del día, Espresso ya no están disponibles. Actualizamos la carta para que ajustes tu pedido.")
        self.assertTrue(r["varios"]["refrescarCarta"])
        self.assertNotIn("RF-050", r["otro"]["mensaje"])
        self.assertNotIn("refrescarCarta", r["otro"])

    def test_flujo_pasos_oculta_datos_hasta_continuar_y_mensaje_sobre_boton(self):
        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        self.assertIn('id="pedido-barra"', html)
        self.assertIn('id="pedido-revisar"', html)
        self.assertIn('id="pedido-continuar"', html)
        self.assertIn('id="pedido-seguir"', html)
        self.assertIn('id="pedido-volver"', html)
        self.assertRegex(html, r'<div id="pedido-paso-datos"[^>]*\bhidden\b')
        # El bloque de datos contiene nombre, celular y PIN; el mensaje va ANTES del botón Enviar pedido.
        paso_datos = html[html.index('id="pedido-paso-datos"'):html.index('id="pedido-confirmacion"')]
        self.assertIn('id="pedido-nombre"', paso_datos)
        self.assertIn('id="pedido-celular"', paso_datos)
        self.assertIn('id="pedido-pin-bloque"', paso_datos)
        self.assertLess(paso_datos.index('id="pedido-mensaje"'), paso_datos.index('id="pedido-enviar"'))


    def test_codigos_antiabuso_mensajes_claros_y_contenedor_turnstile(self):
        r = self.run_js("""
          const r = {
            pinIp: L.interpretar(429, { codigo: 'pin_bloqueado_ip' }),
            mesaInactiva: L.interpretar(422, { codigo: 'mesa_inactiva' }),
            monto: L.interpretar(422, { codigo: 'monto_excedido' }),
            ipBloq: L.interpretar(403, { codigo: 'ip_bloqueada' }),
            captcha: L.interpretar(403, { codigo: 'captcha_requerido' }),
          };
          console.log(JSON.stringify(r));""")
        self.assertEqual(r["pinIp"]["mensaje"], "Demasiados intentos de PIN desde tu conexión. Espera 10 minutos e inténtalo de nuevo.")
        self.assertTrue(r["pinIp"]["borrarPin"])
        self.assertEqual(r["mesaInactiva"]["mensaje"], "Esta mesa no está habilitada para pedidos por QR en este momento. Consulta con el equipo.")
        self.assertEqual(r["monto"]["mensaje"], "El monto del pedido supera el límite para pedido QR. Acércate a caja o avisa a tu garzón.")
        self.assertEqual(r["ipBloq"]["mensaje"], "Tu conexión fue bloqueada temporalmente por seguridad. Pide ayuda en caja.")
        self.assertEqual(r["captcha"]["mensaje"], "Completa la verificación de seguridad antes de enviar tu pedido.")

        html = (FRONT / "carta.html").read_text(encoding="utf-8")
        paso_datos = html[html.index('id="pedido-paso-datos"'):html.index('id="pedido-confirmacion"')]
        self.assertRegex(paso_datos, r'<div id="pedido-turnstile"[^>]*\bhidden\b')
        self.assertLess(paso_datos.index('id="pedido-turnstile"'), paso_datos.index('id="pedido-enviar"'))


if __name__ == "__main__":
    unittest.main()
