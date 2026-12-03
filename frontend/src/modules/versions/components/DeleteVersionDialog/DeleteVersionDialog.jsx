import React from 'react';
import Alert from '#src/shared/ui/Alert/Alert.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import Modal from '#src/shared/ui/Modal/Modal.jsx';
import { errText, useI18n } from '#src/shared/hooks/useI18n.js';
import { guardClose } from '#src/modules/versions/lib/deleteVersion.js';

// Confirmación para mover una versión guardada a la papelera (no se borra: se recupera `days` días; sin dato, `null`, el texto no los menciona). `count` = orígenes
// de esa versión, `busy` = moviendo (botones deshabilitados), `error` = fallo de la petición (se traduce al pintar).
// Escape cierra (lo hace Modal).
export default function DeleteVersionDialog({ version, count, days, busy, error, onConfirm, onCancel }) {
  const { t } = useI18n();
  return (
    <Modal title={t('versions.deleteTitle', { version })} onClose={guardClose(busy, onCancel)}>
      <p>{days == null ? t('versions.deleteTextNoDays', { n: count }) : t('versions.deleteText', { n: count, days })}</p>
      {error && (
        <Alert variant="error" compact>
          {errText(error)}
        </Alert>
      )}
      <div className="row end">
        <Button disabled={busy} onClick={onCancel}>
          {t('common.cancel')}
        </Button>
        <Button variant="danger" disabled={busy} onClick={onConfirm}>
          {t('versions.deleteConfirm')}
        </Button>
      </div>
    </Modal>
  );
}
