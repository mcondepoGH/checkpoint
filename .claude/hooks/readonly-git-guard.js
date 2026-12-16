#!/usr/bin/env node
// Hook PreToolUse (Bash) de los agentes de solo lectura (reviewer, reader, researcher): deniega comandos git que
// cambian estado (checkout, switch, reset, stash, commit, merge, rebase, push, tag, branch -d/-m/crear, worktree
// add/remove, cherry-pick, revert, restore, clean, am, apply, pull). `fetch` pasa: no toca el árbol.
// Sin `agent_id` no decide nada. Un fallo del hook nunca bloquea. Sin dependencias.
// Limitación: análisis léxico simple del comando, no un parser de shell completo.
// Pruebas: node --test .claude/hooks/readonly-git-guard.test.mjs

const MOTIVO =
  'Agente de solo lectura: no cambies el estado de git (checkout, switch, reset, stash, commit, merge, rebase, push, tag, branch, worktree...) en el árbol compartido. Usa `git show <rev>:<ruta>`, `git diff` o `git log`.';

const SIEMPRE = new Set(['checkout', 'switch', 'reset', 'commit', 'merge', 'rebase', 'push', 'cherry-pick', 'revert', 'restore', 'clean', 'am', 'apply', 'pull']);
// Opciones globales de git que llevan el valor en el siguiente argumento.
const GLOBAL_CON_VALOR = new Set(['-C', '-c', '--git-dir', '--work-tree', '--namespace', '--exec-path', '--super-prefix', '--config-env']);

// Quita lo entrecomillado que no se ejecuta: '...' entero; "..." salvo que contenga $( o ` (se ejecutan).
function sinTextoLiteral(cmd) {
  return cmd
    .replace(/'[^']*'/g, "''")
    .replace(/"(?:[^"\\]|\\.)*"/g, (m) => (/\$\(|`/.test(m) ? m : '""'));
}

// Parte el comando en subcomandos de shell: separadores, sustituciones y saltos de línea.
function segmentos(cmd) {
  return sinTextoLiteral(cmd)
    .split(/&&|\|\||[;|&\n()`]|\$\(/)
    .map((s) => s.trim().split(/\s+/).filter(Boolean))
    .filter((t) => t.length);
}

// Devuelve los argumentos tras `git` (sin opciones globales), o null si el segmento no es una llamada a git.
function argsGit(tokens) {
  let i = 0;
  while (i < tokens.length && /^[A-Za-z_][A-Za-z0-9_]*=/.test(tokens[i])) i++; // FOO=1 git ...
  if (!tokens[i] || !/(^|\/)git$/.test(tokens[i])) return null;
  i++;
  while (i < tokens.length && tokens[i].startsWith('-')) {
    i += GLOBAL_CON_VALOR.has(tokens[i]) ? 2 : 1;
  }
  return tokens.slice(i);
}

function cambiaEstado(args) {
  const [sub, ...resto] = args;
  if (!sub) return false;
  const flags = resto.filter((a) => a.startsWith('-'));
  const pos = resto.filter((a) => !a.startsWith('-'));
  const lista = flags.some((f) => /^(-l|--list|--contains|--merged|--no-merged|--points-at|--show-current)(=|$)/.test(f));
  if (SIEMPRE.has(sub)) return true;
  if (sub === 'stash') return !['list', 'show'].includes(pos[0]);
  if (sub === 'worktree') return pos[0] !== 'list';
  if (sub === 'tag') return !lista && resto.length > 0;
  if (sub === 'branch') {
    if (flags.some((f) => /^(-d|-D|-m|-M|-c|-C|-f|-u|--delete|--move|--copy|--force|--set-upstream-to|--unset-upstream|--edit-description)(=|$)/.test(f))) return true;
    return !lista && pos.length > 0; // `git branch <nombre>` crea una rama
  }
  return false;
}

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  try {
    const j = JSON.parse(datos);
    const cmd = (j.tool_input || {}).command;
    if (!j.agent_id || typeof cmd !== 'string') process.exit(0);
    const malo = segmentos(cmd).some((t) => {
      const a = argsGit(t);
      return a && cambiaEstado(a);
    });
    if (malo) {
      process.stdout.write(
        JSON.stringify({
          hookSpecificOutput: { hookEventName: 'PreToolUse', permissionDecision: 'deny', permissionDecisionReason: MOTIVO },
        }) + '\n',
      );
    }
  } catch {
    // error del hook: no bloquear
  }
  process.exit(0);
});
