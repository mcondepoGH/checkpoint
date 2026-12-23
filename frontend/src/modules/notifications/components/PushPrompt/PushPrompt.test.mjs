// Barra de invitación: render a HTML (esbuild + react-dom/server, sin DOM).
import test from 'node:test';
import assert from 'node:assert/strict';
import { bundle, readSrc } from '../../../../../test/helpers/bundle.mjs';

const { mod: m, skip } = await bundle(
  `import React from 'react';
  import { renderToStaticMarkup } from 'react-dom/server';
  import { i18n } from '#src/shared/hooks/useI18n.js';
  import PushPrompt, { PushPromptBar } from '#src/modules/notifications/components/PushPrompt/PushPrompt.jsx';
  export { React, renderToStaticMarkup, i18n, PushPrompt, PushPromptBar };`,
  { navigator: true, tag: 'ckpt-pushprompt' },
);
const R = (props = {}, lang = 'es') => {
  m.i18n.setLocale(lang);
  return m.renderToStaticMarkup(m.React.createElement(m.PushPromptBar, { busy: false, error: null, ...props }));
};

test('barra: región con el texto aprobado como nombre, «Activar» y «Ahora no» (es y en)', { skip }, () => {
  const h = R();
  assert.match(h, /<section[^>]*aria-label="¿Quieres recibir notificaciones en este dispositivo\?"/);
  assert.ok(h.includes('>¿Quieres recibir notificaciones en este dispositivo?<'));
  assert.ok(h.includes('>Activar<') && h.includes('>Ahora no<'));
  assert.ok(h.includes('class="btn primary"'));
  assert.ok(!h.includes('role="alert"'));
  const e = R({}, 'en');
  assert.ok(e.includes('>Enable<') && e.includes('>Not now<') && e.includes('Do you want to get notifications on this device?'));
});

test('barra: ocupada desactiva los botones y un error se muestra traducido sin ocultar la barra', { skip }, () => {
  assert.equal((R({ busy: true }).match(/<button[^>]*disabled/g) || []).length, 2);
  const h = R({ error: { code: 'err.notify.too_many', params: {} } });
  assert.ok(h.includes('role="alert"') && h.includes('demasiados dispositivos (máximo 20)'));
  assert.ok(h.includes('>Activar<'));
});

test('PushPrompt sin efecto (render en servidor) no pinta nada', { skip }, () => {
  m.i18n.setLocale('es');
  assert.equal(m.renderToStaticMarkup(m.React.createElement(m.PushPrompt)), '');
});

test('PushPrompt pinta la barra desde la primera pintada si el arranque ya lo decidió', { skip }, () => {
  m.i18n.setLocale('es');
  assert.match(m.renderToStaticMarkup(m.React.createElement(m.PushPrompt, { initial: true })), /class="push-prompt"/);
});

test('App monta la barra dentro de main.content y el módulo la exporta', () => {
  assert.match(readSrc('app', 'App.jsx'), /<main className="content">\s*<PushPrompt initial=\{invite\} \/>/);
  assert.match(readSrc('modules', 'notifications', 'index.js'), /export \{ default as PushPrompt \}/);
});
