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
  pendiente_pago: 'Esperando confirmación de pago',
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

// Celular chileno: mismas reglas que platform (telefono_cl). Acepta «912345678», «9 1234 5678», «56912345678»,
// «+56 9 1234 5678» y, como el campo muestra el prefijo «+56 9», también los 8 dígitos restantes («1234 5678»).
// Solo móviles (empiezan con 9). Devuelve E.164 «+569XXXXXXXX» o null si no es válido.
export function normalizarCelular(valor) {
  if (typeof valor !== 'string') return null;
  const digitos = valor.replace(/\D/g, '');
  let resto = null;
  if (digitos.length === 8) resto = digitos;
  else if (digitos.length === 9 && digitos[0] === '9') resto = digitos.slice(1);
  else if (digitos.length === 11 && digitos.startsWith('569')) resto = digitos.slice(3);
  return resto === null ? null : '+569' + resto;
}

export const celularValido = valor => normalizarCelular(valor) !== null;

// «+56912345678» -> «+56 9 1234 5678» para mostrarlo de forma legible.
export function formatearCelular(e164) {
  const m = /^\+569(\d{4})(\d{4})$/.exec(String(e164 || ''));
  return m ? '+56 9 ' + m[1] + ' ' + m[2] : '';
}

export const nombreValido = nombre => String(nombre || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().length > 0;

export function armarCuerpo(carrito, nombre, mesa, celular) {
  const items = [...carrito.entries()].sort(([a], [b]) => (a < b ? -1 : 1)).map(([clave, quantity]) => {
    const { id, variantId } = parsearLinea(clave);
    return variantId ? { id, quantity, variantId } : { id, quantity };
  });
  const cuerpo = { items };
  const limpio = String(nombre || '').replace(/[\u0000-\u001f\u007f]/g, '').trim().slice(0, 40);
  if (limpio) cuerpo.name = limpio;
  // Viaja siempre normalizado a E.164; si no es válido no se agrega (la UI no deja enviar en ese caso).
  const phone = normalizarCelular(celular);
  if (phone) cuerpo.phone = phone;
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

function resolverNombreCatalogo(catalogo, id) {
  if (!catalogo || !id) return id;
  const item = typeof catalogo.get === 'function' ? catalogo.get(id) : catalogo[id];
  if (item && typeof item.title === 'string' && item.title.trim()) return item.title.trim();
  return id;
}

export function interpretar(status, body, catalogo = null) {
  const codigo = body && typeof body.codigo === 'string' ? body.codigo : null;
  if (status === 202 && body && typeof body.orderToken === 'string') {
    const status = typeof body.status === 'string' ? body.status : null;
    const codigo = typeof body.pickupCode === 'string' && body.pickupCode ? body.pickupCode : null;
    // Barrera de pago: con «pendiente_pago» nunca hay código de retiro, aunque la respuesta trajera uno por error.
    const pendientePago = status === 'pendiente_pago';
    return { tipo: 'ok', token: body.orderToken, total: body.total, status, pendientePago,
      pickupCode: pendientePago ? null : codigo,
      mensaje: pendientePago ? 'Pedido recibido. Falta confirmar el pago.' : 'Pedido recibido.' };
  }
  if (codigo === 'pin_bloqueado_ip') {
    return { tipo: 'mesa', borrarPin: true, mensaje: 'Demasiados intentos de PIN desde tu conexión. Espera 10 minutos e inténtalo de nuevo.' };
  }
  if (codigo === 'mesa_inactiva') {
    return { tipo: 'mesa', mensaje: 'Esta mesa no está habilitada para pedidos por QR en este momento. Consulta con el equipo.' };
  }
  if (codigo === 'monto_excedido') {
    return { tipo: 'invalido', mensaje: 'El monto del pedido supera el límite para pedido QR. Acércate a caja o avisa a tu garzón.' };
  }
  if (codigo === 'ip_bloqueada') {
    return { tipo: 'bloqueado', mensaje: 'Tu conexión fue bloqueada temporalmente por seguridad. Pide ayuda en caja.' };
  }
  if (codigo === 'captcha_requerido') {
    return { tipo: 'captcha', mensaje: 'Completa la verificación de seguridad antes de enviar tu pedido.' };
  }
  if (status === 403) {
    return { tipo: 'bloqueado', mensaje: 'Tu conexión fue bloqueada temporalmente por seguridad. Pide ayuda en caja.' };
  }
  if (status === 409) {
    if (codigo === 'mesa_ocupada') return { tipo: 'mesa', mensaje: 'Esta mesa ya tiene una cuenta abierta. Pide en caja o a quien te atiende.' };
    if (codigo === 'qr_cerrado') return { tipo: 'mesa', mensaje: 'El pedido por QR está cerrado en esta mesa. Pide en caja.' };
    return { tipo: 'conflicto', renovarClave: true, mensaje: 'Este intento ya se usó con otro pedido. Revisa tu pedido y envíalo de nuevo.' };
  }
  if (status === 422) {
    if (codigo === 'qr_invalido') {
      return { tipo: 'mesa', mensaje: 'El código QR de tu mesa expiró o no es válido. Escanea de nuevo el QR o pide al equipo un nuevo QR.' };
    }
    if (codigo === 'pin_incorrecto') {
      return { tipo: 'pin', borrarPin: true, mensaje: 'El PIN de la mesa no coincide. Revisa los 4 dígitos en el cartel de tu mesa.' };
    }
    const detalleRaw = body && typeof body.detalle === 'string' ? body.detalle : '';
    const detalle = detalleRaw.replace(/\b(?:RF|ADR)-\d+\b/gi, '').replace(/\s+/g, ' ').trim();
    const low = detalle.toLowerCase();
    if (low) {
      if (/celular|tel[eé]fono/.test(low)) {
        return { tipo: 'invalido', mensaje: 'Ingresa un celular chileno válido (ej. +56 9 1234 5678).' };
      }
      if (/\bnombre\b/.test(low)) {
        return { tipo: 'invalido', mensaje: 'Ingresa tu nombre para identificar el pedido en tu mesa.' };
      }
      if (/\bpin\b/.test(low)) {
        return { tipo: 'pin', mensaje: 'Ingresa el PIN de 4 dígitos que aparece en el cartel de tu mesa.' };
      }
      const disp = /^(?:producto|variante) no disponible\s*:\s*(.+)$/i.exec(detalle);
      if (disp) {
        const ids = disp[1].split(',').map(s => s.trim()).filter(Boolean);
        const nombres = ids.map(id => resolverNombreCatalogo(catalogo, id));
        const sujeto = nombres.length === 1
          ? `${nombres[0]} ya no está disponible`
          : `${nombres.join(', ')} ya no están disponibles`;
        return {
          tipo: 'invalido',
          refrescarCarta: true,
          mensaje: `${sujeto}. Actualizamos la carta para que ajustes tu pedido.`,
        };
      }
      if (low.includes('no disponible') || low.includes('carta publicada')) {
        return {
          tipo: 'invalido',
          refrescarCarta: true,
          mensaje: 'Algún producto ya no está disponible. Actualizamos la carta para que ajustes tu pedido.',
        };
      }
      const legible = detalle.charAt(0).toUpperCase() + detalle.slice(1);
      return {
        tipo: 'invalido',
        mensaje: legible.endsWith('.') ? legible : `${legible}.`,
      };
    }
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

// Código de retiro que se puede mostrar: solo si viene un código no vacío y el pago no está pendiente.
export function codigoRetiroVisible(status, pickupCode) {
  if (status === 'pendiente_pago') return null;
  return typeof pickupCode === 'string' && pickupCode.trim() ? pickupCode.trim() : null;
}

// Hay que esperar la confirmación del pago mientras platform diga «pendiente_pago» o todavía no entregue el código.
// Un pedido cancelado ya no espera nada.
export function esperandoPago(status, pickupCode) {
  if (status === 'cancelado') return false;
  return status === 'pendiente_pago' || !codigoRetiroVisible(status, pickupCode);
}

export function etiquetaEstado(status) {
  return ESTADOS[status] || 'En proceso';
}
