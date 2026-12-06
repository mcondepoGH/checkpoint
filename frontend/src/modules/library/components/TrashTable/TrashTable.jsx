import React from 'react';
import { fmtSize } from '#src/shared/lib/format.js';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import Button from '#src/shared/ui/Button/Button.jsx';
import './TrashTable.scss';

// Con tantos días o menos para borrarse, la cuenta atrás va en color de aviso.
const WARN_DAYS = 7;
const DAY = 86400000;
const KIND_KEYS = ['version', 'origin'];
const STAMP = /^(\d{4})-(\d{2})-(\d{2})(?:[_ ](\d{2}):?(\d{2}):?(\d{2}))?/;

// «AAAA-MM-DD_HHMMSS[-n]» o «AAAA-MM-DD HH:MM:SS» (hora local, sin zona) -> Date; null si no parsea.
function parseStamp(s) {
  const m = typeof s === 'string' ? STAMP.exec(s) : null;
  if (!m) return null;
  const [y, mo, d, h = 0, mi = 0, se = 0] = m.slice(1).map(Number);
  const date = new Date(y, mo - 1, d, h, mi, se);
  return Number.isNaN(date.getTime()) ? null : date;
}

// Días naturales (fecha local) desde `now` hasta `iso`; 0 si es hoy o ya pasó.
export function daysLeft(iso, now = Date.now()) {
  const end = new Date(iso);
  if (Number.isNaN(end.getTime())) return null;
  const day = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  return Math.max(0, Math.round((day(end) - day(new Date(now))) / DAY));
}

// Fecha y hora cortas del locale: «28/11/2026 21:14» (sin segundos ni coma). Día y mes siempre con dos dígitos.
const pad2 = (parts) => parts.map((p) => (p.type === 'day' || p.type === 'month' ? p.value.padStart(2, '0') : p.value)).join('');
const shortDate = (d, locale, opts) => pad2(new Intl.DateTimeFormat(locale, opts).formatToParts(d));
export function fmtStamp(d, locale) {
  if (!d || Number.isNaN(d.getTime())) return '—';
  const date = shortDate(d, locale, { day: '2-digit', month: '2-digit', year: 'numeric' });
  return `${date} ${d.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' })}`;
}
const fmtIso = (iso, locale) => (iso ? fmtStamp(new Date(iso), locale) : '—');

// «3 · 02/11–28/11» si hay más de una versión y rango; si no, solo el número.
function versionsOf(it, locale) {
  const from = parseStamp(it.oldest);
  const to = parseStamp(it.newest);
  if (!(it.versions > 1) || !from || !to) return String(it.versions);
  const short = (d) => shortDate(d, locale, { day: '2-digit', month: '2-digit' });
  return `${it.versions} · ${short(from)}–${short(to)}`;
}

// Papelera: una fila por elemento, en el orden de la API. Por debajo de 640 px la misma tabla pasa a tarjetas (CSS + data-label).
// Solo pinta (props): el estado y la restauración viven en Orphans. Los nombres salen del disco: siempre como texto.
export default function TrashTable({ trash, busy, locale, onRestore, now = Date.now() }) {
  const { t } = useI18n();
  const cols = ['game', 'type', 'versions', 'size', 'expires'].map((k) => [k, t(`orphans.trashCols.${k}`)]);
  const label = Object.fromEntries(cols);
  return (
    <table className="TrashTable">
      <thead className="TrashTable__head">
        <tr>
          {cols.map(([k, text]) => (
            <th key={k} scope="col" className={k === 'size' ? 'TrashTable__size' : undefined}>
              {text}
            </th>
          ))}
          <th aria-label={t('orphans.restore')} />
        </tr>
      </thead>
      <tbody>
        {trash.map((e) => {
          const left = daysLeft(e.expires, now);
          return e.items.map((it) => (
            <tr key={`${e.entry}/${it.index}`} className="TrashTable__row">
              <td data-label={label.game} className="TrashTable__game">
                <strong>{it.game}</strong>
              </td>
              <td data-label={label.type} className="TrashTable__type">
                {t(`orphans.trashKind.${KIND_KEYS.includes(it.kind) ? it.kind : 'game'}`)}
              </td>
              <td data-label={label.versions} className="TrashTable__nowrap">
                {versionsOf(it, locale)}
              </td>
              <td data-label={label.size} className="TrashTable__size">
                {fmtSize(it.size, locale)}
              </td>
              <td data-label={label.expires}>
                <div className="TrashTable__value">
                  <span className="TrashTable__nowrap">{fmtIso(e.expires, locale)}</span>
                  {left !== null && (
                    <span className={`TrashTable__left${left <= WARN_DAYS ? ' TrashTable__left--warn' : ''}`}>
                      {left === 0 ? t('orphans.trashToday') : t('orphans.trashIn', { count: left })}
                    </span>
                  )}
                </div>
              </td>
              <td className="TrashTable__action">
                <Button disabled={busy} onClick={() => onRestore(e.entry, it.index)}>
                  {t('orphans.restore')}
                </Button>
              </td>
            </tr>
          ));
        })}
      </tbody>
    </table>
  );
}
