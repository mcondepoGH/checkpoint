import React, { useEffect, useState } from 'react';
import { useI18n } from '#src/shared/hooks/useI18n.js';
import { after } from '#src/shared/lib/delay.js';
import './_loading.scss';

export const LOADING_DELAY_MS = 1000;

// «Cargando…» que solo aparece si la espera pasa de `delay`, para que en cargas rápidas no parpadee. El hueco (role="status")
// se reserva desde el principio. Con temporizador y no con animación CSS: «menos movimiento» anula las animaciones.
export default function Loading({ className, delay = LOADING_DELAY_MS }) {
  const { t } = useI18n();
  const [shown, setShown] = useState(delay <= 0);
  useEffect(() => {
    if (delay <= 0) return undefined;
    return after(delay, () => setShown(true));
  }, [delay]);
  return (
    <div className={['loading', 'muted', className].filter(Boolean).join(' ')} role="status">
      {shown ? t('common.loading') : null}
    </div>
  );
}
