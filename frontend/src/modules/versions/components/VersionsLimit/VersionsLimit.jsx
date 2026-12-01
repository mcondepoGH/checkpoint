import React, { useState } from 'react';
import Field from '#src/shared/ui/Field/Field.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { ui } from '#src/shared/lib/errors.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Input from '#src/shared/ui/Input/Input.jsx';
import { saveConfig } from '#src/shared/api/config.js';
import { MAX_VERSIONS_LIMIT, VERSIONS_HINT, fromConfig, toConfig, versionsError } from '#src/shared/lib/draft.js';

// Guarda SOLO `max_versions` sobre la config ya guardada (no sobre el borrador de Biblioteca) con su versión base.
// Valor fuera de rango: lanza el error local (`err.config.versions_range`) sin llamar a la API. `save` permite probarlo sin red.
export async function saveVersionsLimit(loaded, value, save = saveConfig) {
  const bad = versionsError(value);
  if (bad) throw bad;
  const config = { ...toConfig(fromConfig(loaded.config)), max_versions: Number(String(value).trim()) };
  return save(config, loaded.version);
}

// Clasifica el fallo de guardar: validación (422, con el error del campo si viene), conflicto (409: config.yaml cambió) u otro.
export function saveErrorOf(e) {
  if (e?.status === 409) return { conflict: true };
  if (e?.status === 422) {
    const field = e.data?.errors?.max_versions;
    return field ? { field } : { error: ui('save.invalid') };
  }
  return { error: e };
}

// Tarjeta «Versiones guardadas» de General: máximo de versiones por juego, con su propio botón Guardar.
// `loaded` ({ version, config }) es la config guardada; `onApplied({ version, config })` avisa al guardar; `onReload` recarga ante un conflicto.
export default function VersionsLimit({ loaded, onApplied, onReload }) {
  const { t } = useI18n();
  const saved = String(loaded.config?.max_versions ?? '');
  const [value, setValue] = useState(saved);
  const [seen, setSeen] = useState(saved);
  const [busy, setBusy] = useState(false);
  const [fieldErr, setFieldErr] = useState(null); // error del campo (local o del backend; Field lo traduce)
  const [error, setError] = useState(null); // otro error de la API o mensaje {code} (se traduce al pintar)
  const [conflict, setConflict] = useState(false);
  const [done, setDone] = useState(false);

  // Una versión nueva de la config (guardado, recarga) trae su valor: sustituye al campo.
  if (seen !== saved) {
    setSeen(saved);
    setValue(saved);
  }
  const dirty = value.trim() !== saved;

  const onSave = async () => {
    setBusy(true);
    setFieldErr(null);
    setError(null);
    setConflict(false);
    setDone(false);
    try {
      onApplied(await saveVersionsLimit(loaded, value));
      setDone(true);
    } catch (e) {
      if (e && e.code === 'err.config.versions_range' && e.status === undefined) setFieldErr(e);
      else {
        const r = saveErrorOf(e);
        if (r.field) setFieldErr(r.field);
        else if (r.conflict) setConflict(true);
        else setError(r.error);
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <fieldset className="card cfg-card versions-limit">
      <legend className="cfg-title">{t('settings.versions.legend')}</legend>
      <Field label={t('settings.versions.max')} hint={t(VERSIONS_HINT)} error={fieldErr}>
        {(p) => (
          <Input
            {...p}
            type="number"
            inputMode="numeric"
            min="0"
            max={MAX_VERSIONS_LIMIT}
            step="1"
            value={value}
            onChange={(e) => {
              setValue(e.target.value);
              setDone(false);
            }}
          />
        )}
      </Field>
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
