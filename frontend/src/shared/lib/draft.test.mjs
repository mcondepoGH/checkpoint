// Test sin dependencias: `node --test test/` (Node >= 18). Cubre el borrador de Configuración y los nombres visibles.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import { readFlat } from '../../../test/helpers/source.mjs';
import { baseKeyOf, blankGame, fromConfig, hasChanges, localErrors, pruneAppids, toConfig } from '#src/shared/lib/draft.js';

const isDirty = (draft, config, runtime) => hasChanges(JSON.stringify(toConfig(draft)), baseKeyOf(config), localErrors(draft, runtime));
import { labelOf } from '#src/shared/lib/names.js';

// Lo que devuelve /api/config para un config.yaml LEGADO (claves por nombre, sin `name`): el backend lo
// normaliza a ids, con el nombre antiguo en `name`.
const LEGACY = {
  max_versions: 20,
  devices: {
    pc: { name: 'pc', host: '10.0.0.1', user: 'u', os: 'windows', port: 22 },
    laptop: { name: 'laptop', host: '10.0.0.2', user: 'u', os: 'linux', port: 22 },
  },
  games: {
    'Mi-Juego-82542a10': {
      name: 'Mi Juego',
      devices: ['pc', 'laptop'],
      paths: { pc: 'C:/Saves', laptop: '/home/usuario/saves' },
      process: 'juego.exe',
      keep_versions: 3,
      on_conflict: 'skip',
    },
  },
};
// Formato NUEVO (ids estables).
const NEW = {
  max_versions: 5,
  devices: {
    'pc-1a2b3c4d': { name: 'Mi PC', host: '10.0.0.1', user: 'u', os: 'windows', port: 2222 },
    'laptop-5e6f7a8b': { name: 'Portátil', host: '10.0.0.2', user: 'u', os: 'linux', port: 22 },
  },
  games: {
    'zelda-0a1b2c3d': {
      name: 'Zelda',
      devices: ['pc-1a2b3c4d', 'laptop-5e6f7a8b'],
      paths: { 'pc-1a2b3c4d': 'C:/z', 'laptop-5e6f7a8b': '/home/usuario/z' },
    },
  },
};
const EMPTY = { max_versions: 20, devices: {}, games: {} };

for (const [label, cfg] of [
  ['legado', LEGACY],
  ['nuevo', NEW],
]) {
  test(`sin cambios no hay pendientes (${label})`, () => {
    const d = fromConfig(cfg);
    assert.equal(isDirty(d, cfg), false);
    // el formulario reenvía exactamente la config cargada (mismos ids, nombres y valores)
    assert.deepEqual(toConfig(d), cfg);
  });

  test(`editar cualquier campo marca cambios (${label})`, () => {
    const edits = [
      (d) => {
        d.maxVersions = '7';
      },
      (d) => {
        d.devices[0].name += ' 2';
      }, // renombrar
      (d) => {
        d.devices[0].host = '10.9.9.9';
      },
      (d) => {
        d.devices[0].port = '2200';
      },
      (d) => {
        d.devices[0].os = d.devices[0].os === 'linux' ? 'windows' : 'linux';
      },
      (d) => {
        d.games[0].name += ' 2';
      }, // renombrar
      (d) => {
        d.games[0].pathA += 'x';
      },
      (d) => {
        d.games[0].process = 'otro.exe';
      },
      (d) => {
        d.games[0].keep = '9';
      },
      (d) => {
        d.games[0].onConflict = 'hub';
      },
      (d) => {
        d.games.pop();
      },
    ];
    for (const [i, edit] of edits.entries()) {
      const d = fromConfig(cfg);
      edit(d);
      assert.equal(isDirty(d, cfg), true, `edición ${i}`);
    }
  });

  test(`renombrar no cambia el id (${label})`, () => {
    const d = fromConfig(cfg);
    const [gid] = Object.keys(cfg.games);
    d.games[0].name = 'Otro nombre';
    assert.deepEqual(Object.keys(toConfig(d).games), [gid]);
  });
}

