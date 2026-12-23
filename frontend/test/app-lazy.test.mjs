// Carga aparte de Ajustes y Versiones: App.jsx las importa con React.lazy (chunks propios) y monta Ajustes
// solo desde la primera visita a su pestaña (después queda montada y oculta para conservar el borrador).
// Sin DOM en las pruebas: se comprueba la estructura del fuente.
import test from 'node:test';
import assert from 'node:assert/strict';
import { readSrc } from './helpers/bundle.mjs';

const app = readSrc('app/App.jsx').replace(/\s+/g, ' ');

test('App: Ajustes y Versiones no se importan de forma estática', () => {
  assert.doesNotMatch(app, /^import [^;]*SettingsPage\.jsx/m);
  assert.doesNotMatch(app, /import [^;]* from '#src\/app\/settings\/SettingsPage\.jsx'/);
  assert.doesNotMatch(app, /import [^;]* from '#src\/modules\/versions\//);
  assert.match(app, /const loadSettings = \(\) => import\('#src\/app\/settings\/SettingsPage\.jsx'\)/);
  assert.match(app, /const loadVersions = \(\) => import\('#src\/modules\/versions\/index\.js'\)/);
  assert.match(app, /const Settings = lazy\(loadSettings\)/);
  assert.match(app, /const Versions = lazy\(\(\) => loadVersions\(\)\.then\(\(m\) => \(\{ default: m\.VersionsPage \}\)\)\)/);
});

test('App: Ajustes se monta en la primera visita y sigue montada y oculta', () => {
  assert.match(app, /const \[settingsSeen, setSettingsSeen\] = useState\(false\)/);
  assert.match(app, /if \(tab === 'settings' && !settingsSeen\) setSettingsSeen\(true\)/);
  assert.match(app, /<div hidden=\{tab !== 'settings'\}> \{settingsSeen && \(/);
});

test('App: Ajustes y Versiones van en Suspense con «Cargando…» y dentro de ErrorBoundary', () => {
  assert.match(app, /const loadingFallback = <Loading \/>;/);
  assert.equal((app.match(/<Suspense fallback=\{loadingFallback\}>/g) || []).length, 2);
  assert.match(app, /<ErrorBoundary version=\{installedVersion\(updates\)\}> <Suspense[^]*<Settings /);
  assert.match(app, /\{tab === 'versions' && \( <Suspense[^]*<Versions /);
});
