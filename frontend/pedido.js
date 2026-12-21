import { escape, money } from './shared/render.js';
import {
  agregar, quitar, cantidadTotal, armarCuerpo, claveParaCuerpo, interpretar, tokenDeHash, etiquetaEstado,
  qrDeQuery, pinValido, parsearLinea,
} from './shared/pedido-logic.js';

// Pedido publico (RF-050). Solo se activa si /api/config dice ordersEnabled. Sin persistencia local.
// Mesa: el QR trae un token opaco (?m=...) y el cliente escribe el PIN de la mesa (ADR-0020). Sin QR = mostrador o para llevar.
const carrito = new Map();
const catalogo = new Map();
const claveEstado = { firma: null, clave: null };
const qrMesa = qrDeQuery(location.search);
let enviando = false;
let seguimiento = null;
let alRefrescar = () => {};

const panel = () => document.querySelector('#pedido-panel');

function render() {
  const el = panel();
  if (!el) return;
  const n = cantidadTotal(carrito);
  el.hidden = n === 0 && !el.dataset.token;
  const lineas = [...carrito.entries()].map(([clave, q]) => {
    const { id, variantId } = parsearLinea(clave);
    const item = catalogo.get(id);
    const variante = variantId && item && Array.isArray(item.variants) ? item.variants.find(v => v.id === variantId) : null;
    const titulo = item ? (variante ? `${item.title} · ${variante.name}` : item.title) : clave;
    return `<li><span>${escape(titulo)}</span><span class="pedido-cant"><button type="button" class="text-button" data-quitar="${escape(clave)}" aria-label="Quitar uno de ${escape(titulo)}">−</button>${q}<button type="button" class="text-button" data-sumar="${escape(clave)}" aria-label="Agregar uno de ${escape(titulo)}">+</button></span></li>`;
  }).join('');
  el.querySelector('#pedido-lineas').innerHTML = lineas;
  const base = n ? `Tu pedido · ${n} ${n === 1 ? 'producto' : 'productos'}` : 'Tu pedido';
  el.querySelector('#pedido-resumen').textContent = qrMesa ? `${base} · tu mesa (QR)` : `${base} · mostrador o para llevar`;
  el.querySelector('#pedido-pin-bloque').hidden = !qrMesa;
  el.querySelector('#pedido-enviar').disabled = enviando || n === 0;
}

function mensaje(texto, tipo = '') {
  const el = panel().querySelector('#pedido-mensaje');
  el.textContent = texto;
  el.dataset.tipo = tipo;
  el.hidden = !texto;
}

async function enviar() {
  if (enviando || !carrito.size) return;
  const pin = panel().querySelector('#pedido-pin').value.trim();
  if (qrMesa && !pinValido(pin)) {
    mensaje('Escribe el PIN de 4 dígitos que está en tu mesa.', 'error');
    panel().querySelector('#pedido-pin').focus();
    return;
  }
  const cuerpo = armarCuerpo(carrito, panel().querySelector('#pedido-nombre').value, qrMesa ? { token: qrMesa, pin } : null);
  const clave = claveParaCuerpo(claveEstado, cuerpo);
  enviando = true;
  render();
  mensaje('Enviando tu pedido…');
  let status = 0;
  let body = null;
  try {
    const respuesta = await fetch('/api/pedidos', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'Idempotency-Key': clave },
      body: JSON.stringify(cuerpo),
    });
    status = respuesta.status;
    body = await respuesta.json().catch(() => null);
  } catch {
    status = 0;
  }
  enviando = false;
  const resultado = interpretar(status, body);
  if (resultado.renovarClave) claveEstado.clave = null;
  if (resultado.tipo === 'ok') {
    carrito.clear();
    claveEstado.firma = claveEstado.clave = null;
    mostrarConfirmacion(resultado);
    return;
  }
  mensaje(resultado.mensaje, 'error');
  if (resultado.borrarPin) {
    const campo = panel().querySelector('#pedido-pin');
    campo.value = '';
    campo.focus();
  }
  if (resultado.refrescarCarta) alRefrescar();
  render();
}

