// Cliente push: soporte, clave VAPID, (des)suscripción con un navegador falso, etiqueta del dispositivo y service worker.
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import path from 'node:path';
import { FRONTEND } from '../../../../test/helpers/bundle.mjs';
import {
  currentSubscription,
  deviceLabel,
  subscribe,
  supportStatus,
  unsubscribe,
  urlBase64ToUint8Array,
} from '#src/modules/notifications/lib/push.js';

const UA = {
  android: 'Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Mobile Safari/537.36',
  iphone:
    'Mozilla/5.0 (iPhone; CPU iPhone OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
  ipad: 'Mozilla/5.0 (iPad; CPU OS 17_5 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Mobile/15E148 Safari/604.1',
  winFx: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:128.0) Gecko/20100101 Firefox/128.0',
  winEdge: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36 Edg/126.0.0.0',
  mac: 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.5 Safari/605.1.15',
  linux: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36',
  samsung:
    'Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/25.0 Chrome/121.0.0.0 Mobile Safari/537.36',
};

const win = (over = {}, nav = {}) => ({
  isSecureContext: true,
  PushManager: class {},
  Notification: { permission: 'default', requestPermission: async () => 'granted' },
  matchMedia: () => ({ matches: false }),
  navigator: { userAgent: UA.linux, platform: 'Linux x86_64', maxTouchPoints: 0, serviceWorker: {}, ...nav },
  ...over,
});

test('supportStatus: https, iOS sin instalar, sin APIs y permiso denegado', () => {
  assert.equal(supportStatus(win()), 'ok');
  assert.equal(supportStatus(win({ isSecureContext: false })), 'needHttps');
  assert.equal(supportStatus(win({}, { userAgent: UA.iphone })), 'iosInstall');
  assert.equal(supportStatus(win({}, { userAgent: UA.ipad })), 'iosInstall');
  assert.equal(supportStatus(win({}, { userAgent: UA.mac, platform: 'MacIntel', maxTouchPoints: 5 })), 'iosInstall');
  assert.equal(supportStatus(win({}, { userAgent: UA.mac, platform: 'MacIntel', maxTouchPoints: 0 })), 'ok');
  assert.equal(supportStatus(win({ matchMedia: () => ({ matches: true }) }, { userAgent: UA.iphone })), 'ok');
  assert.equal(supportStatus(win({}, { userAgent: UA.iphone, standalone: true })), 'ok');
  assert.equal(supportStatus(win({ PushManager: undefined })), 'unsupported');
  assert.equal(supportStatus(win({ Notification: undefined })), 'unsupported');
  const noSw = win();
  delete noSw.navigator.serviceWorker;
  assert.equal(supportStatus(noSw), 'unsupported');
  assert.equal(supportStatus(win({ Notification: { permission: 'denied' } })), 'denied');
  assert.equal(supportStatus(win({ isSecureContext: false, PushManager: undefined })), 'needHttps');
});

test('urlBase64ToUint8Array: base64url sin relleno a bytes', () => {
  assert.deepEqual([...urlBase64ToUint8Array('AQID')], [1, 2, 3]);
  assert.deepEqual([...urlBase64ToUint8Array('-_8')], [251, 255]);
  assert.deepEqual([...urlBase64ToUint8Array('')], []);
});

// Navegador falso con un PushManager mínimo.
function push({ existing = null } = {}) {
  const log = { subscribed: [], unsubscribed: 0 };
  const sub = (key) => ({
    options: { applicationServerKey: key.buffer },
    toJSON: () => ({ endpoint: 'https://p/x', keys: { p256dh: 'a', auth: 'b' } }),
    unsubscribe: async () => {
      log.unsubscribed++;
      return true;
    },
  });
  let current = existing && sub(existing);
  const reg = {
    pushManager: {
      getSubscription: async () => current,
      subscribe: async (o) => {
        log.subscribed.push(o);
        current = sub(o.applicationServerKey);
        return current;
      },
    },
  };
  const w = win();
  w.navigator.serviceWorker = { ready: Promise.resolve(reg) };
  return { w, log, reg };
}

test('subscribe: pide permiso, se suscribe con userVisibleOnly y devuelve toJSON', async () => {
  const { w, log } = push();
  const json = await subscribe(w, 'AQID');
  assert.deepEqual(json, { endpoint: 'https://p/x', keys: { p256dh: 'a', auth: 'b' } });
  assert.equal(log.subscribed.length, 1);
  assert.equal(log.subscribed[0].userVisibleOnly, true);
  assert.deepEqual([...log.subscribed[0].applicationServerKey], [1, 2, 3]);
  assert.equal(log.unsubscribed, 0);
});

