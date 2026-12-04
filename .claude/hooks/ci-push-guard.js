#!/usr/bin/env node
// Hook PreToolUse (Bash): bloquea `git push` a main cuando los commits tocan .github/workflows/ y ese árbol de
// workflows no ha pasado CI en ninguna ejecución verde reciente (`gh run list --status success`): los arreglos de CI
// se prueban primero en una rama. Compara el tree hash de `.github/workflows` del commit a empujar con el de cada
// headSha verde (los SHA que no existen en local se ignoran; no hace red salvo `gh`). Push de tags y de otras ramas
// pasan. Si gh falla, bloquea. Lee el JSON del hook por stdin; exit 2 bloquea, exit 0 deja pasar. Sin dependencias.
// Pruebas: node --test .claude/hooks/ci-push-guard.test.mjs

const { spawnSync } = require('node:child_process');
const path = require('node:path');

const MENSAJE =
  'Arreglo de CI sin validar: empuja primero la rama y espera CI en verde (regla: probar arreglos de CI en rama antes de main).';
const SIN_VERIFICAR =
  'No se pudo verificar que los workflows hayan pasado CI ({MOTIVO}). Empuja primero la rama, espera CI en verde y reintenta.';
const WF = '.github/workflows';

const limpia = (t) => t.replace(/^["']|["']$/g, '');

// Quita lo que solo es texto (heredocs, cadenas con espacios) salvo si se lanza otro shell; igual que deck-zip-guard.
function sinTexto(command) {
  let c = command.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\n|$)/g, '');
  if (/\b(bash|sh|zsh)\s+-\w*c\b|\beval\b/.test(c)) {
    c = c.replace(/\b(?:(?:bash|sh|zsh)\s+-\w*c|eval)\s+["']/g, '; ').replace(/["']\s*$/, '');
  } else {
    c = c.replace(/"[^"]*\s[^"]*"|'[^']*\s[^']*'/g, '""');
  }
  return c;
}

const git = (cwd, ...args) => spawnSync('git', ['-C', cwd, ...args], { encoding: 'utf8' });

// Opciones de `git push` que consumen el valor siguiente.
const CON_VALOR = new Set(['--repo', '-o', '--push-option', '--receive-pack', '--exec']);

const ramaActual = (cwd) => {
  const cur = git(cwd, 'rev-parse', '--abbrev-ref', 'HEAD');
  return cur.status === 0 ? cur.stdout.trim() : '';
};

// Destinos de un `git push`: { remote, refs: [{src, dst}] } o null si no hay nada que mirar.
function destinos(args, cwd) {
  const pos = [];
  let tagsFlag = false;
  for (let k = 0; k < args.length; k++) {
    const a = limpia(args[k]);
    if (a === '--tags') tagsFlag = true;
    if (a.startsWith('-')) {
      if (CON_VALOR.has(a)) k += 1;
      continue;
    }
    pos.push(a);
  }
  const remote = pos[0] || 'origin';
  let specs = pos.slice(1);
  if (specs[0] === 'tag') specs = [];
  const refs = [];
  if (pos.length <= 1 && !tagsFlag) refs.push({ src: 'HEAD', dst: ramaActual(cwd) });
  for (const s of specs) {
    const sp = s.replace(/^\+/, '');
    let [src, dst] = sp.includes(':') ? sp.split(':') : [sp, sp];
    if (/^refs\/tags\//.test(dst) || /^refs\/tags\//.test(src)) continue;
    if (!dst) continue; // borrar rama remota
    if (!sp.includes(':') && src === 'HEAD') dst = ramaActual(cwd);
    refs.push({ src, dst });
  }
  return { remote, refs };
}

const esMain = (dst) => dst === 'main' || dst === 'refs/heads/main';

// Devuelve null si pasa, o el mensaje de bloqueo.
function revisaPush(args, cwd) {
  const d = destinos(args, cwd);
  for (const { src, dst } of d.refs) {
    if (!esMain(dst)) continue;
    const base = `${d.remote}/main`;
    const hayBase = git(cwd, 'rev-parse', '--verify', '-q', base).status === 0;
    let toca = true;
    if (hayBase) {
      const df = git(cwd, 'diff', '--name-only', `${base}..${src}`, '--', WF);
      if (df.status === 0) toca = df.stdout.trim() !== '';
    }
    if (!toca) continue;
    const tree = git(cwd, 'rev-parse', `${src}:${WF}`);
    if (tree.status !== 0) continue; // sin directorio de workflows en el commit: nada que validar
    const hash = tree.stdout.trim();
    const gh = spawnSync('gh', ['run', 'list', '--status', 'success', '--limit', '30', '--json', 'headSha'], {
      cwd,
      encoding: 'utf8',
    });
    if (gh.error || gh.status !== 0) {
      const motivo = gh.error ? 'gh no disponible' : `gh falló: ${(gh.stderr || '').trim().split('\n')[0]}`;
      return SIN_VERIFICAR.replace('{MOTIVO}', motivo);
    }
    let shas;
    try {
      shas = [...new Set(JSON.parse(gh.stdout || '[]').map((r) => r.headSha))];
    } catch {
      return SIN_VERIFICAR.replace('{MOTIVO}', 'salida de gh no válida');
    }
    const validado = shas.some((sha) => {
      const t = git(cwd, 'rev-parse', `${sha}:${WF}`);
      return t.status === 0 && t.stdout.trim() === hash;
    });
    if (!validado) return MENSAJE;
  }
  return null;
}

function bloqueado(command, cwdInicial) {
  let cwd = cwdInicial;
  for (const seg of sinTexto(command).split(/&&|\|\||;|\||\n/)) {
    const s = seg.trim();
    if (!s) continue;
    const tokens = s.split(/\s+/);
    const cd = s.match(/^cd\s+(\S+)/);
    if (cd) {
      cwd = path.resolve(cwd, limpia(cd[1]));
      continue;
    }
    // Admite prefijos de variables (`VAR=1 git push ...`).
    while (tokens.length && /^[A-Za-z_]\w*=/.test(tokens[0])) tokens.shift();
    if (tokens[0] !== 'git') continue;
    let c = cwd;
    let i = 1;
    while (i < tokens.length && tokens[i].startsWith('-')) {
      const t = tokens[i];
      if (t === '-C') c = path.resolve(c, limpia(tokens[i + 1] || '.'));
      if (t === '-C' || t === '-c' || t === '--git-dir' || t === '--work-tree') i += 2;
      else i += 1;
    }
    if (tokens[i] !== 'push') continue;
    const m = revisaPush(tokens.slice(i + 1), c);
    if (m) return m;
  }
  return null;
}

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  let command;
  let cwd = process.cwd();
  try {
    const j = JSON.parse(datos);
    command = j.tool_input.command;
    if (typeof j.cwd === 'string' && j.cwd) cwd = j.cwd;
  } catch {
    process.exit(0);
  }
  if (typeof command !== 'string') process.exit(0);
  let m = null;
  try {
    m = bloqueado(command, cwd);
  } catch {
    process.exit(0);
  }
  if (m) {
    process.stderr.write(m + '\n');
    process.exit(2);
  }
  process.exit(0);
});
