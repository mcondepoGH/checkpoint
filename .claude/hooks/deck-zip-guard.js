#!/usr/bin/env node
// Hook PreToolUse (Bash): bloquea construir el ZIP del plugin de la Deck (checkpoint-deck) en sesión.
// Lo genera solo la etapa `deck` del Dockerfile. Lee el JSON del hook por stdin; exit 2 bloquea, exit 0 deja pasar.
// Sin dependencias. Pruebas: node --test .claude/hooks/deck-zip-guard.test.mjs

const MENSAJE = [
  'Bloqueado: no se construye el ZIP del plugin de la Deck (checkpoint-deck) en sesión.',
  'Regla del proyecto: el ZIP lo genera únicamente la etapa `deck` del Dockerfile.',
  'Para comprobar el plugin usa `npx rollup -c`, `npx tsc --noEmit`, `pytest -q` y las pruebas de node en checkpoint-deck/.',
].join('\n');

const DECK = /(^|[\s/"'=])(\.\/)?checkpoint-deck\/?(?=[\s"';&|)]|$)/;
const PACKAGE_SH = /(^|[\s/"'])package\.sh(?=[\s"';&|)]|$)/;
const RUN_ZIP = /\b(npm|pnpm|yarn)\b[^;&|\n]*\b(run\s+)?(zip|package)\b/;

// Quita lo que solo es texto (cuerpos de heredoc y cadenas con espacios, p. ej. un mensaje de commit) para no dar
// falsos positivos; si el comando lanza otro shell (`bash -c`, `eval`) conserva las cadenas, que sí se ejecutan.
function sinTexto(command) {
  let c = command.replace(/<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\n|$)/g, '');
  if (/\b(bash|sh|zsh)\s+-\w*c\b|\beval\b/.test(c)) {
    c = c.replace(/\b(?:(?:bash|sh|zsh)\s+-\w*c|eval)\s+["']/g, '; ').replace(/["']\s*$/, '');
  } else {
    c = c.replace(/"[^"]*\s[^"]*"|'[^']*\s[^']*'/g, '""');
  }
  return c;
}

// Divide el comando en segmentos por ; && || | y saltos de línea, conservando el contexto de `cd`.
function bloqueado(command) {
  const segmentos = sinTexto(command).split(/&&|\|\||;|\||\n/);
  let enDeck = false;
  for (const seg of segmentos) {
    const s = seg.trim();
    if (!s) continue;
    const cd = s.match(/^cd\s+(\S+)/);
    if (cd) {
      enDeck = /(^|\/)checkpoint-deck\/?$/.test(cd[1].replace(/["']/g, ''));
      continue;
    }
    const primero = s.split(/\s+/)[0];
    // package.sh solo existe en el plugin: ejecutarlo (bash/sh/source o directo) siempre es construir su ZIP.
    const ejecutaShell = /^(bash|sh|zsh|source|\.)$/.test(primero);
    if (PACKAGE_SH.test(s) && (ejecutaShell || /package\.sh$/.test(primero))) return true;
    if ((enDeck || DECK.test(s)) && RUN_ZIP.test(s) && /^(npm|pnpm|yarn)$/.test(primero)) return true;
  }
  return false;
}

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  let command;
  try {
    command = JSON.parse(datos).tool_input.command;
  } catch {
    process.exit(0);
  }
  if (typeof command !== 'string') process.exit(0);
  if (bloqueado(command)) {
    process.stderr.write(MENSAJE + '\n');
    process.exit(2);
  }
  process.exit(0);
});
