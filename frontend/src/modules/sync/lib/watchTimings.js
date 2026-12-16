import { ui } from '#src/shared/lib/errors.js';
import { saveConfig } from '#src/shared/api/config.js';
import { fromConfig, toConfig } from '#src/shared/lib/draft.js';

// Tiempos del vigilante de cierre. Rangos en la unidad que se muestra: `first_seen` se guarda en segundos y se edita en minutos.
export const WATCH_FIELDS = [
  { key: 'poll', cfg: 'watch_poll', min: 5, max: 300, factor: 1 },
  { key: 'settle', cfg: 'watch_settle', min: 0, max: 300, factor: 1 },
  { key: 'first_seen', cfg: 'watch_first_seen', min: 1, max: 30, factor: 60 },
  { key: 'misses', cfg: 'watch_misses', min: 1, max: 10, factor: 1 },
];

// Texto del campo a partir de un valor guardado (o por defecto) en la unidad de la config; null/ausente = vacío.
export function fieldText(key, value) {
  if (value == null) return '';
  return String(value / WATCH_FIELDS.find((f) => f.key === key).factor);
}

// Textos del formulario -> { body, errors }. Vacío = null (usa el valor por defecto); fuera de rango: el mismo error que el backend.
export function watchBody(texts) {
  const body = {};
  const errors = {};
  for (const f of WATCH_FIELDS) {
    const s = String(texts[f.key] ?? '').trim();
    if (s === '') body[f.cfg] = null;
    else if (!/^\d+$/.test(s) || Number(s) < f.min || Number(s) > f.max)
      errors[f.key] = ui('err.config.watch_range', { min: f.min, max: f.max });
    else body[f.cfg] = Number(s) * f.factor;
  }
  return { body, errors };
}

// Guarda SOLO los cuatro tiempos sobre la config ya guardada (no sobre el borrador de Biblioteca) con su versión base.
export function saveWatchTimings(loaded, body, save = saveConfig) {
  return save({ ...toConfig(fromConfig(loaded.config)), ...body }, loaded.version);
}
