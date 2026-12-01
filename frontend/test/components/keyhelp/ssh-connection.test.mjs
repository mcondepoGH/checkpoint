// «Conexión SSH» en Lanzadores: sección visible (no plegada) con los 3 pasos, la clave y «Copiar»; ya no cuelga de Biblioteca.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../helpers/bundle.mjs';
import { en, es, flat } from '../../helpers/locales.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import SshConnection from '#src/components/keyhelp/SshConnection.jsx';
  import { KeyHelp } from '#src/components/keyhelp/KeyHelp.jsx';
  import Launchers from '#src/app/settings/LaunchersTab.jsx';
  export { React, renderToStaticMarkup, i18n, SshConnection, KeyHelp, Launchers };`,
  { navigator: true, tag: 'ckpt-ssh' },
);
const R = (C, props = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(m[C], props));
};

test('SshConnection: card no plegada «Conexión SSH», intro nueva y 3 pasos visibles (es y en)', { skip }, () => {
  const h = R('SshConnection');
  assert.ok(!h.includes('<details') && !h.includes('<summary'));
  assert.match(h, /<section class="card ssh-connection"[^>]*aria-labelledby="ssh-title"/);
  assert.ok(h.includes('>Conexión SSH<'));
  assert.ok(
    h.includes(
      'Checkpoint entra por SSH en cada dispositivo remoto con su propia clave, sin contraseña. Haz estos 3 pasos una vez por dispositivo.',
    ),
  );
  assert.equal((h.match(/class="keystep"/g) || []).length, 3);
  for (const s of ['Copia la clave', 'Pégala en el dispositivo remoto', 'Comprueba la conexión', 'Ver comandos por sistema'])
    assert.ok(h.includes(s), s);
  assert.ok(!h.includes('Clave pública SSH</summary>'));
  const e = R('SshConnection', {}, 'en');
  assert.ok(e.includes('>SSH connection<') && (e.match(/class="keystep"/g) || []).length === 3);
});

test('Paso 3: subtítulo nuevo «En la tarjeta del dispositivo (Biblioteca).»; el paso 1 conserva «En esta web.»', { skip }, () => {
  const h = R('KeyHelp', { pubKey: 'k' });
  const steps = h.split('class="keystep"').slice(1);
  assert.equal(steps.length, 3);
  assert.ok(steps[0].includes('En esta web.') && !steps[2].includes('En esta web.'));
  assert.ok(steps[2].includes('En la tarjeta del dispositivo (Biblioteca).'));
  assert.equal(es.keyhelp.s3.hint, 'En la tarjeta del dispositivo (Biblioteca).');
  assert.ok(en.keyhelp.s3.hint && en.keyhelp.s3.hint !== es.keyhelp.s3.hint);
});

test('Copiado: un solo texto (`common.copied`); sin claves keyhelp.copied/summary/lead/info*', () => {
  assert.equal(es.common.copied, 'Copiado');
  const src = readSrc('components', 'keyhelp', 'SshConnection.jsx');
  assert.ok(src.includes("t('common.copied')") && !src.includes('keyhelp.copied'));
  const keys = new Set(flat(es).map(([k]) => k));
  for (const k of ['keyhelp.copied', 'keyhelp.summary', 'keyhelp.lead', 'keyhelp.infoAria', 'keyhelp.infoTitle'])
    assert.ok(!keys.has(k), k);
});

test('Lanzadores: «Conexión SSH» va el primero, antes del card de lanzadores; Biblioteca ya no lo usa', { skip }, () => {
  const h = R('Launchers', { games: [] });
  const ssh = h.indexOf('Conexión SSH');
  assert.ok(ssh >= 0 && ssh < h.indexOf('launchers-panel'), 'orden');
  assert.ok(!readSrc('app', 'settings', 'LibraryTab.jsx').includes('keyhelp'));
});
