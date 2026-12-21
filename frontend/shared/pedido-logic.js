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

export function claveLinea(id, variantId = null) {
  return variantId ? `${id}::${variantId}` : String(id);
}

export function parsearLinea(clave) {
  const s = String(clave || '');
  const idx = s.indexOf('::');
  if (idx === -1) return { id: s, variantId: null };
  return { id: s.slice(0, idx), variantId: s.slice(idx + 2) || null };
}

export function agregar(carrito, id, variantId = null) {
  const clave = claveLinea(id, variantId);
  const actual = carrito.get(clave) || 0;
  if (actual >= MAX_CANTIDAD) return carrito;
  if (!carrito.has(clave) && carrito.size >= MAX_LINEAS) return carrito;
  carrito.set(clave, actual + 1);
  return carrito;
}

export function quitar(carrito, id, variantId = null) {
  const clave = claveLinea(id, variantId);
  const actual = carrito.get(clave) || 0;
  if (actual <= 1) carrito.delete(clave); else carrito.set(clave, actual - 1);
  return carrito;
}

export function cantidadTotal(carrito) {
  let n = 0;
  for (const q of carrito.values()) n += q;
  return n;
}

// La mesa NUNCA viaja como id suelto (ADR-0020): el QR trae `?m=<token opaco>`. El navegador no lo valida;
// platform comprueba la huella del token, vencimiento, rotacion y el PIN que el cliente lee en la mesa.
export function qrDeQuery(search) {
  const raw = new URLSearchParams(search || '').get('m');
  return raw && /^[A-Za-z0-9_.-]{20,300}$/.test(raw) ? raw : null;
}

export const pinValido = pin => /^\d{4}$/.test(String(pin || ''));

export function armarCuerpo(carrito, nombre, mesa) {
  const items = [...carrito.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([clave, quantity]) => {
    const { id, variantId } = parsearLinea(clave);
    return variantId ? { id, quantity, variantId } : { id, quantity };
  });
  const cuerpo = { items };
  const limpio = String(nombre || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, 40);
  if (limpio) cuerpo.name = limpio;
  if (mesa && mesa.token) {
    cuerpo.mesaToken = mesa.token;
    cuerpo.mesaPin = String(mesa.pin || '');
  }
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
  const codigo = body && typeof body.codigo === 'string' ? body.codigo : null;
  if (status === 202 && body && typeof body.orderToken === 'string') {
    return { tipo: 'ok', token: body.orderToken, total: body.total, pickupCode: typeof body.pickupCode === 'string' ? body.pickupCode : null, mensaje: 'Pedido recibido. Pagas en el local al retirarlo.' };
  }
  if (status === 409) {
    if (codigo === 'mesa_ocupada') return { tipo: 'mesa', mensaje: 'Esta mesa ya tiene una cuenta abierta. Pide en caja o a quien te atiende.' };
    if (codigo === 'qr_cerrado') return { tipo: 'mesa', mensaje: 'El pedido por QR está cerrado en esta mesa. Pide en caja.' };
    return { tipo: 'conflicto', renovarClave: true, mensaje: 'Este intento ya se usó con otro pedido. Revisa tu pedido y envíalo de nuevo.' };
  }
  if (status === 422) {
    if (codigo === 'qr_invalido') return { tipo: 'mesa', mensaje: 'Este QR no es válido o ya venció. Escanea de nuevo el QR de tu mesa.' };
    if (codigo === 'pin_incorrecto') return { tipo: 'pin', borrarPin: true, mensaje: 'El PIN no es correcto. Míralo en tu mesa e inténtalo de nuevo.' };
    return { tipo: 'invalido', refrescarCarta: true, mensaje: 'Algún producto ya no está disponible. Actualizamos la carta; revisa tu pedido.' };
  }
  if (status === 429) {
    if (codigo === 'mesa_bloqueada') return { tipo: 'mesa', borrarPin: true, mensaje: 'Demasiados intentos con el PIN. Esta mesa quedó bloqueada unos minutos; pide en caja.' };
    return { tipo: 'limite', mensaje: 'Estás enviando muy seguido. Espera un minuto e inténtalo de nuevo.' };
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