test('borrador vacío previo a la carga no cuenta como cambios al llegar la config', () => {
  // La config llega con un borrador aún vacío: ese borrador es de otra versión, no una edición del usuario.
  const stale = fromConfig(EMPTY);
  assert.equal(isDirty(stale, LEGACY), true, 'comparación cruzada sí difiere (por eso hay que reiniciar el borrador en el render)');
  assert.equal(isDirty(fromConfig(LEGACY), LEGACY), false);
});

test(
  'la config real normalizada por el backend (si existe copia local de prueba) no tiene cambios',
  { skip: !process.env.CHECKPOINT_TEST_CONFIG_JSON },
  () => {
    const cfg = JSON.parse(fs.readFileSync(process.env.CHECKPOINT_TEST_CONFIG_JSON, 'utf8'));
    assert.equal(isDirty(fromConfig(cfg), cfg), false);
    assert.equal(baseKeyOf(cfg), JSON.stringify(toConfig(fromConfig(cfg))));
  },
);

test('labelOf muestra el nombre, nunca el id', () => {
  assert.equal(labelOf(LEGACY.games, 'Mi-Juego-82542a10'), 'Mi Juego');
  assert.equal(labelOf(LEGACY.devices, 'pc'), 'pc');
  assert.equal(labelOf(NEW.devices, 'pc-1a2b3c4d'), 'Mi PC');
  assert.equal(labelOf({ x: { name: '  ' } }, 'x'), 'x'); // sin nombre: el id como último recurso
  assert.equal(labelOf(undefined, 'x'), 'x');
});

test('las pantallas no pintan ids de juego como título', () => {
  const src = (f) => readFlat(new URL(`../../../src/${f}`, import.meta.url));
  assert.match(
    src('modules/sync/SyncPage.jsx'),
    /isSoloCheckpoint\(config\.games\[g\]\)[\s\S]*sync\.solo\.label[\s\S]*<\/h3>/,
    'la etiqueta va dentro del h3 de la cabecera',
  );
  assert.match(src('modules/versions/VersionsPage.jsx'), /labelOf\(config\.games, g\)/);
});

