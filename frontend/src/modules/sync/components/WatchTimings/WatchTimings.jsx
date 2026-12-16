import React, { useState } from 'react';
import Field from '#src/shared/ui/Field/Field.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import { ui } from '#src/shared/lib/errors.js';
import { WATCH_FIELDS, fieldText, saveWatchTimings, watchBody } from '#src/modules/sync/lib/watchTimings.js';
import './_watch-timings.scss';

const textsOf = (config) => Object.fromEntries(WATCH_FIELDS.map((f) => [f.key, fieldText(f.key, config?.[f.cfg])]));

// Clasifica el fallo de guardar: validación (422, errores por campo), conflicto (409: config.yaml cambió) u otro.
export function saveErrorOf(e) {
  if (e?.status === 409) return { conflict: true };
  if (e?.status === 422) {
    const errors = Object.fromEntries(WATCH_FIELDS.filter((f) => e.data?.errors?.[f.cfg]).map((f) => [f.key, e.data.errors[f.cfg]]));
    return Object.keys(errors).length ? { errors } : { error: ui('save.invalid') };
  }
  return { error: e };
}

// Tarjeta «Vigilancia de cierre» de General: los cuatro tiempos del vigilante SSH, con su propio botón Guardar.
// `loaded` ({ version, config, watch_defaults }); `onApplied({ version, config })` avisa al guardar; `onReload` recarga ante un conflicto.
export default function WatchTimings({ loaded, onApplied, onReload }) {
  const { t } = useI18n();
  const saved = textsOf(loaded.config);
  const savedKey = JSON.stringify(saved);
  const [values, setValues] = useState(saved);
  const [seen, setSeen] = useState(savedKey);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState({});
  const [error, setError] = useState(null);
  const [conflict, setConflict] = useState(false);
  const [done, setDone] = useState(false);

  // Una versión nueva de la config (guardado, recarga) trae sus valores: sustituyen a los del formulario.
  if (seen !== savedKey) {
    setSeen(savedKey);
    setValues(saved);
  }
  const dirty = WATCH_FIELDS.some((f) => values[f.key].trim() !== saved[f.key]);

  const onSave = async () => {
    setError(null);
    setConflict(false);
    setDone(false);
    const { body, errors: local } = watchBody(values);
    setErrors(local);
    if (Object.keys(local).length) return;
    setBusy(true);
    try {
      onApplied(await saveWatchTimings(loaded, body));
      setDone(true);
    } catch (e) {
      const r = saveErrorOf(e);
      if (r.errors) setErrors(r.errors);
      else if (r.conflict) setConflict(true);
      else setError(r.error);
    } finally {
      setBusy(false);
    }
  };

  return (
    <fieldset className="card cfg-card watch-timings">
      <legend className="cfg-title">{t('settings.watch.legend')}</legend>
      <p className="muted">{t('settings.watch.help')}</p>
      <div className="watch-timings-grid">
        {WATCH_FIELDS.map((f) => (
          <Field key={f.key} label={t(`settings.watch.${f.key}`)} error={errors[f.key]}>
            {(p) => (
              <Input
                {...p}
                type="number"
                inputMode="numeric"
                min={f.min}
                max={f.max}
                step="1"
                placeholder={t('settings.watch.placeholder', { value: fieldText(f.key, loaded.watch_defaults?.[f.key]) })}
                value={values[f.key]}
                onChange={(e) => {
                  setValues({ ...values, [f.key]: e.target.value });
                  setDone(false);
                }}
              />
            )}
          </Field>
        ))}
      </div>
      <small className="muted">{t('settings.watch.note')}</small>
      <div role="status" aria-live="polite">
        {done && !dirty && <Alert variant="ok">{t('settings.versions.saved')}</Alert>}
        {error && <Alert variant="error">{errText(error)}</Alert>}
      </div>
      {conflict && (
        <Alert variant="error" role="alert">
          {t('settings.versions.conflict')}
          <div className="row">
            <Button onClick={onReload}>{t('settings.versions.reload')}</Button>
          </div>
        </Alert>
      )}
      <div className="row end">
        <Button variant="primary" disabled={busy || !dirty} onClick={onSave}>
          {busy ? t('save.saving') : t('common.save')}
        </Button>
      </div>
    </fieldset>
  );
}
