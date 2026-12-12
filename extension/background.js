if (typeof importScripts === 'function') importScripts('common.js');   // Chrome (service worker); Firefox carga los scripts desde el manifiesto
const CATCH_ID = 998, LOCAL_ID = 999, BLOCK_BASE = 1000, ALLOW_BASE = 10000;     // intervalos de ids que no se pisan
function domain(v) {
  let d = String(v || '').trim().toLowerCase().replace(/^https?:\/\//, '').replace(/^www\./, '').split(/[/?#]/)[0].split(':')[0].replace(/\.$/, '');
  try { if (d) d = new URL('http://' + d).hostname; } catch (e) { return ''; }   // dominios con acentos (IDN) -> punycode, como los ve el navegador
  // Solo nombres válidos: un solo dominio raro en una lista editada a mano haría que el navegador rechazara TODAS las reglas.
  return /^[a-z0-9]([a-z0-9-]*[a-z0-9])?(\.[a-z0-9]([a-z0-9-]*[a-z0-9])?)+$/.test(d) ? d : '';
}

async function clearRules() {
  const old = await chrome.declarativeNetRequest.getDynamicRules();
  if (old.length) await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: old.map(r => r.id) });
}
// Red local (localhost, direcciones privadas, .local): el modo «solo lo permitido» no la toca (el ESP-01S, la propia app…).
// Admite «usuario:clave@» (routers y NAS) y el punto final del nombre completo.
const LOCAL_RE = '^https?://([^/@]*@)?(localhost|127\\.[0-9.]+|10\\.[0-9.]+|192\\.168\\.[0-9.]+|172\\.(1[6-9]|2[0-9]|3[01])\\.[0-9.]+|\\[::1\\]|[^/:@]+\\.local)\\.?(:[0-9]+)?(/|$)';
const blockedPage = (q) => ({ type: 'redirect', redirect: { extensionPath: '/blocked.html' + q } });

// Reglas por `requestDomains` y no por expresión regular: el navegador compara con el servidor ya interpretado, así que
// valen con «usuario@», con puerto y con el punto final («sitio.com.»), cubren los subdominios y no gastan el cupo de 1000
// reglas regex (pasado ese cupo el navegador rechazaba todo y no se bloqueaba nada).
const PER_SITE = 1500;      // dominios con regla propia (la página de bloqueo dice cuál era)
const BATCH = 1000;         // dominios por regla en el exceso: la app limita las listas a 300, pero un config.json editado a mano no
function domainRules(list, firstId, priority, actionFor) {
  const rules = list.slice(0, PER_SITE).map((d, i) => ({
    id: firstId + i, priority, action: actionFor(d), condition: { requestDomains: [d], resourceTypes: ['main_frame'] }
  }));
  for (let i = PER_SITE; i < list.length; i += BATCH) {
    rules.push({
      id: firstId + rules.length, priority, action: actionFor(''),
      condition: { requestDomains: list.slice(i, i + BATCH), resourceTypes: ['main_frame'] }
    });
  }
  return rules;
}

// web = { modo: 'block' | 'allow', dominios, permitidos } tal como lo manda la app.
//  - block: se redirigen los dominios de la lista, salvo las excepciones.
//  - allow: se redirige TODO sitio web salvo los permitidos y la red local (reglas «allow» de mayor prioridad).
function buildRules(web) {
  const allowed = [...new Set((web.permitidos || []).map(domain).filter(Boolean))];
  if (web.modo === 'allow') {
    return [{
      id: CATCH_ID, priority: 1, action: blockedPage('?modo=allow'),
      condition: { regexFilter: '^https?://', resourceTypes: ['main_frame'] }
    }, {
      id: LOCAL_ID, priority: 2, action: { type: 'allow' },
      condition: { regexFilter: LOCAL_RE, resourceTypes: ['main_frame'] }
    }].concat(domainRules(allowed, ALLOW_BASE, 2, () => ({ type: 'allow' })));
  }
  // Las excepciones valen también para subdominios («music.youtube.com» abre aunque «youtube.com» esté bloqueado).
  const blocked = [...new Set((web.dominios || []).map(domain).filter(d => d && !allowed.includes(d)))];
  return domainRules(blocked, BLOCK_BASE, 1, d => blockedPage(d ? '?site=' + encodeURIComponent(d) : ''))
    .concat(domainRules(allowed, ALLOW_BASE, 2, () => ({ type: 'allow' })));
}
async function applyRules(web) {
  const old = await chrome.declarativeNetRequest.getDynamicRules();
  await chrome.declarativeNetRequest.updateDynamicRules({ removeRuleIds: old.map(r => r.id), addRules: buildRules(web) });
}