test('Configuración reinicia el borrador durante el render, no en un efecto', () => {
  // En un efecto, el primer render tras cargar compara el borrador vacío con la config nueva y marca
  // "Cambios sin guardar" (y avisa a App con onDirty(true)) sin que el usuario toque nada.
  const src = fs.readFileSync(new URL('../../../src/shared/hooks/useConfigDraft.js', import.meta.url), 'utf8');
  assert.doesNotMatch(src, /useEffect\(\(\) => \{ setDraft\(fromConfig/);
  assert.match(src, /if \(draftVersion !== loaded\.version\) \{/);
});

test('hasChanges: borrador distinto o errores locales', async () => {
  const { hasChanges } = await import('#src/shared/lib/draft.js');
  assert.equal(hasChanges('a', 'a', {}), false);
  assert.equal(hasChanges('a', 'b', {}), true);
  assert.equal(hasChanges('a', 'a', { x: 'err' }), true);
});

test('errorsFor traduce {code,params} con el traductor y deja pasar texto antiguo', async () => {
  const { errorsFor } = await import('#src/shared/lib/draft.js');
  const tr = (v) => (typeof v === 'string' ? v : `T(${v.code})`);
  const errs = {
    'games.g': { code: 'a', params: {} },
    'games.g.paths.pc': { code: 'b', params: {} },
    'games.g.name': 'viejo',
    'games.h.name': 'otro',
  };
  assert.deepEqual(errorsFor(errs, 'games.g', tr), { '': 'T(a)', 'paths.pc': 'T(b)', name: 'viejo' });
  assert.deepEqual(errorsFor({ 'x.y': 'z' }, 'x'), { y: 'z' });
});

// ---- juegos de un solo dispositivo («solo checkpoint») ----
import { isSoloCheckpoint, removeDevice } from '#src/shared/lib/draft.js';

const SOLO = {
  max_versions: 20,
  devices: { 'pc-1a2b3c4d': { name: 'Mi PC', host: '10.0.0.1', user: 'u', os: 'windows', port: 22 } },
  games: { 'zelda-0a1b2c3d': { name: 'Zelda', devices: ['pc-1a2b3c4d'], paths: { 'pc-1a2b3c4d': 'C:/z' } } },
};

test('un juego de un dispositivo: sin cambios y toConfig envía un solo dispositivo y su ruta', () => {
  const d = fromConfig(SOLO);
  assert.equal(d.games[0].b, '');
  assert.equal(isDirty(d, SOLO), false);
  assert.deepEqual(toConfig(d).games['zelda-0a1b2c3d'].devices, ['pc-1a2b3c4d']);
  assert.deepEqual(toConfig(d).games['zelda-0a1b2c3d'].paths, { 'pc-1a2b3c4d': 'C:/z' });
});

test('añadir y quitar el dispositivo 2 cambia entre uno y dos dispositivos', () => {
  const two = {
    ...SOLO,
    devices: { ...SOLO.devices, 'laptop-5e6f7a8b': { name: 'Portátil', host: '10.0.0.2', user: 'u', os: 'linux', port: 22 } },
  };
  const d = fromConfig(two);
  const g = d.games[0];
  const con2 = { ...d, games: [{ ...g, b: 'laptop-5e6f7a8b', pathB: '/home/usuario/z' }] };
  const out = toConfig(con2).games['zelda-0a1b2c3d'];
  assert.deepEqual(out.devices, ['pc-1a2b3c4d', 'laptop-5e6f7a8b']);
  assert.deepEqual(out.paths, { 'pc-1a2b3c4d': 'C:/z', 'laptop-5e6f7a8b': '/home/usuario/z' });
  const sin2 = { ...con2, games: [{ ...con2.games[0], b: '' }] }; // pathB residual no se envía
  const o1 = toConfig(sin2).games['zelda-0a1b2c3d'];
  assert.deepEqual(o1.devices, ['pc-1a2b3c4d']);
  assert.deepEqual(o1.paths, { 'pc-1a2b3c4d': 'C:/z' });
});

test('sin dispositivo 1 se envía [""] (el backend marca devices.0) y quitar el dispositivo 2 deja el juego solo', () => {
  const d = fromConfig(SOLO);
  assert.deepEqual(toConfig({ ...d, games: [{ ...d.games[0], a: '' }] }).games['zelda-0a1b2c3d'].devices, ['']);
  const two = fromConfig({
    ...SOLO,
    devices: { ...SOLO.devices, 'l-1': { name: 'L', host: 'h', user: 'u', os: 'linux', port: 22 } },
    games: { 'z-1': { name: 'Z', devices: ['pc-1a2b3c4d', 'l-1'], paths: { 'pc-1a2b3c4d': 'C:/z', 'l-1': '/z' } } },
  });
  const r = removeDevice(two, 'l-1');
  assert.deepEqual(toConfig(r).games['z-1'].devices, ['pc-1a2b3c4d']);
});

test('isSoloCheckpoint: solo con un dispositivo en la config guardada', () => {
  assert.equal(isSoloCheckpoint(SOLO.games['zelda-0a1b2c3d']), true);
  assert.equal(isSoloCheckpoint(NEW.games['zelda-0a1b2c3d']), false);
  assert.equal(isSoloCheckpoint(undefined), false);
});

test('Settings pide al menos un dispositivo y Sync pinta la etiqueta Solo checkpoint', () => {
  const src = (f) => fs.readFileSync(new URL(`../../../src/${f}`, import.meta.url), 'utf8');
  const st = src('modules/library/components/LibraryPanel/LibraryPanel.jsx');
  assert.match(st, /needOne/);
  assert.doesNotMatch(st, /needTwo/);
  assert.equal((st.match(/\.filter\(\(d\) => d\.name\)\.length < 1/g) || []).length, 1);
  assert.ok((st.match(/noNamed/g) || []).length >= 3, 'el aviso y el botón de añadir juego usan la misma condición');
  assert.match(
    src('modules/sync/SyncPage.jsx'),
    /isSoloCheckpoint\(config\.games\[g\]\)[\s\S]*sync\.solo\.label[\s\S]*<\/h3>/,
    'la etiqueta va en el h3 de la cabecera',
  );
});

// ---- juego desactivado ----
test('enabled: config sin el campo carga como activo y no se envía; false se envía; true no', () => {
  const d = fromConfig(LEGACY);
  assert.equal(d.games[0].enabled, true);
  assert.ok(!('enabled' in toConfig(d).games['Mi-Juego-82542a10']));
  const off = { ...LEGACY, games: { 'Mi-Juego-82542a10': { ...LEGACY.games['Mi-Juego-82542a10'], enabled: false } } };
  const doff = fromConfig(off);
  assert.equal(doff.games[0].enabled, false);
  assert.equal(toConfig(doff).games['Mi-Juego-82542a10'].enabled, false);
  assert.equal(isDirty(doff, off), false, 'config con enabled:false cargada sin tocar: sin cambios');
  assert.equal(isDirty(fromConfig(LEGACY), LEGACY), false);
});

test('enabled: alternar el interruptor marca cambios en ambos sentidos', () => {
  const d = fromConfig(LEGACY);
  d.games[0].enabled = false;
  assert.equal(isDirty(d, LEGACY), true);
  const off = { ...LEGACY, games: { 'Mi-Juego-82542a10': { ...LEGACY.games['Mi-Juego-82542a10'], enabled: false } } };
  const back = fromConfig(off);
  back.games[0].enabled = true;
  assert.equal(isDirty(back, off), true);
  assert.ok(!('enabled' in toConfig(back).games['Mi-Juego-82542a10']));
});

test('fromConfig conserva la marca http del dispositivo (los lanzadores la usan para excluirlo)', () => {
  const d = fromConfig({
    max_versions: 1,
    devices: { a: { name: 'A', http: true, os: 'linux' }, b: { name: 'B', host: 'h', user: 'u', os: 'linux', port: 22 } },
    games: {},
  });
  assert.deepEqual(
    d.devices.map((x) => x.http),
    [true, false],
  );
});

test('dispositivo http: toConfig emite http y no host/user/port/local; ida y vuelta idéntica', () => {
  const cfg = {
    max_versions: 20,
    devices: {
      'web-1a2b3c4d': { name: 'Web', http: true, os: 'windows' },
      'pc-5e6f7a8b': { name: 'PC', host: '10.0.0.1', user: 'u', os: 'linux', port: 22 },
      'loc-9c8d7e6f': { name: 'Local', local: true, os: 'linux' },
    },
    games: {},
  };
  const out = toConfig(fromConfig(cfg));
  assert.deepEqual(out, cfg);
  assert.deepEqual(Object.keys(out.devices['web-1a2b3c4d']).sort(), ['http', 'name', 'os']);
  assert.equal(isDirty(fromConfig(cfg), cfg), false);
});

test('dispositivo http: el tipo (agent) client, deck o ausente sobrevive a la ida y vuelta', () => {
  const cfg = {
    max_versions: 20,
    devices: {
      'c-1': { name: 'C', http: true, agent: 'client', os: 'windows' },
      'd-2': { name: 'D', http: true, agent: 'deck', os: 'linux' },
      'u-3': { name: 'U', http: true, os: 'linux' },
    },
    games: {},
  };
  const out = toConfig(fromConfig(cfg));
  assert.deepEqual(out, cfg);
  assert.ok(!('agent' in out.devices['u-3']));
  assert.equal(isDirty(fromConfig(cfg), cfg), false);
});

// --- Appid de Steam por juego ---
const WITH_APPID = {
  max_versions: 20,
  devices: { pc: { name: 'PC', host: '10.0.0.1', user: 'u', os: 'linux', port: 22 } },
  games: {
    'a-1': { name: 'A', devices: ['pc'], paths: { pc: '/a' }, steam_appid: 1245620 },
    'b-2': { name: 'B', devices: ['pc'], paths: { pc: '/b' } },
  },
};

test('steam_appid: ida y vuelta idéntica; sin appid no se escribe la clave', () => {
  const out = toConfig(fromConfig(WITH_APPID));
  assert.deepEqual(out, WITH_APPID);
  assert.equal('steam_appid' in out.games['b-2'], false);
  assert.equal(isDirty(fromConfig(WITH_APPID), WITH_APPID), false);
});

test('steam_appid: fromConfig lo pasa a texto y null cuenta como vacío', () => {
  const d = fromConfig({ ...WITH_APPID, games: { 'a-1': { ...WITH_APPID.games['a-1'], steam_appid: null } } });
  assert.equal(d.games[0].steamAppid, '');
  assert.equal(fromConfig(WITH_APPID).games[0].steamAppid, '1245620');
});

test('steam_appid: editarlo, ponerlo o quitarlo marca cambios', () => {
  for (const [i, v] of [
    [0, '440'],
    [0, ''],
    [1, '220'],
  ]) {
    const d = fromConfig(WITH_APPID);
    d.games[i].steamAppid = v;
    assert.equal(isDirty(d, WITH_APPID), true, `${i}=${v}`);
  }
  const d = fromConfig(WITH_APPID);
  d.games[1].steamAppid = '  220 ';
  assert.equal(toConfig(d).games['b-2'].steam_appid, 220);
});

test('steam_appid: vacío o solo espacios no se envía; un juego nuevo no lo lleva', () => {
  const d = fromConfig(WITH_APPID);
  d.games[0].steamAppid = '   ';
  assert.equal('steam_appid' in toConfig(d).games['a-1'], false);
  assert.equal(blankGame().steamAppid, '');
});

test('steam_appid: validación del cliente (códigos del backend)', () => {
  const d = fromConfig(WITH_APPID);
  const [a, b] = d.games;
  const invalid = { code: 'err.config.steam_appid_invalid', params: {} };
  assert.deepEqual(localErrors(d, 'native'), {});
  for (const bad of ['0', '00', '-5', '1.5', 'abc', '12a', '1e3', '99999999999999999999']) {
    a.steamAppid = bad;
    assert.deepEqual(localErrors(d, 'native')[`steam-${a.key}`], invalid, bad);
  }
  a.steamAppid = '440';
  b.steamAppid = '440';
  assert.deepEqual(localErrors(d, 'native')[`steam-${b.key}`], { code: 'err.config.steam_appid_duplicate', params: { other: 'A' } });
  assert.equal(`steam-${a.key}` in localErrors(d, 'native'), false);
  b.steamAppid = '';
  assert.deepEqual(localErrors(d, 'native'), {});
});

test('steam_appid: un valor inválido se envía tal cual para que el backend dé el error', () => {
  const d = fromConfig(WITH_APPID);
  d.games[0].steamAppid = 'abc';
  assert.equal(toConfig(d).games['a-1'].steam_appid, 'abc');
});

// Mismo criterio que `classic_devices` del backend (sin los `http`): sin dispositivos clásicos el hub no puede sincronizar (`err.sync.push_only`).
test('isHttpOnly: todos http -> true; mezcla, clásicos o sin dispositivos conocidos', async () => {
  const { classicDevices, isHttpOnly } = await import('#src/shared/lib/draft.js');
  const devices = { pc: { name: 'PC' }, deck: { name: 'Deck', http: true }, tv: { name: 'TV', http: true } };
  assert.equal(isHttpOnly({ devices: ['deck'] }, devices), true);
  assert.equal(isHttpOnly({ devices: ['deck', 'tv'] }, devices), true);
  assert.equal(isHttpOnly({ devices: ['pc', 'deck'] }, devices), false);
  assert.equal(isHttpOnly({ devices: ['pc'] }, devices), false);
  assert.deepEqual(classicDevices({ devices: ['pc', 'deck', 'x'] }, devices), ['pc']);
  assert.equal(isHttpOnly({ devices: [] }, devices), true);
  assert.equal(isHttpOnly({ devices: ['deck'] }, undefined), true);
});

const PER_DEV = {
  max_versions: 20,
  devices: {
    pc: { name: 'PC', host: '1.1.1.1', user: 'u', os: 'linux', port: 22 },
    deck: { name: 'Deck', host: '1.1.1.2', user: 'u', os: 'linux', port: 22 },
  },
  games: {
    'a-1': { name: 'A', devices: ['pc', 'deck'], paths: { pc: '/a', deck: '/b' }, steam_appid: 100, steam_appids: { deck: 200 } },
    'b-2': { name: 'B', devices: ['pc'], paths: { pc: '/c' } },
  },
};

test('steam_appids: ida y vuelta idéntica; vacío no se emite', () => {
  assert.deepEqual(toConfig(fromConfig(PER_DEV)), PER_DEV);
  assert.equal('steam_appids' in toConfig(fromConfig(PER_DEV)).games['b-2'], false);
  const d = fromConfig(PER_DEV);
  d.games[0].steamAppids = { deck: '  ' };
  assert.equal('steam_appids' in toConfig(d).games['a-1'], false);
  assert.deepEqual(blankGame().steamAppids, {});
});

test('steam_appids: se descartan los de dispositivos quitados o cambiados', () => {
  let d = fromConfig(PER_DEV);
  d = removeDevice(d, 'deck');
  assert.deepEqual(d.games[0].steamAppids, {});
  d = fromConfig(PER_DEV);
  d.games[0].steamAppids = { deck: '200', pc: '150', ghost: '9' };
  d.games[0].b = ''; // solo queda pc
  assert.deepEqual(toConfig(d).games['a-1'].steam_appids, { pc: 150 });
  const g = d.games[0];
  assert.deepEqual(pruneAppids({ ...g, b: 'deck' }, { b: '' }).steamAppids, { pc: '150' });
  assert.equal(pruneAppids({ ...g, steamAppids: { pc: '150' } }, { process: 'x' }).steamAppids, undefined);
});

test('steam_appids: el appid sigue al dispositivo si se intercambian A y B', () => {
  const d = fromConfig(PER_DEV);
  const g = d.games[0];
  [g.a, g.b] = [g.b, g.a];
  assert.deepEqual(toConfig(d).games['a-1'].steam_appids, { deck: 200 });
});

test('steam_appids: validación (inválido y duplicado por dispositivo)', () => {
  const d = fromConfig(PER_DEV);
  d.games[0].steamAppids = { deck: 'abc' };
  assert.equal(localErrors(d)['steam-a-1-B'].code, 'err.config.steam_appid_invalid');
  d.games[0].steamAppids = { deck: '0' };
  assert.equal(localErrors(d)['steam-a-1-B'].code, 'err.config.steam_appid_invalid');
  // B usa pc con efectivo 100 igual que A en pc: choque por general (ya lo cubre el general)
  const e = fromConfig(PER_DEV);
  e.games[1].steamAppid = '';
  e.games[0].steamAppid = '';
  e.games[0].steamAppids = { pc: '300' };
  e.games[1].steamAppids = { pc: '300' };
  const errs = localErrors(e);
  assert.equal(errs['steam-b-2-A'].code, 'err.config.steam_appid_duplicate');
  assert.equal(errs['steam-b-2-A'].params.other, 'A');
  assert.equal(errs['steam-a-1-A'], undefined);
  // mismo valor en dispositivos distintos: válido
  e.games[1].steamAppids = {};
  e.games[0].steamAppids = { pc: '300', deck: '300' };
  assert.deepEqual(localErrors(e), {});
});

test('steam_appids: el efectivo (general heredado) choca con el de otro juego en el mismo dispositivo', () => {
  const d = fromConfig(PER_DEV);
  d.games[0].steamAppid = '';
  d.games[0].steamAppids = { pc: '300' };
  d.games[1].steamAppid = '300'; // general de B, efectivo en pc
  const errs = localErrors(d);
  assert.equal(errs['steam-b-2'].code, 'err.config.steam_appid_duplicate');
});

test('los tiempos de vigilancia guardados sobreviven al formulario (y null no se reenvía)', () => {
  const cfg = { ...NEW, watch_poll: 20, watch_misses: null };
  assert.deepEqual(toConfig(fromConfig(cfg)), { ...NEW, watch_poll: 20 });
});
