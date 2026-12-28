// Eventos públicos de Fadwa. Lee /eventos.json (estático) y queda listo para consumir
// /api/eventos cuando platform publique los eventos aprobados: si esa ruta responde 200 con
// una lista válida, se usa; si no existe (404) o falla, se mantiene el JSON estático.
const FUENTE_API = '/api/eventos';
const FUENTE_ESTATICA = '/eventos.json';
const INSTAGRAM = 'https://www.instagram.com/fadwacafecultura';
const LUGAR = 'Arturo Prat 430, local 14, Chillán';
const VACIO = 'Pronto anunciaremos nuevos encuentros culturales. Síguenos en @fadwacafecultura.';

const texto = (v, max = 400) => (typeof v === 'string' ? v.trim().slice(0, max) : '');

function urlInstagram(v) {
  const u = texto(v, 300);
  return /^https:\/\/(www\.)?instagram\.com\/[A-Za-z0-9_./?=&%-]*$/.test(u) ? u : INSTAGRAM;
}

function portadaLocal(v) {
  const u = texto(v, 200);
  // Solo imágenes propias (CSP img-src 'self'): rutas relativas bajo img/ sin salir del directorio.
  return /^img\/[A-Za-z0-9_/-]+\.(svg|png|jpe?g|webp)$/.test(u) && !u.includes('..') ? u : '';
}

function normalizarEvento(e) {
  if (!e || typeof e !== 'object') return null;
  const titulo = texto(e.titulo ?? e.title, 120);
  if (!titulo) return null;
  return {
    titulo,
    tipo: texto(e.tipo, 60),
    fecha: texto(e.fecha ?? e.fechaTexto, 80),
    hora: texto(e.hora, 20),
    descripcion: texto(e.descripcion ?? e.description, 320),
    lugar: texto(e.lugar, 120) || LUGAR,
    instagram: urlInstagram(e.instagram ?? e.url),
    portada: portadaLocal(e.portada ?? e.imagen),
    portadaAlt: texto(e.portadaAlt, 160) || titulo,
    estado: texto(e.estado, 20).toLowerCase(),
  };
}

export function normalizarDatos(datos) {
  if (!datos || typeof datos !== 'object') return null;
  let proximos = Array.isArray(datos.proximos) ? datos.proximos : null;
  let pasados = Array.isArray(datos.pasados) ? datos.pasados : null;
  const lista = Array.isArray(datos) ? datos : Array.isArray(datos.eventos) ? datos.eventos : null;
  if (!proximos && !pasados && lista) {
    const todos = lista.map(normalizarEvento).filter(Boolean);
    proximos = todos.filter(e => e.estado !== 'pasado' && e.estado !== 'finalizado');
    pasados = todos.filter(e => e.estado === 'pasado' || e.estado === 'finalizado');
    return { proximos, pasados };
  }
  if (!proximos && !pasados) return null;
  return {
    proximos: (proximos || []).map(normalizarEvento).filter(Boolean),
    pasados: (pasados || []).map(normalizarEvento).filter(Boolean),
  };
}

function el(tag, clase, contenido) {
  const n = document.createElement(tag);
  if (clase) n.className = clase;
  if (contenido) n.textContent = contenido;
  return n;
}

function tarjeta(ev, pasado) {
  const card = el('article', 'evento-card');
  if (ev.portada) {
    const marco = el('div', 'evento-portada');
    const img = el('img');
    img.src = ev.portada;
    img.alt = ev.portadaAlt;
    img.loading = 'lazy';
    img.width = 800;
    img.height = 500;
    marco.append(img);
    card.append(marco);
  }
  const cuerpo = el('div', 'evento-cuerpo');
  const meta = el('div', 'evento-meta');
  meta.append(el('p', pasado ? 'evento-etiqueta es-pasado' : 'evento-etiqueta', pasado ? 'Así se vivió' : 'Próximo evento'));
  if (ev.tipo) meta.append(el('p', 'evento-tipo', ev.tipo));
  cuerpo.append(meta);
  cuerpo.append(el('h3', 'evento-titulo', ev.titulo));
  if (ev.fecha) cuerpo.append(el('p', 'evento-fecha', '📅 ' + ev.fecha + (ev.hora ? ' | ' + ev.hora + ' hrs.' : '')));
  if (ev.descripcion) cuerpo.append(el('p', 'evento-desc', ev.descripcion));
  cuerpo.append(el('p', 'evento-lugar', '📍 ' + ev.lugar));
  const a = el('a', 'evento-link', 'Ver en Instagram ↗');
  a.href = ev.instagram;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  cuerpo.append(a);
  card.append(cuerpo);
  return card;
}

function vacio() {
  const caja = el('div', 'eventos-vacio');
  caja.append(el('span', 'eventos-vacio-icono', '✦'));
  const p = el('p');
  p.append('Pronto anunciaremos nuevos encuentros culturales. Síguenos en ');
  const a = el('a', '', '@fadwacafecultura');
  a.href = INSTAGRAM;
  a.target = '_blank';
  a.rel = 'noopener noreferrer';
  p.append(a, '.');
  caja.append(p);
  return caja;
}

function pintar(datos) {
  const prox = document.querySelector('#eventos-proximos');
  const pas = document.querySelector('#eventos-pasados');
  if (!prox || !pas) return;
  prox.replaceChildren(...(datos.proximos.length ? datos.proximos.map(e => tarjeta(e, false)) : [vacio()]));
  if (datos.pasados.length) pas.replaceChildren(...datos.pasados.map(e => tarjeta(e, true)));
  else pas.replaceChildren(vacio());
}

async function leer(url) {
  const r = await fetch(url, { cache: 'no-store', headers: { Accept: 'application/json' } });
  if (!r.ok) throw new Error(String(r.status));
  return normalizarDatos(await r.json());
}

async function cargar() {
  const status = document.querySelector('#eventos-status');
  let datos = null;
  try { datos = await leer(FUENTE_API); } catch { datos = null; }
  if (!datos) {
    try { datos = await leer(FUENTE_ESTATICA); } catch { datos = null; }
  }
  if (datos) {
    pintar(datos);
    if (status) status.hidden = true;
  } else if (status) {
    status.textContent = 'No pudimos cargar los eventos en este momento. Mientras tanto, revisa @fadwacafecultura en Instagram.';
    status.hidden = false;
  }
}

if (typeof document !== 'undefined') cargar();
