const $ = id => document.getElementById(id);
const params = new URLSearchParams(location.search);
const site = /^[a-z0-9.-]{1,253}$/.test(params.get('site') || '') ? params.get('site') : '';   // solo un nombre de dominio: la página es pública y no debe llevar a cualquier dirección
const allowMode = params.get('modo') === 'allow';       // «solo lo permitido»: no se sabe qué sitio era, solo que no está en la lista
$('site').textContent = site;
$('back').onclick = () => { if (history.length > 1) history.back(); else location.href = 'about:blank'; };
async function tick() {
  const st = await getState(1200);
  if (!st) return;
  $('clock').textContent = fmt(st.segundos);
  $('task').textContent = st.actividad || '';
  if (!(st.web && st.web.bloquear)) {                                              // terminó la sesión
    if (site) location.href = 'https://' + site;                                    // vuelve al sitio
    else if (history.length > 1) history.back();                                    // no se sabe cuál era (solo lo permitido, lista muy larga): vuelve a donde estabas
  }
}
applyPrefs().then(() => {
  if (allowMode) $('desc').textContent = t('bDescPermitidos');
  tick(); setInterval(tick, 1000);
});
