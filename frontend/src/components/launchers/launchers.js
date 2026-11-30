// Comandos de lanzador, sin React (se prueba sin navegador). `url` = origen del hub, `key` = API key, `game` = id del juego,
// `device` = id del dispositivo. El hub vigila el cierre solo tras `opened`: ningún lanzador necesita hook de cierre.
export const LAUNCHERS = ['steam', 'lutris', 'heroic', 'windows'];

const STORE = 'checkpoint.hubUrl';

// encodeURIComponent deja sin codificar ! ' ( ) *; se codifican también para que nada se interprete dentro de comillas.
const enc = (s) => encodeURIComponent(String(s)).replace(/[!'()*]/g, (c) => `%${c.charCodeAt(0).toString(16).toUpperCase()}`);

// Parseo seguro: devuelve el URL o null (nunca lanza; `new URL` falla con valores parciales como «http://:» o «http://[»).
export function safeUrl(value) {
  try {
    return new URL(String(value ?? ''));
  } catch {
    return null;
  }
}

// URL base del hub: http(s), sin espacios ni caracteres que el shell interpretaría; sin barras finales. null si no vale.
export function normalizeHubUrl(raw) {
  const s = String(raw ?? '')
    .trim()
    .replace(/\/+$/, '');
  return /^https?:\/\/[^\s"'`$\\;&|<>^%]+$/.test(s) && safeUrl(s) ? s : null;
}

export const hookUrl = ({ url, game, device }) => `${url}/api/hook/${enc(game)}/opened?device=${enc(device)}`;

const curl = (o) => `curl -fsS -m 60 --retry 3 -X POST -H "Authorization: Bearer ${o.key}" "${hookUrl(o)}"`;

// Lutris (shlex.split, sin shell) y Heroic (spawn sin shell ni argumentos) ejecutan un fichero, no una línea de shell: un `curl` suelto
// no se ejecuta como script previo. Se da el contenido del script (uno por juego) para guardarlo y pegar su ruta en el campo.
const script = (o) => `#!/bin/sh\n/usr/bin/${curl(o)} || true`;

// Comandos de un lanzador: [{ id, text }]; el primero es el principal. null si la URL del hub no es válida.
export function commandsFor(launcher, opts) {
  const url = normalizeHubUrl(opts.url);
  if (!url) return null;
  const o = { ...opts, url };
  switch (launcher) {
    case 'steam':
      return [{ id: 'main', text: `${curl(o)}; %command%` }];
    case 'lutris':
    case 'heroic':
      return [{ id: 'main', text: script(o), script: true }];
    case 'windows':
      return [
        {
          id: 'powershell',
          text: `Invoke-WebRequest -Method Post -Uri "${hookUrl(o)}" -Headers @{Authorization='Bearer ${o.key}'} -TimeoutSec 60 -UseBasicParsing`,
        },
        { id: 'curl', text: `curl.exe${curl(o).slice('curl'.length)}` },
      ];
    default:
      return [];
  }
}

// Comillas para sh (Steam, Lutris, Heroic): comillas simples; solo se omiten si el valor no tiene nada especial.
const shQuote = (s) => (/^[A-Za-z0-9_.@%+=:,/-]+$/.test(s) ? s : `'${s.replace(/'/g, "'\\''")}'`);
// Comillas para PowerShell (Playnite): comillas simples, duplicando cualquier comilla simple (también las tipográficas, que PowerShell trata igual).
// Solo se omiten con letras, cifras, punto, guion y guion bajo: en PowerShell `@x` hace splatting y `a,b` crea un array.
const psQuote = (s) => (/^[A-Za-z0-9_.-]+$/.test(s) ? s : `'${s.replace(/['\u2018\u2019\u201A\u201B]/g, (c) => c + c)}'`);

// Comillas para las Opciones de lanzamiento de Steam en Windows: no pasan por sh ni por cmd.exe, el programa recibe la línea partida con las
// reglas de CommandLineToArgvW (ArgvQuote de Microsoft). `%` no se escapa: sin cmd.exe no se expande.
const winQuote = (s) => (/^[A-Za-z0-9_.-]+$/.test(s) ? s : `"${s.replace(/(\\*)"/g, '$1$1\\"').replace(/(\\+)$/, '$1$1')}"`);

// Órdenes de checkpoint-client (ya vinculado: sin URL ni key) para un lanzador: [{ id, text }], como `commandsFor`.
// Steam: opciones de lanzamiento. Lutris «Command prefix» y Heroic «Wrapper command»: el lanzador añade tras `--` el juego.
// Steam en Windows (`os`) usa comillas dobles; el resto de Steam, Lutris y Heroic (Linux), comillas simples de sh.
// Playnite: `sync` como script previo (`pre`) y posterior (`post`). `game` = id (o nombre exacto) del juego en el hub.
export function clientCommandsFor(launcher, { game, os }) {
  const g = String(game ?? '');
  switch (launcher) {
    case 'steam':
      return [{ id: 'main', text: `checkpoint-client run ${os === 'windows' ? winQuote(g) : shQuote(g)} -- %command%` }];
    case 'lutris':
    case 'heroic':
      return [{ id: 'main', text: `checkpoint-client run ${shQuote(g)} --` }];
    case 'windows': {
      const text = `checkpoint-client sync ${psQuote(g)}`;
      return [
        { id: 'pre', text },
        { id: 'post', text },
      ];
    }
    default:
      return [];
  }
}

// URL del hub recordada por el viewer (localStorage inyectable; nunca lanza).
export function loadHubUrl(storage, fallback) {
  try {
    return storage?.getItem(STORE) || fallback;
  } catch {
    return fallback;
  }
}
export function saveHubUrl(storage, url) {
  try {
    storage?.setItem(STORE, url);
  } catch {
    /* sin almacenamiento: no se recuerda */
  }
}

// «hace 3 minutos» en el idioma pedido; '' si la fecha no es válida. Un instante futuro (reloj desfasado) cuenta como ahora.
export function ago(iso, now, locale) {
  const ms = new Date(iso).getTime();
  if (!Number.isFinite(ms)) return '';
  const s = Math.max(0, Math.round((now.getTime() - ms) / 1000));
  const [v, unit] =
    s < 60
      ? [s, 'second']
      : s < 3600
        ? [Math.round(s / 60), 'minute']
        : s < 86400
          ? [Math.round(s / 3600), 'hour']
          : [Math.round(s / 86400), 'day'];
  return new Intl.RelativeTimeFormat(locale, { numeric: 'always' }).format(-v, unit);
}
