import { renderInterludioNav, renderInterludioSections } from './shared/render.js';
const $ = selector => document.querySelector(selector);
const phone = window.matchMedia('(max-width: 760px)');
let scheduled = false;
let activeId = '';
function updateActiveSection() {
  const sections = [...document.querySelectorAll('.carta-section')];
  if (!sections.length) return;
  const offset = phone.matches ? 60 : $('.chips-bar').getBoundingClientRect().bottom + 40;
  let current = sections[0];
  for (const section of sections) if (section.getBoundingClientRect().top <= offset) current = section;
  for (const chip of document.querySelectorAll('.chip')) {
    const active = chip.hash === '#' + current.id;
    chip.classList.toggle('is-active', active);
    if (active) chip.setAttribute('aria-current', 'location'); else chip.removeAttribute('aria-current');
    // Keep the active chip visible in the horizontal bar without moving the page.
    if (active && current.id !== activeId && phone.matches) {
      const bar = $('.chips');
      bar.scrollTo({ left: chip.offsetLeft - (bar.clientWidth - chip.offsetWidth) / 2, behavior: 'smooth' });
    }
  }
  activeId = current.id;
}
window.addEventListener('scroll', () => {
  if (!scheduled) { scheduled = true; requestAnimationFrame(() => { updateActiveSection(); scheduled = false; }); }
}, { passive: true });

let refreshing = false;
let previous = '';
async function refresh() {
  if (refreshing || document.hidden) return;
  refreshing = true;
  try {
    const response = await fetch('/api/menu?menu=interludio', { cache: 'no-store' });
    if (!response.ok) throw new Error();
    const { categories } = await response.json();
    const next = JSON.stringify(categories);
    if (next !== previous) {
      const menu = categories.filter(category => category.items.length);
      const visibles = document.querySelectorAll('#menu-sections .dish').length;
      // Si la plataforma todavía no publica Interludio, la API responde vacía: no se borra el menú que ya se ve.
      if (!menu.length && visibles) throw new Error('interludio vacio');
      $('.chips').innerHTML = renderInterludioNav(menu);
      $('#menu-sections').innerHTML = menu.length ? renderInterludioSections(menu) : '<p>Pronto tendremos nuevos sabores para ti.</p>';
      const nSabores = menu.reduce((n, c) => n + c.items.length, 0);
      $('.menu-count').textContent =
        nSabores === 1 ? '1 sabor por descubrir' : `${nSabores} sabores por descubrir`;
      activeId = '';
      updateActiveSection();
      previous = next;
    }
    $('#menu-status').hidden = true;
    $('#retry-menu').hidden = true;
  } catch {
    $('#menu-status').textContent = 'No se pudo actualizar el menú. Los precios mostrados podrían haber cambiado.';
    $('#menu-status').hidden = false;
    $('#retry-menu').hidden = false;
  } finally { refreshing = false; }
}
$('#retry-menu').addEventListener('click', refresh);
window.addEventListener('focus', refresh);
document.addEventListener('visibilitychange', refresh);
setInterval(refresh, 30000);
updateActiveSection();
refresh();
