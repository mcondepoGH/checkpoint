#!/usr/bin/env node
// Hook PreToolUse (Bash): bloquea añadir a git la caché y las credenciales de Claude y los ficheros .env.
// Cubre `git add <ruta sensible>`, `git add -A|--all|.` mientras haya algo sensible sin ignorar (según
// `git status`) y `git commit -a|--all` con algo sensible modificado. Lee el JSON del hook por stdin; exit 2
// bloquea, exit 0 deja pasar. Sin dependencias. Pruebas: node --test .claude/hooks/sensitive-add-guard.test.mjs

const { spawnSync } = require('node:child_process');
const path = require('node:path');

const MENSAJE = [
  'Bloqueado: esto añadiría a git ficheros sensibles ({LISTA}).',
  'No se versionan la caché de Claude (.claude/cache), sus credenciales (.claude/.credentials.json, .claude/.claude.json),',
  'la configuración del usuario (.claude/settings.json), el historial (.claude/projects, .claude/file-history) ni los .env.',
  'Añade rutas concretas con `git add <fichero>` o ignóralos antes (.gitignore o .git/info/exclude).',
].join('\n');

// Rutas sensibles (sobre la ruta absoluta, con "/" como separador).
const SENSIBLE = [
  /\/\.claude\/(cache|projects|file-history)(\/|$)/,
  /\/\.claude\/(\.credentials\.json|\.claude\.json|settings\.json)$/,
  /(^|\/)\.env(\.(?!example$|sample$|template$)[^/]+)?$/,
];
const esSensible = (abs) => SENSIBLE.some((re) => re.test(abs));

// Pathspecs de `git status` equivalentes (relativos a la raíz del repo).
const PATHSPECS = [
  '.claude/cache',
  '.claude/projects',
  '.claude/file-history',
  '.claude/.credentials.json',
  '.claude/.claude.json',
  '.claude/settings.json',
  ':(glob)**/.env',
  ':(glob)**/.env.*',
];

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

const limpia = (t) => t.replace(/^["']|["']$/g, '');

// Entradas sensibles de `git status` (ruta absoluta y código de estado), o [] si no es un repo.
function sensiblesEnGit(cwd) {
  const top = spawnSync('git', ['-C', cwd, 'rev-parse', '--show-toplevel'], { encoding: 'utf8' });
  if (top.status !== 0) return [];
  const raiz = top.stdout.trim();
  const st = spawnSync('git', ['-C', raiz, 'status', '--porcelain', '-z', '-uall', '--', ...PATHSPECS], {
    encoding: 'utf8',
  });
  if (st.status !== 0) return [];
  return st.stdout
    .split('\0')
    .filter((e) => e.length > 3)
    .map((e) => ({ estado: e.slice(0, 2), abs: path.join(raiz, e.slice(3)) }));
}

// Analiza un segmento `git ...`; devuelve la lista de rutas sensibles que añadiría, o [].
function revisaGit(tokens, cwdBase) {
  let cwd = cwdBase;
  let i = 1;
  // Opciones globales de git: -C <dir>, -c k=v, --git-dir/--work-tree (=valor o separado).
  while (i < tokens.length && tokens[i].startsWith('-')) {
    const t = tokens[i];
    if (t === '-C') cwd = path.resolve(cwd, limpia(tokens[i + 1] || '.'));
    if (t === '-C' || t === '-c' || t === '--git-dir' || t === '--work-tree') i += 2;
    else i += 1;
  }
  const sub = tokens[i];
  if (sub !== 'add' && sub !== 'commit') return [];
  const args = tokens.slice(i + 1);

  const rutas = [];
  let todo = false;
  let commitTodo = false;
  let finOpciones = false;
  const conValor = new Set(['-m', '-F', '-C', '-c', '--message', '--file', '--author', '--date', '--reuse-message']);
  for (let k = 0; k < args.length; k++) {
    const a = limpia(args[k]);
    if (!finOpciones && a === '--') {
      finOpciones = true;
      continue;
    }
    if (!finOpciones && a.startsWith('-')) {
      if (sub === 'add' && (a === '-A' || a === '--all')) todo = true;
      if (sub === 'add' && /^-[a-zA-Z]*A[a-zA-Z]*$/.test(a)) todo = true;
      if (sub === 'commit' && (a === '--all' || /^-[a-zA-Z]*a[a-zA-Z]*$/.test(a))) commitTodo = true;
      if (conValor.has(a)) k += 1;
      continue;
    }
    rutas.push(a);
  }

  const halladas = [];
  const abs = rutas.map((r) => path.resolve(cwd, r));
  for (const a of abs) if (esSensible(a)) halladas.push(a);

  // Rutas amplias (directorios, globs, `.`) y -A: miran el estado real de git.
  const amplias = [];
  if (sub === 'add' && todo && rutas.length === 0) amplias.push(cwd);
  for (const [n, r] of rutas.entries()) {
    const sinGlob = r.split(/[*?[]/)[0];
    amplias.push(/[*?[]/.test(r) ? path.resolve(cwd, sinGlob || '.') : abs[n]);
  }
  if (amplias.length) {
    for (const e of sensiblesEnGit(cwd)) {
      if (amplias.some((d) => e.abs === d || e.abs.startsWith(d.endsWith('/') ? d : d + '/'))) halladas.push(e.abs);
    }
  }
  if (sub === 'commit' && commitTodo) {
    // -a solo prepara lo ya rastreado: basta con que haya algo sensible modificado o borrado.
    for (const e of sensiblesEnGit(cwd)) if (/^.[MD]/.test(e.estado)) halladas.push(e.abs);
  }
  return [...new Set(halladas)];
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
    // Admite prefijos de variables (`VAR=1 git add ...`).
    while (tokens.length && /^[A-Za-z_]\w*=/.test(tokens[0])) tokens.shift();
    if (tokens[0] !== 'git') continue;
    const h = revisaGit(tokens, cwd);
    if (h.length) return h;
  }
  return [];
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
  let halladas = [];
  try {
    halladas = bloqueado(command, cwd);
  } catch {
    process.exit(0);
  }
  if (halladas.length) {
    const lista = halladas
      .slice(0, 5)
      .map((a) => path.relative(cwd, a) || a)
      .join(', ');
    process.stderr.write(MENSAJE.replace('{LISTA}', lista + (halladas.length > 5 ? ', ...' : '')) + '\n');
    process.exit(2);
  }
  process.exit(0);
});
