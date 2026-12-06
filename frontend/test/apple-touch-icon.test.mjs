// El icono de «Añadir a pantalla de inicio» de iOS va incrustado en el index.html del build (data URI).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { inlineAppleTouchIcon } from '../vite.config.js';

const root = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const png = fs.readFileSync(path.join(root, 'public/apple-touch-icon.png'));
const transform = () => inlineAppleTouchIcon().transformIndexHtml.handler ?? inlineAppleTouchIcon().transformIndexHtml;

test('solo se aplica en el build', () => {
  assert.equal(inlineAppleTouchIcon().apply, 'build');
});

test('el apple-touch-icon pasa a data URI con los bytes del PNG', () => {
  const out = transform()(html);
  const m = out.match(/<link rel="apple-touch-icon" href="data:image\/png;base64,([A-Za-z0-9+/=]+)"/);
  assert.ok(m, 'falta el data URI');
  assert.ok(Buffer.from(m[1], 'base64').equals(png));
  assert.ok(!out.includes('href="/apple-touch-icon.png"'));
});

test('falla si el index.html no tiene el enlace', () => {
  assert.throws(() => transform()('<html><head></head></html>'), /apple-touch-icon/);
});