// Versiones anteriores guardaban aquí sus propias listas: se pasan una vez a la app y se limpia lo que ya no se usa.
async function migrateLegacy() {
  const old = await chrome.storage.local.get(['domains', 'allowlist', 'migrated']);
  if (old.migrated) return;
  if ((old.domains && old.domains.length) || (old.allowlist && old.allowlist.length)) {
    const res = await postApp('/sitios', { importar: old.domains || [], permitidos: old.allowlist || [] });
    if (!res) return;                                   // la app no está abierta: se reintenta en el próximo ciclo
  }
  await chrome.storage.local.remove(['domains', 'allowlist', 'rewards', 'seenSessions', 'lastCancelId', 'lastCompletionToken',
    'lastExecution', 'lastMusicKey', 'musicByMode', 'musicAutoStart', 'musicAutoStop', 'musicVolume', 'musicPlaying',
    'musicCurrent', 'categories', 'espUrl', 'blockMode', 'suspendUntil', 'notifyEarlyStop', 'notifyDisconnect',
    'deviceWasOnline', 'stateSource', 'lastTrophySync', 'theme', 'palette', 'customThemes']);
  await chrome.storage.local.set({ migrated: true });
}

// Una sola consulta a la vez: dos actualizaciones simultáneas de reglas chocarían por los mismos ids.
let _polling = null;
function poll() {
  if (!_polling) _polling = pollOnce().catch(() => {}).finally(() => { _polling = null; });
  return _polling;
}
// Chrome limita las alarmas de extensiones empaquetadas a 30 s: se consulta también al abrir o cambiar de pestaña
// (como mucho cada 3 s) para que el bloqueo web empiece y termine casi a la vez que la sesión.
let _lastKick = 0;
function kick() { if (Date.now() - _lastKick > 3000) { _lastKick = Date.now(); poll(); } }
chrome.tabs.onUpdated.addListener((_id, info) => { if (info.status === 'loading') kick(); });
chrome.tabs.onActivated.addListener(kick);

async function pollOnce() {
  const st = await getState();
  const cur = await chrome.storage.local.get({ appPort: DEFAULT_PORT });
  await chrome.storage.local.set({ lastState: st, lastPoll: Date.now(),
    portLock: st && st.ejecutando ? cur.appPort : null });      // puerto con el que se conectó durante la sesión
  const web = st && st.web;
  if (web && web.bloquear) await applyRules(web);
  else await clearRules();                              // sin app o sin sesión: nada se bloquea
  await chrome.action.setBadgeText({ text: web && web.bloquear ? '●' : '' });
  await chrome.action.setBadgeBackgroundColor({ color: '#5b5bd6' });
  if (st) await migrateLegacy();
}

function schedule() { chrome.alarms.create('poll', { periodInMinutes: 0.1 }); }
chrome.runtime.onInstalled.addListener(() => { schedule(); poll(); });
chrome.runtime.onStartup.addListener(() => { schedule(); poll(); });
chrome.alarms.onAlarm.addListener(a => { if (a.name === 'poll') poll(); });
chrome.runtime.onMessage.addListener((m, _s, send) => { if (m === 'poll') { poll().then(() => send(true)); return true; } });

// Defensa extra: si durante una sesión alguien cambia el puerto (p. ej. desde una página de opciones que ya estaba
// abierta), se restituye el que funcionaba, para no soltar el bloqueo.
chrome.storage.onChanged.addListener(async (ch, area) => {
  if (area !== 'local' || !ch.appPort) return;
  const { portLock, lastPoll } = await chrome.storage.local.get(['portLock', 'lastPoll']);
  if (portLock && Date.now() - (lastPoll || 0) < 90000 && ch.appPort.newValue !== portLock) {
    await chrome.storage.local.set({ appPort: portLock });
  }
});
