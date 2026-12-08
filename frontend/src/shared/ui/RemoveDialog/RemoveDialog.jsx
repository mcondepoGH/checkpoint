import React from 'react';
import Modal from '#src/shared/ui/Modal/Modal.jsx';
import Button from '#src/shared/ui/Button/Button.jsx';
import { useI18n } from '#src/shared/hooks/useI18n.js';

// Confirmación al quitar un juego o dispositivo. `count`: checkpoints guardados (null si no se pudo saber, 0 si no hay).
// Con checkpoints (o sin saberlo) ofrece Mantenerlos / Mover a la papelera; sin ellos, solo Eliminar (`onKeep`). Escape = Cancelar.
export default function RemoveDialog({ title, usedBy, count, onCancel, onKeep, onTrash }) {
  const { t } = useI18n();
  const none = count === 0;
  return (
    <Modal title={title} onClose={onCancel} wide>
      {usedBy && <p>{usedBy}</p>}
      {!none && <p>{count == null ? t('removeDialog.bodyUnknown') : t('removeDialog.body', { count })}</p>}
      <div className="row end remove-actions">
        <Button onClick={onCancel}>{t('removeDialog.cancel')}</Button>
        {none ? (
          <Button variant="danger" onClick={onKeep}>
            {t('removeDialog.remove')}
          </Button>
        ) : (
          <>
            <Button onClick={onKeep}>{t('removeDialog.keep')}</Button>
            <Button variant="danger" onClick={onTrash}>
              {t('removeDialog.trash')}
            </Button>
          </>
        )}
      </div>
    </Modal>
  );
}
