import React, { useEffect, useRef, useState } from 'react';
import { copyText } from '#src/shared/lib/clipboard.js';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { getPublicKey } from '#src/shared/api/config.js';
import { KeyHelp } from '#src/modules/sshkey/components/KeyHelp/KeyHelp.jsx';

// Bloque «Conexión SSH» de Lanzadores: intro, los 3 pasos para dar de alta la clave en cada dispositivo remoto (siempre visibles)
// y debajo la clave pública de Checkpoint, para copiarla.
export default function SshConnection() {
  const { t } = useI18n();
  const [key, setKey] = useState('');
  const [err, setErr] = useState(null); // error de la API (se traduce al pintar)
  const [copied, setCopied] = useState(false);
  const area = useRef(null);

  useEffect(() => {
    getPublicKey()
      .then((r) => setKey(r.public_key))
      .catch((e) => setErr(e));
  }, []);

  const copy = async () => {
    const ok = await copyText(key, area.current);
    setCopied(ok);
    if (ok) setTimeout(() => setCopied(false), 2000);
  };

  return (
    <section className="card ssh-connection" aria-labelledby="ssh-title">
      <h3 id="ssh-title">{t('keyhelp.title')}</h3>
      <KeyHelp pubKey={key}>
        <p className="muted">{t('keyhelp.intro')}</p>
      </KeyHelp>
      {err && <Alert variant="error">{errText(err)}</Alert>}
      {!key && !err && <div className="ssh-key-slot" aria-hidden="true" />}
      {key && (
        <>
          <label htmlFor="pubkey-text" className="sr-only">
            {t('keyhelp.keyLabel')}
          </label>
          <textarea id="pubkey-text" ref={area} readOnly rows={3} value={key} onFocus={(e) => e.target.select()} />
          <div className="row">
            <Button onClick={copy}>{copied ? t('common.copied') : t('common.copy')}</Button>
          </div>
        </>
      )}
    </section>
  );
}
