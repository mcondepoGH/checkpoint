#!/usr/bin/env node
// Hook UserPromptSubmit: si el prompt habla de CI (CI, GitHub Actions, workflow, «ha fallado»/«falla» junto a
// CI/test/job, o un zip de logs), añade contexto recordando delegar en el agente `ci-investigator` y probar el arreglo
// en rama antes de main. Lee el JSON del hook por stdin y escribe el JSON de contexto por stdout; nunca bloquea
// (siempre exit 0). Sin dependencias. Pruebas: node --test .claude/hooks/ci-nudge.test.mjs

const CONTEXTO = [
  'Aviso (hook ci-nudge): la petición parece tratar de un fallo o cambio de CI.',
  'Delega la investigación en el agente `ci-investigator` (reproduce en un worktree limpio, repite para detectar intermitencia y propone el arreglo en la capa responsable).',
  'Prueba el arreglo en rama antes de main (empuja la rama y espera CI en verde); el hook ci-push-guard bloquea el push a main si los workflows no se han validado.',
].join(' ');

const PATRONES = [
  /\bci\b/i,
  /github\s+actions/i,
  /\bworkflows?\b/i,
  /\b(ha\s+fallado|han\s+fallado|falla|fallan|fallo)\b[^.\n]{0,40}\b(ci|tests?|jobs?|pipeline)\b/i,
  /\b(ci|tests?|jobs?|pipeline)\b[^.\n]{0,40}\b(ha\s+fallado|han\s+fallado|falla|fallan|fallo)\b/i,
  /\blogs?[\w.\-/]*\.zip\b/i,
  /\.zip\b[^\n]{0,20}\blogs?\b|\bzip\s+de\s+logs?\b/i,
];

// Texto relayado (informes de subagente, notificaciones del harness): no es texto del usuario, no se avisa.
const RELAYADO = /\[Subagent hand-back\]|<agent-message\s+from=|<task-notification>|\[SYSTEM NOTIFICATION - NOT USER INPUT\]/;

let datos = '';
process.stdin.setEncoding('utf8');
process.stdin.on('data', (c) => (datos += c));
process.stdin.on('end', () => {
  try {
    const { prompt } = JSON.parse(datos);
    if (typeof prompt === 'string' && !RELAYADO.test(prompt) && PATRONES.some((re) => re.test(prompt))) {
      process.stdout.write(
        JSON.stringify({
          hookSpecificOutput: { hookEventName: 'UserPromptSubmit', additionalContext: CONTEXTO },
        }) + '\n',
      );
    }
  } catch {
    // Entrada no válida: sin salida.
  }
  process.exit(0);
});
