// Comandos de lanzador (funciones puras): sin navegador ni React.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  LAUNCHERS,
  commandsFor,
  clientCommandsFor,
  hookUrl,
  normalizeHubUrl,
  safeUrl,
  loadHubUrl,
  saveHubUrl,
} from '#src/modules/launchers/lib/launchers.js';
import { nextTabIndex } from '#src/shared/lib/tabs.js';

const KEY = 'ck_AbC123xyz';
const base = { url: 'http://hub.example.lan:8088', key: KEY, game: 'juego-1a2b3c4d', device: 'mi-pc' };
const main = (l, o = {}) => commandsFor(l, { ...base, ...o })[0].text;
const CURL = `curl -fsS -m 60 --retry 3 -X POST -H "Authorization: Bearer ${KEY}" "http://hub.example.lan:8088/api/hook/juego-1a2b3c4d/opened?device=mi-pc"`;

test('lanzadores en orden', () => assert.deepEqual(LAUNCHERS, ['steam', 'lutris', 'heroic', 'other']));

test('Steam: curl + "; %command%" en una sola línea', () => {
  assert.equal(main('steam'), `${CURL}; %command%`);
  assert.ok(!main('steam').includes('\n'));
});

const SCRIPT = `#!/bin/sh\n/usr/bin/${CURL} || true`;

test('Lutris y Heroic: script ejecutable (shebang, /usr/bin/curl, || true), no un curl suelto', () => {
  for (const l of ['lutris', 'heroic']) {
    assert.equal(main(l), SCRIPT, l);
    const lines = main(l).split('\n');
    assert.equal(lines.length, 2, l);
    assert.equal(lines[0], '#!/bin/sh');
    assert.ok(lines[1].startsWith('/usr/bin/curl -fsS -m 60 --retry 3 -X POST') && lines[1].endsWith(' || true'), l);
    assert.equal(commandsFor(l, base).length, 1);
  }
});

test('%command% solo en Steam', () => {
  for (const l of LAUNCHERS)
    for (const c of commandsFor(l, base)) assert.equal(c.text.includes('%command%'), l === 'steam', `${l}/${c.id}`);
});

