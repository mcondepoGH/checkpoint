// Cliente Web Push del navegador (sin React): todo recibe `win` para probarlo con un navegador falso.

// 'ok' | 'needHttps' | 'iosInstall' | 'unsupported' | 'denied'
export function supportStatus(win = window) {
  if (!win.isSecureContext) return 'needHttps';
  const nav = win.navigator || {};
  const ua = nav.userAgent || '';
  const ios = /iPhone|iPad|iPod/.test(ua) || (nav.platform === 'MacIntel' && nav.maxTouchPoints > 1);
  const standalone = nav.standalone === true || win.matchMedia?.('(display-mode: standalone)')?.matches === true;
  if (ios && !standalone) return 'iosInstall';
  if (!('serviceWorker' in nav) || !win.PushManager || !win.Notification) return 'unsupported';
  if (win.Notification.permission === 'denied') return 'denied';
  return 'ok';
}

// Clave VAPID base64url -> bytes (applicationServerKey).
export function urlBase64ToUint8Array(s) {
  const b64 = (s + '='.repeat((4 - (s.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/');
  const raw = atob(b64);
  return Uint8Array.from(raw, (c) => c.charCodeAt(0));
}

const sameKey = (a, b) => !!a && a.byteLength === b.length && b.every((v, i) => new Uint8Array(a)[i] === v);

export async function currentSubscription(win = window) {
  const reg = await win.navigator.serviceWorker.ready;
  return reg.pushManager.getSubscription();
}

// Pide permiso y se suscribe; si había una suscripción con otra clave VAPID, la cambia. Devuelve `subscription.toJSON()`.
export async function subscribe(win, vapidKey) {
  const perm = await win.Notification.requestPermission();
  if (perm !== 'granted') throw new Error('permission_denied');
  const reg = await win.navigator.serviceWorker.ready;
  const key = urlBase64ToUint8Array(vapidKey);
  const old = await reg.pushManager.getSubscription();
  if (old && !sameKey(old.options?.applicationServerKey, key)) await old.unsubscribe();
  const sub = await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: key });
  return sub.toJSON();
}

export async function unsubscribe(win = window) {
  const sub = await currentSubscription(win);
  return sub ? sub.unsubscribe() : false;
}

// «Sistema · Navegador» a partir del user agent, para reconocer el dispositivo en la lista.
export function deviceLabel(ua = '') {
  let os = '';
  if (/iPhone/.test(ua)) os = 'iPhone';
  else if (/iPad/.test(ua)) os = 'iPad';
  else if (/Android/.test(ua)) os = 'Android';
  else if (/Windows/.test(ua)) os = 'Windows';
  else if (/Macintosh|Mac OS X/.test(ua)) os = 'macOS';
  else if (/CrOS/.test(ua)) os = 'ChromeOS';
  else if (/Linux|X11/.test(ua)) os = 'Linux';
  let br = '';
  if (/SamsungBrowser/.test(ua)) br = 'Samsung Internet';
  else if (/Edg(e|A|iOS)?\//.test(ua)) br = 'Edge';
  else if (/Firefox|FxiOS/.test(ua)) br = 'Firefox';
  else if (/OPR\/|Opera/.test(ua)) br = 'Opera';
  else if (/Chrome|CriOS|Chromium/.test(ua)) br = 'Chrome';
  else if (/Safari/.test(ua)) br = 'Safari';
  return os && br ? `${os} · ${br}` : os || br || 'Navegador';
}
