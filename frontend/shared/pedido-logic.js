// Logica pura del pedido publico (sin DOM). El navegador NO calcula montos: el total lo informa platform.
// Sin almacenamiento del navegador: el carrito vive solo en memoria de la pagina.

export const MAX_LINEAS = 30;
export const MAX_CANTIDAD = 20;

export const ESTADOS = {
  en_preparacion: 'En preparación',
  listo: 'Listo para retirar',
  entregado: 'Entregado',
  cancelado: 'Cancelado',
  recibido: 'Recibido',
};

export function nuevaClave(random = () => globalThis.crypto?.randomUUID?.()) {
  const base = random() || `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`;
  return `web-${base}`.slice(0, 128);
}

export function agregar(carrito, id) {
  const actual = carrito.get(id) || 0;
  if (actual >= MAX_CANTIDAD) return carrito;
  if (!carrito.has(id) && carrito.size >= MAX_LINEAS) return carrito;
  carrito.set(id, actual + 1);
  return carrito;
}

export function quitar(carrito, id) {
  const actual = carrito.get(id) || 0;
  if (actual <= 1) carrito.delete(id); else carrito.set(id, actual - 1);
  return carrito;
}

export function cantidadTotal(carrito) {
  let n = 0;
  for (const q of carrito.values()) n += q;
  return n;
}

export function mesaDeQuery(search) {
  const raw = new URLSearchParams(search || '').get('mesa');
  if (!raw || !/^[A-Za-z0-9_-]{1,32}$/.test(raw)) return null;
  return raw;
}

export function armarCuerpo(carrito, nombre, mesaId) {
  const items = [...carrito.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([id, quantity]) => ({ id, quantity }));
  const cuerpo = { items };
  const limpio = String(nombre || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, 40);
  if (limpio) cuerpo.name = limpio;
  if (mesaId) cuerpo.mesaId = mesaId;
  return cuerpo;
}

// La misma clave solo se reutiliza si el cuerpo es identico: asi un reintento tras 503 no duplica,
// y un pedido distinto nunca choca (409) con el anterior.
export function claveParaCuerpo(estado, cuerpo, generar = nuevaClave) {
  const firma = JSON.stringify(cuerpo);
  if (estado.firma !== firma || !estado.clave) {
    estado.firma = firma;
    estado.clave = generar();
  }
  return estado.clave;
}

export function interpretar(status, body) {
  if (status === 202 && body && typeof body.orderToken === 'string') {
    return { tipo: 'ok', token: body.orderToken, total: body.total, mensaje: 'Pedido recibido. Pagas en el local al retirarlo.' };
  }
  if (status === 409) {
    return { tipo: 'conflicto', renovarClave: true, mensaje: 'Este intento ya se usó con otro pedido. Revisa tu pedido y envíalo de nuevo.' };
  }
  if (status === 422) {
    return { tipo: 'invalido', refrescarCarta: true, mensaje: 'Algún producto ya no está disponible. Actualizamos la carta; revisa tu pedido.' };
  }
  if (status === 413 || status === 400) {
    return { tipo: 'invalido', mensaje: 'No pudimos leer tu pedido. Revisa los productos e inténtalo de nuevo.' };
  }
  return { tipo: 'no_disponible', mensaje: 'No pudimos enviar el pedido ahora y no se guardó nada. Puedes intentarlo de nuevo en unos minutos.' };
}

export function tokenDeHash(hash) {
  const m = /^#pedido=([A-Za-z0-9_-]{16,64})$/.exec(hash || '');
  return m ? m[1] : null;
}

export function etiquetaEstado(status) {
  return ESTADOS[status] || 'En proceso';
}
