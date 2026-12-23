import React, { useCallback, useEffect, useRef, useState } from 'react';
import Field from '#src/shared/ui/Field/Field.jsx';
import './_autosync.scss';
import AutoSyncLog from '#src/modules/autosync/components/AutoSyncLog/AutoSyncLog.jsx';
import { fmtDateTime, ON_CONFLICT_OPTIONS } from '#src/shared/lib/format.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { ui } from '#src/shared/lib/errors.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Badge from '#src/shared/ui/Badge/Badge.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Checkbox from '#src/shared/ui/Checkbox/Checkbox.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import Select from '#src/shared/ui/Select/Select.jsx';
import Switch from '#src/shared/ui/Switch/Switch.jsx';
import { getScheduler, putScheduler } from '#src/shared/api/sync.js';
import { cachedAction, cachedRequest, peekCached } from '#src/shared/lib/viewCache.js';
import Loading from '#src/shared/ui/Loading/Loading.jsx';
import { applyLoad, applyPoll, isEdited } from '#src/modules/autosync/lib/poll.js';

const PRESETS = [1, 6, 12, 24];
const ON_CONFLICT_HELP = { skip: 'autosync.help.skip', newest: 'autosync.help.newest' }; // claves del catálogo

// Tarjeta "Sincronización automática": ejecuta todos los juegos cada X horas. Se guarda por separado
// del config.yaml (endpoint /api/scheduler).
export default function AutoSync() {
  const { t, locale } = useI18n();
  const [saved, setSaved] = useState(() => peekCached('scheduler')); // lo último conocido
  const [enabled, setEnabled] = useState(saved?.enabled ?? false);
  const [hours, setHours] = useState(String(saved?.interval_hours ?? '24'));
  const [runOnStart, setRunOnStart] = useState(saved?.run_on_start ?? false);
  const [onConflict, setOnConflict] = useState(saved?.on_conflict || 'skip');
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState(null); // {kind:'ok'|'error', body}: `body` es un error o mensaje {code} (se traduce al pintar)
  const [serverErr, setServerErr] = useState(''); // {code, params} o texto antiguo: Field lo traduce

  const filled = useRef(saved !== null); // los campos ya tienen lo del servidor
  const apply = (s) => {
    filled.current = true;
    setSaved(s);
    setEnabled(s.enabled);
    setHours(String(s.interval_hours));
    setRunOnStart(s.run_on_start);
    setOnConflict(s.on_conflict || 'skip');
  };

  const form = useRef(null); // lo que hay en pantalla en cada pintada
  form.current = { enabled, hours, runOnStart, onConflict, saved };

  const load = useCallback(async () => {
    try {
      await applyLoad(cachedRequest('scheduler', getScheduler), () => form.current, apply, setSaved);
    } catch (e) {
      setMsg({ kind: 'error', body: e });
    }
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  // Refresca estado (próxima ejecución) sin pisar lo que se esté editando.
  useEffect(() => {
    const timer = setInterval(async () => {
      try {
        const s = await cachedRequest('scheduler', getScheduler);
        applyPoll(filled.current, s, (d) => (setMsg(null), apply(d)), setSaved);
      } catch {
        /* sin red: se reintenta */
      }
    }, 30000);
    return () => clearInterval(timer);
  }, []);

  const min = saved?.min_hours ?? 0.25;
  const max = saved?.max_hours ?? 168;
  const num = Number(hours);
  const localErr = hours.trim() === '' || !Number.isFinite(num) || num < min || num > max ? ui('autosync.range', { min, max }) : '';
  const dirty = isEdited(form.current);

  const save = async () => {
    setBusy(true);
    setMsg(null);
    setServerErr('');
    try {
      const body = { enabled, interval_hours: num, run_on_start: runOnStart, on_conflict: onConflict };
      apply(await cachedAction('scheduler', () => putScheduler(body))); // la caché queda con lo guardado
      setMsg({ kind: 'ok', body: ui('autosync.saved') });
    } catch (e) {
      setServerErr(e.data?.errors?.interval_hours || e.data?.errors?.on_conflict || ''); // {code, params} o texto: Field lo traduce
      setMsg({ kind: 'error', body: e });
    } finally {
      setBusy(false);
    }
  };

  return (
    <>
      <section className="card autosync" aria-labelledby="autosync-title">
        <div className="row between">
          <h3 id="autosync-title">{t('autosync.title')}</h3>
          {saved && (
            <Badge status={saved.running ? 'running' : saved.enabled ? 'ok' : ''}>
              {saved.running ? t('autosync.running') : saved.enabled ? t('autosync.active') : t('autosync.disabled')}
            </Badge>
          )}
        </div>
        <p className="muted">{t('autosync.intro')}</p>

        {!saved && (msg ? <Alert variant="error">{errText(msg.body)}</Alert> : <Loading />)}
        {saved && (
          <>
            <Switch checked={enabled} onChange={(e) => setEnabled(e.target.checked)} label={enabled ? t('common.on') : t('common.off')} />

            <div className="autosync-grid">
              <Field label={t('autosync.hours')} error={localErr || serverErr} hint={t('autosync.hoursHint', { min, max })}>
                {(p) => (
                  <Input
                    {...p}
                    type="number"
                    inputMode="decimal"
                    min={min}
                    max={max}
                    step="any"
                    value={hours}
                    onChange={(e) => setHours(e.target.value)}
                  />
                )}
              </Field>
              <div className="presets" role="group" aria-label={t('autosync.presets')}>
                {PRESETS.map((h) => (
                  <Button className="preset" key={h} aria-pressed={num === h} onClick={() => setHours(String(h))}>
                    {t('autosync.hoursShort', { count: h })}
                  </Button>
                ))}
              </div>
            </div>

            <Checkbox checked={runOnStart} onChange={(e) => setRunOnStart(e.target.checked)} label={t('autosync.runOnStart')} />

            <Field label={t('autosync.onConflict')} hint={ON_CONFLICT_HELP[onConflict] && t(ON_CONFLICT_HELP[onConflict])}>
              {(p) => (
                <Select
                  {...p}
                  value={onConflict}
                  onChange={(e) => setOnConflict(e.target.value)}
                  options={ON_CONFLICT_OPTIONS.map(([v, l]) => ({ value: v, label: t(l) }))}
                />
              )}
            </Field>

            <div className="row">
              <Button variant="primary" disabled={busy || !dirty || !!localErr} onClick={save}>
                {t('common.save')}
              </Button>
              <div role="status" aria-live="polite">
                {msg && (
                  <Alert as="span" variant={msg.kind} inline>
                    {errText(msg.body)}
                  </Alert>
                )}
              </div>
            </div>

            <p className="autosync-status" aria-live="polite">
              {t('autosync.nextRun')} {saved.enabled ? fmtDateTime(saved.next_run, locale) : t('autosync.nextOff')}
            </p>
          </>
        )}
      </section>
      <AutoSyncLog />
    </>
  );
}