function mostrarConfirmacion({ token, total, pickupCode }) {
  const el = panel();
  el.dataset.token = token;
  el.querySelector('#pedido-form').hidden = true;
  const caja = el.querySelector('#pedido-confirmacion');
  caja.hidden = false;
  caja.innerHTML = `<p><strong>¡Recibimos tu pedido!</strong></p>${Number.isFinite(total) ? `<p>Total: ${money(total)}. Pagas en el local al retirarlo.</p>` : '<p>Pagas en el local al retirarlo.</p>'}<div class="retiro" id="pedido-retiro" hidden><p class="retiro-etiqueta">Tu código de retiro</p><p class="retiro-codigo" id="pedido-codigo"></p><img class="retiro-qr" id="pedido-qr" alt="Código QR de tu pedido para mostrar en el mostrador" width="176" height="176"><p class="field-help">Muéstralo o díctalo en el mostrador para retirar tu pedido.</p></div><p>Estado: <span id="pedido-estado">Recibido</span></p><p class="field-help">Para seguir tu pedido si recargas la página, guarda esta página: el enlace ya lo contiene.</p><button type="button" class="button secondary small" id="pedido-nuevo">Hacer otro pedido</button>`;
  history.replaceState(null, '', `#pedido=${token}`);
  mensaje('');
  mostrarRetiro(token, pickupCode);
  seguir(token);
  render();
}

function mostrarRetiro(token, codigo) {
  const bloque = document.querySelector('#pedido-retiro');
  if (!bloque || !codigo || bloque.dataset.codigo === codigo) return;
  bloque.dataset.codigo = codigo;
  document.querySelector('#pedido-codigo').textContent = codigo.split('').join(' ');   // separado para leerlo y dictarlo
  document.querySelector('#pedido-codigo').setAttribute('aria-label', `Código de retiro ${codigo.split('').join(', ')}`);
  document.querySelector('#pedido-qr').src = `/api/pedidos/${encodeURIComponent(token)}/qr`;
  bloque.hidden = false;
}

async function consultar(token) {
  try {
    const respuesta = await fetch(`/api/pedidos/${encodeURIComponent(token)}`, { cache: 'no-store' });
    if (respuesta.status === 404) return { estado: 'desconocido' };
    if (!respuesta.ok) return null;
    const datos = await respuesta.json();
    return { estado: datos.status, pickupCode: datos.pickupCode || null };
  } catch { return null; }
}

function seguir(token) {
  clearInterval(seguimiento);
  const tick = async () => {
    const consulta = await consultar(token);
    const estado = consulta && consulta.estado;
    const dest = document.querySelector('#pedido-estado');
    if (!dest) return;
    if (consulta && consulta.pickupCode) mostrarRetiro(token, consulta.pickupCode);
    if (estado === 'desconocido') { dest.textContent = 'No encontramos ese pedido'; clearInterval(seguimiento); return; }
    if (estado) dest.textContent = etiquetaEstado(estado);
    if (estado === 'entregado' || estado === 'cancelado') clearInterval(seguimiento);
  };
  tick();
  seguimiento = setInterval(tick, 15000);
}

function reiniciar() {
  clearInterval(seguimiento);
  const el = panel();
  delete el.dataset.token;
  el.querySelector('#pedido-form').hidden = false;
  el.querySelector('#pedido-confirmacion').hidden = true;
  history.replaceState(null, '', location.pathname + location.search);
  render();
}

export function actualizarCatalogo(menu) {
  catalogo.clear();
  for (const categoria of menu) for (const item of categoria.items) catalogo.set(item.id, item);
  for (const clave of [...carrito.keys()]) {
    const { id, variantId } = parsearLinea(clave);
    const item = catalogo.get(id);
    const varianteOk = !variantId || (Array.isArray(item?.variants) && item.variants.some(v => v.id === variantId));
    if (!item || item.active === false || !varianteOk) carrito.delete(clave);
  }
  render();
}

export async function iniciarPedido(refrescar) {
  alRefrescar = refrescar;
  let config = { ordersEnabled: false };
  try {
    const r = await fetch('/api/config', { cache: 'no-store' });
    if (r.ok) config = await r.json();
  } catch { /* sin config: el pedido queda apagado */ }
  if (!config.ordersEnabled) return false;
  document.body.classList.add('pedidos-activos');
  const el = panel();
  el.addEventListener('click', evento => {
    const t = evento.target;
    if (t.dataset.sumar) agregar(carrito, t.dataset.sumar);
    else if (t.dataset.quitar) quitar(carrito, t.dataset.quitar);
    else if (t.id === 'pedido-nuevo') return reiniciar();
    else return;
    mensaje('');
    render();
  });
  el.querySelector('#pedido-form').addEventListener('submit', evento => { evento.preventDefault(); enviar(); });
  document.addEventListener('click', evento => {
    const boton = evento.target.closest('.add-item');
    if (!boton || boton.disabled) return;
    agregar(carrito, boton.dataset.id, boton.dataset.variant || null);
    mensaje('');
    render();
  });
  const token = tokenDeHash(location.hash);
  if (token) mostrarConfirmacion({ token });
  render();
  return true;
}