test('Lutris y Heroic: el script lleva la URL codificada y la key una sola vez', () => {
  const o = { game: 'a$b`c!d\'e(f)*g\\h "x"', device: 'PC & más' };
  for (const l of ['lutris', 'heroic']) {
    const t = main(l, o);
    assert.ok(t.includes(hookUrl({ ...base, ...o })), l);
    assert.ok(!/[$`!'()*\\]/.test(t.split('/api/hook/')[1]), l);
    assert.equal(t.split(KEY).length - 1, 1, l);
    assert.equal(commandsFor(l, { ...base, url: 'http://h" ; x' }), null);
  }
});

test('Otros en Linux (o sin os): un solo curl, sin «|| true» ni script', () => {
  for (const os of ['linux', undefined]) assert.deepEqual(commandsFor('other', { ...base, os }), [{ id: 'main', text: CURL }], String(os));
});

test('Otros en Windows: PowerShell 5.1 y alternativa curl.exe', () => {
  const [ps, cx, ...rest] = commandsFor('other', { ...base, os: 'windows' });
  assert.equal(rest.length, 0);
  assert.equal(ps.id, 'powershell');
  assert.equal(
    ps.text,
    `Invoke-WebRequest -Method Post -Uri "http://hub.example.lan:8088/api/hook/juego-1a2b3c4d/opened?device=mi-pc" -Headers @{Authorization='Bearer ${KEY}'} -TimeoutSec 60 -UseBasicParsing`,
  );
  assert.equal(cx.id, 'curl');
  assert.equal(cx.text, `curl.exe${CURL.slice('curl'.length)}`);
});

test('la key aparece exactamente una vez en cada comando', () => {
  for (const l of LAUNCHERS) for (const c of commandsFor(l, base)) assert.equal(c.text.split(KEY).length - 1, 1, `${l}/${c.id}`);
});

test('id y dispositivo con espacios, &, comillas y unicode van codificados', () => {
  const o = { game: 'Mi Juego & "Co" ñ', device: 'PC "sala" & más?=#' };
  const u = hookUrl({ ...base, ...o });
  assert.equal(
    u,
    'http://hub.example.lan:8088/api/hook/Mi%20Juego%20%26%20%22Co%22%20%C3%B1/opened?device=PC%20%22sala%22%20%26%20m%C3%A1s%3F%3D%23',
  );
  for (const l of LAUNCHERS)
    for (const c of commandsFor(l, { ...base, ...o })) {
      assert.ok(c.text.includes(u), `${l}/${c.id}`);
      assert.ok(!/[ñá]/.test(c.text));
    }
});

test('caracteres que el shell interpreta dentro de comillas también se codifican', () => {
  const u = hookUrl({ ...base, game: "a$b`c!d'e(f)*g\\h", device: 'x' });
  assert.ok(!/[$`!'()*\\]/.test(u.split('/api/hook/')[1]), u);
});

test('URL del hub: se normaliza y se rechaza lo peligroso', () => {
  assert.equal(normalizeHubUrl(' https://hub.example.com/ '), 'https://hub.example.com');
  assert.equal(normalizeHubUrl('http://h:8088//'), 'http://h:8088');
  assert.equal(normalizeHubUrl('https://h/prefijo/'), 'https://h/prefijo');
  for (const bad of ['', 'ftp://h', 'h:8088', 'http://h" ; rm -rf ~ #', 'http://h$(x)', 'http://h`x`', 'http://h x', 'http://h\\x'])
    assert.equal(normalizeHubUrl(bad), null, bad);
  assert.equal(commandsFor('steam', { ...base, url: 'http://h" ; x' }), null);
});

test('URL del hub: valores parciales al escribir no lanzan (safeUrl / normalizeHubUrl)', () => {
  for (const v of ['', 'h', 'http:', 'http://', 'http://127', '   ', 'ftp://x', 'http://:', 'http://[', 'http://:80', null, undefined]) {
    assert.doesNotThrow(() => safeUrl(v), String(v));
    assert.doesNotThrow(() => normalizeHubUrl(v), String(v));
  }
  for (const v of ['http://:', 'http://[', 'http://:80', 'http://', '', 'ftp://x']) assert.equal(normalizeHubUrl(v), null, v);
  assert.equal(safeUrl('http://'), null);
  assert.equal(safeUrl('http://h:8088').hostname, 'h');
  assert.equal(normalizeHubUrl('http://127'), 'http://127');
  assert.equal(normalizeHubUrl('http://127.0.0.1:8088/'), 'http://127.0.0.1:8088');
});

test('URL recordada: localStorage con try/catch', () => {
  const mem = new Map();
  const st = { getItem: (k) => mem.get(k) ?? null, setItem: (k, v) => mem.set(k, v) };
  assert.equal(loadHubUrl(st, 'http://def'), 'http://def');
  saveHubUrl(st, 'http://otra:1');
  assert.equal(loadHubUrl(st, 'http://def'), 'http://otra:1');
  const boom = {
    getItem() {
      throw new Error('x');
    },
    setItem() {
      throw new Error('x');
    },
  };
  assert.equal(loadHubUrl(boom, 'http://def'), 'http://def');
  assert.doesNotThrow(() => saveHubUrl(boom, 'u'));
  assert.equal(loadHubUrl(null, 'http://def'), 'http://def');
  assert.doesNotThrow(() => saveHubUrl(null, 'u'));
});

test('teclado de pestañas: flechas con vuelta, Inicio y Fin', () => {
  assert.equal(nextTabIndex(4, 0, 'ArrowRight'), 1);
  assert.equal(nextTabIndex(4, 3, 'ArrowRight'), 0);
  assert.equal(nextTabIndex(4, 0, 'ArrowLeft'), 3);
  assert.equal(nextTabIndex(4, 2, 'ArrowLeft'), 1);
  assert.equal(nextTabIndex(4, 2, 'Home'), 0);
  assert.equal(nextTabIndex(4, 1, 'End'), 3);
  assert.equal(nextTabIndex(4, 1, 'a'), null);
});

// ---- checkpoint-client (sin URL ni key: el cliente ya está vinculado)
const cmain = (l, game) => clientCommandsFor(l, { game })[0].text;

test('cliente: Steam usa «run <juego> -- %command%»', () => {
  assert.deepEqual(clientCommandsFor('steam', { game: 'juego-1a2b3c4d' }), [
    { id: 'main', text: 'checkpoint-client run juego-1a2b3c4d -- %command%' },
  ]);
});

test('cliente: Lutris y Heroic usan «run <juego> --» como prefijo o envoltorio', () => {
  for (const l of ['lutris', 'heroic'])
    assert.deepEqual(
      clientCommandsFor(l, { game: 'juego-1a2b3c4d' }),
      [{ id: 'main', text: 'checkpoint-client run juego-1a2b3c4d --' }],
      l,
    );
});

test('cliente: Otros da «sync <juego>» como script previo y posterior (Windows y Linux)', () => {
  for (const os of ['windows', 'linux', undefined])
    assert.deepEqual(clientCommandsFor('other', { game: 'juego-1a2b3c4d', os }), [
      { id: 'pre', text: 'checkpoint-client sync juego-1a2b3c4d' },
      { id: 'post', text: 'checkpoint-client sync juego-1a2b3c4d' },
    ]);
});

test('cliente: lanzador desconocido da lista vacía', () => assert.deepEqual(clientCommandsFor('otro', { game: 'x' }), []));

test('cliente: nunca lleva Authorization, key ni URL', () => {
  for (const l of LAUNCHERS)
    for (const c of clientCommandsFor(l, { ...base })) {
      assert.ok(!/Authorization|Bearer|curl|http/i.test(c.text), `${l}/${c.id}`);
      assert.ok(!c.text.includes(KEY), `${l}/${c.id}`);
    }
});

test('cliente: juego con espacios o comillas se entrecomilla para sh (Steam, Lutris, Heroic)', () => {
  assert.equal(cmain('steam', 'Mi Juego'), "checkpoint-client run 'Mi Juego' -- %command%");
  assert.equal(cmain('lutris', "It's $HOME `x`"), "checkpoint-client run 'It'\\''s $HOME `x`' --");
  assert.equal(cmain('heroic', 'a"b; rm -rf ~'), "checkpoint-client run 'a\"b; rm -rf ~' --");
  assert.equal(cmain('steam', ''), "checkpoint-client run '' -- %command%");
});

test('cliente: juego con espacios o comillas se entrecomilla para PowerShell (comillas simples duplicadas)', () => {
  const t = clientCommandsFor('other', { game: "It's $x `y` \u2018z\u2019", os: 'windows' });
  for (const c of t) assert.equal(c.text, "checkpoint-client sync 'It''s $x `y` \u2018\u2018z\u2019\u2019'", c.id);
  assert.equal(clientCommandsFor('other', { game: 'Mi Juego', os: 'windows' })[0].text, "checkpoint-client sync 'Mi Juego'");
  // fuera de Windows, comillas de sh
  for (const c of clientCommandsFor('other', { game: "It's", os: 'linux' }))
    assert.equal(c.text, "checkpoint-client sync 'It'\\''s'", c.id);
});

test('cliente: Otros en Windows entrecomilla lo que PowerShell interpretaría (@ splatting, coma = array)', () => {
  for (const [game, quoted] of [
    ['@juego', "'@juego'"],
    ['a,b', "'a,b'"],
    ['a:b', "'a:b'"],
    ['a%b', "'a%b'"],
    ['a/b', "'a/b'"],
    ['juego-1_a.2', 'juego-1_a.2'],
  ])
    assert.equal(clientCommandsFor('other', { game, os: 'windows' })[0].text, `checkpoint-client sync ${quoted}`, game);
});

test('cliente: Steam en Windows entrecomilla con comillas dobles (CommandLineToArgvW); en Linux, comillas simples', () => {
  const steam = (game, os) => clientCommandsFor('steam', { game, os })[0].text;
  const cmd = (q) => `checkpoint-client run ${q} -- %command%`;
  assert.equal(steam('juego-1_a.2', 'windows'), cmd('juego-1_a.2'));
  assert.equal(steam('mi juego', 'windows'), cmd('"mi juego"'));
  assert.equal(steam('a"b', 'windows'), cmd('"a\\"b"'));
  assert.equal(steam('a b\\', 'windows'), cmd('"a b\\\\"'));
  assert.equal(steam('a\\"b', 'windows'), cmd('"a\\\\\\"b"'));
  assert.equal(steam('50%', 'windows'), cmd('"50%"'));
  assert.equal(steam('mi juego', 'linux'), cmd("'mi juego'"));
  assert.equal(steam('mi juego'), cmd("'mi juego'"));
  assert.equal(clientCommandsFor('lutris', { game: 'mi juego', os: 'windows' })[0].text, "checkpoint-client run 'mi juego' --");
});

test('Steam en Windows por API: sin orden (hace falta el cliente), con URL válida o sin ella', () => {
  assert.deepEqual(commandsFor('steam', { os: 'windows' }), []);
  assert.deepEqual(commandsFor('steam', { ...base, os: 'windows' }), []);
  assert.equal(main('steam', { os: 'linux' }), `${CURL}; %command%`);
});