test('subscribe: permiso no concedido lanza y no se suscribe', async () => {
  const { w, log } = push();
  w.Notification.requestPermission = async () => 'denied';
  await assert.rejects(subscribe(w, 'AQID'), /permission_denied/);
  assert.equal(log.subscribed.length, 0);
});

test('subscribe: con otra clave VAPID anula la suscripción anterior; con la misma no', async () => {
  const diff = push({ existing: new Uint8Array([9, 9, 9]) });
  await subscribe(diff.w, 'AQID');
  assert.equal(diff.log.unsubscribed, 1);
  const same = push({ existing: new Uint8Array([1, 2, 3]) });
  await subscribe(same.w, 'AQID');
  assert.equal(same.log.unsubscribed, 0);
});

test('currentSubscription y unsubscribe', async () => {
  const none = push();
  assert.equal(await currentSubscription(none.w), null);
  assert.equal(await unsubscribe(none.w), false);
  const some = push({ existing: new Uint8Array([1]) });
  assert.ok(await currentSubscription(some.w));
  assert.equal(await unsubscribe(some.w), true);
  assert.equal(some.log.unsubscribed, 1);
});

test('deviceLabel: sistema · navegador y respaldo', () => {
  assert.equal(deviceLabel(UA.android), 'Android · Chrome');
  assert.equal(deviceLabel(UA.iphone), 'iPhone · Safari');
  assert.equal(deviceLabel(UA.ipad), 'iPad · Safari');
  assert.equal(deviceLabel(UA.winFx), 'Windows · Firefox');
  assert.equal(deviceLabel(UA.winEdge), 'Windows · Edge');
  assert.equal(deviceLabel(UA.mac), 'macOS · Safari');
  assert.equal(deviceLabel(UA.linux), 'Linux · Chrome');
  assert.equal(deviceLabel(UA.samsung), 'Android · Samsung Internet');
  assert.equal(deviceLabel(''), 'Navegador');
  assert.equal(deviceLabel(undefined), 'Navegador');
});

// ---- service worker (public/sw.js) en un contexto vm con `self` falso ----
function loadSw() {
  const handlers = {};
  const shown = [];
  const calls = { opened: [], focused: 0, closed: 0 };
  let clientList = [];
  const self = {
    registration: { scope: 'https://hub.example/', showNotification: async (t, o) => shown.push([t, o]) },
    clients: {
      claim: () => {},
      matchAll: async () => clientList,
      openWindow: async (u) => calls.opened.push(u),
    },
    skipWaiting() {},
    addEventListener: (n, f) => (handlers[n] = f),
  };
  vm.runInNewContext(fs.readFileSync(path.join(FRONTEND, 'public/sw.js'), 'utf8'), { self });
  const fire = async (name, ev) => {
    let p;
    handlers[name]({ ...ev, waitUntil: (x) => (p = x) });
    await p;
  };
  return { fire, shown, calls, setClients: (l) => (clientList = l) };
}

test('sw push: muestra título, cuerpo, tag con renotify e iconos; sin tag no renotifica', async () => {
  const sw = loadSw();
  await sw.fire('push', { data: { json: () => ({ title: 'Zelda: error', body: 'detalle', tag: 'Zelda' }) } });
  assert.deepEqual(JSON.parse(JSON.stringify(sw.shown[0])), [
    'Zelda: error',
    {
      body: 'detalle',
      icon: 'icon-192.png',
      badge: 'icon-192.png',
      data: { url: 'https://hub.example/' },
      tag: 'Zelda',
      renotify: true,
    },
  ]);
  await sw.fire('push', { data: { json: () => ({ title: 'x', body: 'y' }) } });
  assert.ok(!('tag' in sw.shown[1][1]) && !('renotify' in sw.shown[1][1]));
});

test('sw push: carga que no es JSON (texto) o ausente no rompe', async () => {
  const sw = loadSw();
  await sw.fire('push', {
    data: {
      json: () => {
        throw new SyntaxError('x');
      },
      text: () => 'hola',
    },
  });
  assert.equal(sw.shown[0][1].body, 'hola');
  await sw.fire('push', {});
  assert.equal(sw.shown.length, 2);
});

test('sw notificationclick: cierra y enfoca una ventana de la app, o abre una nueva', async () => {
  const sw = loadSw();
  const n = { close: () => sw.calls.closed++ };
  sw.setClients([
    { url: 'https://otra.example/', focus: () => assert.fail() },
    { url: 'https://hub.example/#/games', focus: () => sw.calls.focused++ },
  ]);
  await sw.fire('notificationclick', { notification: n });
  assert.equal(sw.calls.closed, 1);
  assert.equal(sw.calls.focused, 1);
  assert.deepEqual(sw.calls.opened, []);
  sw.setClients([]);
  await sw.fire('notificationclick', { notification: n });
  assert.deepEqual(sw.calls.opened, ['https://hub.example/']);
});
