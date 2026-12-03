// Mover una versión a la papelera: flujo de confirmación, cierre protegido y foco posterior (sin React, testeable).

// Confirma: `remove()` hace la petición; `h` = {setBusy, setError, close, reload}. Éxito o «ya no existe» (404): cierra
// el diálogo y recarga la lista. Cualquier otro error (p. ej. juego ocupado) deja el diálogo abierto con el error.
export async function runDelete(remove, h) {
  h.setBusy(true);
  h.setError(null);
  try {
    await remove();
    h.close();
    h.reload();
  } catch (e) {
    if (e?.code === 'err.versions.not_found') {
      h.close();
      h.reload();
    } else {
      h.setError(e);
    }
  } finally {
    h.setBusy(false);
  }
}

// `onClose` del Modal: mientras borra (Esc, clic de fondo) no se cierra.
export const guardClose = (busy, onCancel) => () => {
  if (!busy) onCancel();
};

// Tras eliminar la versión en la posición `index` quedan `count` X: la que ocupa su sitio (o la última); -1 = ninguna.
export const nextFocusIndex = (count, index) => (count <= 0 ? -1 : Math.min(index, count - 1));
