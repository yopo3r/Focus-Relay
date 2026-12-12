// Pruebas de las reglas de bloqueo (background.js) sin navegador: `node --test extension/tests`.
// Verificadas además en un Chromium real con tools/e2e/extension_rules.py (userinfo, punto final, IDN, 12 000 dominios…).
const test = require('node:test');
const assert = require('node:assert');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

// background.js registra oyentes de chrome.* al cargarse: un doble que acepta cualquier llamada basta para leer sus funciones.
const quiet = new Proxy(function () {}, { get: () => quiet, apply: () => quiet });
const code = fs.readFileSync(path.join(__dirname, '..', 'background.js'), 'utf8');
const sandbox = { chrome: quiet, URL, console };
vm.createContext(sandbox);
const lib = vm.runInContext(code + '\n;({ buildRules, domain, LOCAL_RE, PER_SITE, BATCH })', sandbox);
const { domain, LOCAL_RE, PER_SITE, BATCH } = lib;
const buildRules = w => JSON.parse(JSON.stringify(lib.buildRules(w)));       // copia del otro «realm» de vm: así deepStrictEqual compara bien

const web = (modo, dominios, permitidos) => ({ modo, dominios, permitidos });
const doms = n => Array.from({ length: n }, (_, i) => `sitio${i}.example`);
const ids = rules => rules.map(r => r.id);

test('domain() deja el nombre tal como lo ve el navegador', () => {
  assert.strictEqual(domain('https://www.YouTube.com/watch?v=1'), 'youtube.com');
  assert.strictEqual(domain('youtube.com.'), 'youtube.com');
  assert.strictEqual(domain('m.youtube.com:8443/x'), 'm.youtube.com');
  assert.strictEqual(domain('olé.com'), 'xn--ol-cja.com');                 // IDN → punycode
});

test('domain() descarta lo que no es un nombre de dominio, en vez de dejar que el navegador rechace todas las reglas', () => {
  for (const bad of ['', '   ', 'localhost', 'a b.com', 'ex%ample.com', '.com', 'a..com', '-a.com', 'a-.com', '[::1]', 'http://']) {
    assert.strictEqual(domain(bad), '', JSON.stringify(bad));
  }
});

test('modo bloquear: una regla por dominio con requestDomains (nunca regex) y las excepciones ganan', () => {
  const rules = buildRules(web('block', ['youtube.com', 'x.com', 'music.youtube.com'], ['music.youtube.com']));
  assert.strictEqual(rules.length, 3);                                     // music.youtube.com pasa de bloqueado a excepción
  assert.ok(rules.every(r => !('regexFilter' in r.condition)));
  assert.ok(rules.every(r => r.condition.resourceTypes.join() === 'main_frame'));
  const block = rules.filter(r => r.action.type === 'redirect');
  const allow = rules.filter(r => r.action.type === 'allow');
  assert.deepStrictEqual(block.map(r => r.condition.requestDomains), [['youtube.com'], ['x.com']]);
  assert.deepStrictEqual(allow.map(r => r.condition.requestDomains), [['music.youtube.com']]);
  assert.strictEqual(block[0].action.redirect.extensionPath, '/blocked.html?site=youtube.com');
  assert.ok(block.every(r => r.priority === 1) && allow.every(r => r.priority === 2));
});

test('los ids de las listas no se pisan, ni con las listas llenas', () => {
  for (const n of [1, 300, 1500, 1501, 4000]) {
    const block = buildRules(web('block', doms(n), doms(n).map(d => 'a.' + d)));
    assert.strictEqual(new Set(ids(block)).size, block.length, `block ${n}`);
    const allow = buildRules(web('allow', [], doms(n)));
    assert.strictEqual(new Set(ids(allow)).size, allow.length, `allow ${n}`);
    assert.ok(ids(block).concat(ids(allow)).every(i => Number.isInteger(i) && i > 0));
  }
});

test('modo solo permitidos: bloquea todo salvo los permitidos y la red local, con solo dos reglas regex', () => {
  const rules = buildRules(web('allow', ['youtube.com'], ['uchile.cl', 'www.uchile.cl', 'u-chile.cl']));
  assert.strictEqual(rules.filter(r => r.condition.regexFilter).length, 2);
  const [all, local, ...ok] = rules;
  assert.strictEqual(all.action.type, 'redirect');
  assert.strictEqual(all.action.redirect.extensionPath, '/blocked.html?modo=allow');
  assert.strictEqual(local.action.type, 'allow');
  assert.ok(local.priority > all.priority);
  assert.deepStrictEqual(ok.map(r => r.condition.requestDomains[0]), ['uchile.cl', 'u-chile.cl']);      // «www.» se quita y no se repite
  assert.ok(ok.every(r => r.action.type === 'allow' && r.priority > all.priority));
});

test('una lista enorme no se rechaza: el exceso va en reglas por lotes y no se pierde ningún dominio', () => {
  const list = doms(12000);
  const rules = buildRules(web('block', list, []));
  assert.ok(rules.length < 1600, `${rules.length} reglas`);
  assert.strictEqual(rules.filter(r => r.condition.regexFilter).length, 0);   // el cupo regex del navegador es de 1000
  assert.ok(rules.every(r => r.condition.requestDomains.length <= BATCH));
  assert.deepStrictEqual(rules.flatMap(r => r.condition.requestDomains), list);
  assert.ok(rules.slice(0, PER_SITE).every(r => r.action.redirect.extensionPath.includes('?site=')));
  assert.ok(rules.slice(PER_SITE).every(r => r.action.redirect.extensionPath === '/blocked.html'));
});

test('un dominio inválido en la lista se ignora y el resto sigue bloqueándose', () => {
  const rules = buildRules(web('block', ['ex%ample.com', 'youtube.com', '', 'a b.com'], ['!!.com']));
  assert.deepStrictEqual(rules.map(r => r.condition.requestDomains[0]), ['youtube.com']);
});

test('LOCAL_RE: red local sí (con usuario, puerto o punto final), nombres que solo lo parecen no', () => {
  const re = new RegExp(LOCAL_RE);
  for (const u of ['http://localhost/', 'http://localhost:8080/x', 'http://127.0.0.1:8765/estado', 'http://192.168.1.50/',
    'http://10.0.0.5:3000/', 'http://172.16.0.1/', 'http://172.31.255.1/', 'http://printer.local/', 'http://[::1]:3000/',
    'http://admin:admin@192.168.0.1/', 'http://localhost./', 'http://evil.com@localhost/', 'http://user@printer.local:631/',
    'https://nas.local']) assert.ok(re.test(u), u);
  for (const u of ['https://youtube.com/', 'http://172.32.0.1/', 'http://172.15.0.1/', 'http://localhost.evil.com/',
    'http://192.168.1.50.evil.com/', 'http://10.evil.com/', 'http://evil.com/x.local', 'http://localhost@evil.com/',
    'http://notlocal.com/', 'http://a.local.evil.com/', 'ftp://localhost/']) assert.ok(!re.test(u), u);
});
