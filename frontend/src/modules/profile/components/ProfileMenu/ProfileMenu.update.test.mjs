// Perfil con aviso de actualización: punto accesible en el avatar y entrada «Actualizar a vX.Y.Z» en el menú.
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import ProfileMenu from '#src/modules/profile/components/ProfileMenu/ProfileMenu.jsx';
  export { React, renderToStaticMarkup, i18n, ProfileMenu };`,
  { navigator: true, tag: 'ckpt-profupd' },
);
const has = (h, s) => h.includes(s);

const UPD = { actual: '1.0.0', ultima: '1.1.0', hay_actualizacion: true, habilitado: true, aplicable: true };
const menu = (o = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(
    m.React.createElement(m.ProfileMenu, {
      profile: { name: 'admin', photo: null },
      theme: 'auto',
      effectiveTheme: 'dark',
      onCycleTheme() {},
      onLogout() {},
      onPhoto() {},
      ...o,
    }),
  );
};

test('perfil con actualización: punto accesible en el avatar y entrada «Actualizar a vX.Y.Z»', { skip }, () => {
  const closed = menu({ updates: UPD });
  assert.ok(has(closed, 'class="upd-dot"') && has(closed, 'role="img"') && has(closed, 'aria-label="Hay una actualización disponible"'));
  assert.ok(has(closed, 'aria-label="Perfil y opciones (hay una actualización disponible)"'));
  const open = menu({ updates: UPD, open: true });
  assert.ok(has(open, 'profile-update') && has(open, 'Actualizar a v1.1.0'));
  const en = menu({ updates: UPD, open: true }, 'en');
  assert.ok(has(en, 'Update to v1.1.0') && has(en, 'aria-label="An update is available"'));
});

test('perfil sin aviso: ni punto ni entrada (sin actualización, desactivada, no aplicable o sin datos)', { skip }, () => {
  for (const updates of [
    null,
    { ...UPD, hay_actualizacion: false },
    { ...UPD, habilitado: false },
    { ...UPD, aplicable: false },
    undefined,
  ]) {
    const h = menu({ updates, open: true });
    assert.ok(!has(h, 'upd-dot') && !has(h, 'profile-update') && has(h, 'aria-label="Perfil y opciones"'), JSON.stringify(updates));
  }
});
