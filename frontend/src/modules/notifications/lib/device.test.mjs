// Lógica compartida de dispositivo (panel y barra): cuándo invitar y el flujo de activación, con fakes.
import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DISMISS_KEY,
  activateThisDevice,
  deviceActive,
  evaluatePrompt,
  shouldShow,
  storeDeviceId,
  storedDeviceId,
} from '#src/modules/notifications/lib/device.js';

const mem = () => {
  const d = {};
  return { getItem: (k) => d[k] ?? null, setItem: (k, v) => (d[k] = String(v)), removeItem: (k) => delete d[k], d };
};
const win = (over = {}, nav = {}) => ({
  isSecureContext: true,
  PushManager: class {},
  Notification: { permission: 'default' },
  matchMedia: () => ({ matches: false }),
  localStorage: mem(),
  navigator: { userAgent: 'Mozilla/5.0 (Linux; Android 14) Chrome/126.0 Mobile Safari/537.36', serviceWorker: {}, ...nav },
  ...over,
});

test('shouldShow: solo con soporte, sin denegar, sin activar y sin descartar', () => {
  const ok = { status: 'ok', permission: 'default', active: false, dismissed: false };
  assert.equal(shouldShow(ok), true);
  assert.equal(shouldShow({ ...ok, permission: 'granted' }), true);
  for (const status of ['needHttps', 'iosInstall', 'unsupported', 'denied']) assert.equal(shouldShow({ ...ok, status }), false, status);
  assert.equal(shouldShow({ ...ok, permission: 'denied' }), false);
  assert.equal(shouldShow({ ...ok, active: true }), false);
  assert.equal(shouldShow({ ...ok, dismissed: true }), false);
});

test('deviceActive: suscripción del navegador Y id guardado entre los dispositivos del hub', () => {
  const devs = [{ id: 'a' }, { id: 'b' }];
  assert.equal(deviceActive(devs, 'a', true), true);
  assert.equal(deviceActive(devs, 'a', false), false);
  assert.equal(deviceActive(devs, 'z', true), false);
  assert.equal(deviceActive(undefined, 'a', true), false);
});

test('id guardado en localStorage (y sin almacenamiento no rompe)', () => {
  const w = win();
  assert.equal(storedDeviceId(w), '');
  storeDeviceId(w, 'abc');
  assert.equal(w.localStorage.d['checkpoint.pushDeviceId'], 'abc');
  assert.equal(storedDeviceId(w), 'abc');
  storeDeviceId(w, '');
  assert.equal(storedDeviceId(w), '');
  const broken = {
    get localStorage() {
      throw new Error('bloqueado');
    },
  };
  assert.equal(storedDeviceId(broken), '');
  assert.doesNotThrow(() => storeDeviceId(broken, 'x'));
});

function deps({ sub = null, devices = [] } = {}) {
  const calls = { get: 0, current: 0 };
  return {
    calls,
    get: async () => (calls.get++, { devices }),
    current: async () => (calls.current++, sub),
  };
}

test('evaluatePrompt: sin soporte, denegado o descartado no hace ninguna petición', async () => {
  for (const w of [
    win({ isSecureContext: false }),
    win({ PushManager: undefined }),
    win({ Notification: { permission: 'denied' } }),
    (() => {
      const x = win();
      x.localStorage.setItem(DISMISS_KEY, '1');
      return x;
    })(),
  ]) {
    const d = deps();
    assert.equal(await evaluatePrompt(w, d), false);
    assert.deepEqual(d.calls, { get: 0, current: 0 });
  }
});

test('evaluatePrompt: sin suscripción del navegador invita sin consultar al hub', async () => {
  const d = deps({ sub: null });
  assert.equal(await evaluatePrompt(win(), d), true);
  assert.deepEqual(d.calls, { get: 0, current: 1 });
});

test('evaluatePrompt: con suscripción, solo invita si el id guardado no figura en el hub', async () => {
  const w = win();
  storeDeviceId(w, 'mio');
  assert.equal(await evaluatePrompt(w, deps({ sub: {}, devices: [{ id: 'mio' }] })), false);
  assert.equal(await evaluatePrompt(w, deps({ sub: {}, devices: [{ id: 'otro' }] })), true);
  assert.equal(await evaluatePrompt(win(), deps({ sub: {}, devices: [{ id: 'mio' }] })), true);
});

test('activateThisDevice: suscribe, da de alta con la etiqueta, guarda el id y devuelve la respuesta', async () => {
  const w = win();
  const seen = {};
  const r = await activateThisDevice(w, 'KEY', {
    sub: async (ww, k) => ((seen.key = k), { endpoint: 'e' }),
    add: async (b) => ((seen.body = b), { id: 'nuevo', devices: [] }),
    unsub: async () => assert.fail('no debe anular'),
  });
  assert.equal(seen.key, 'KEY');
  assert.deepEqual(seen.body, { subscription: { endpoint: 'e' }, label: 'Android · Chrome' });
  assert.equal(r.id, 'nuevo');
  assert.equal(storedDeviceId(w), 'nuevo');
});

test('activateThisDevice: permiso denegado se propaga sin alta; alta fallida anula la suscripción', async () => {
  const w = win();
  await assert.rejects(
    activateThisDevice(w, 'K', {
      sub: async () => {
        throw new Error('permission_denied');
      },
      add: async () => assert.fail('sin alta'),
    }),
    /permission_denied/,
  );
  let unsubbed = 0;
  await assert.rejects(
    activateThisDevice(w, 'K', {
      sub: async () => ({}),
      add: async () => {
        throw Object.assign(new Error('x'), { code: 'err.notify.too_many' });
      },
      unsub: async () => unsubbed++,
    }),
    /x/,
  );
  assert.equal(unsubbed, 1);
  assert.equal(storedDeviceId(w), '');
});
